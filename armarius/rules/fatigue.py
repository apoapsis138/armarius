"""Fatigue: the levels lost, what they take from a roll, and what
a day's rest or hard travel changes (DE pp. 403-404, 408).

What costs someone levels calls `lose_fatigue`, and what gives some back
`regain_fatigue`. Moving the date clears what is Short-Term by `after_passing`,
and setting it by hand by `after_date_set`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import Literal, NamedTuple

from ..calendarium import moment_before, next_morning, next_night
from ..catalog import DE_BOOK, Citation, SickUnlessOnFoot, WeakenedByCircumstances
from ..records import MOST_FATIGUE, Character, SagaDate
from .breakdown import Breakdown, Line
from .condition import FATIGUE_LEVELS, FatigueLevel
from .context import RuleContext
from .modifiers import collect_modifiers, facts_in_force

FATIGUE_CITATION = Citation(book=DE_BOOK, page=403, verified=True)

#: What the passing of time does to someone's Fatigue: clears what is
#: Short-Term, gives back a Long-Term level for a night's rest, or takes one for
#: a day of hard travel.
Passing = Literal["short-term", "rest", "travel"]


class FatigueDue(NamedTuple):
    when: SagaDate
    passing: Passing


def fatigue_level(character: Character) -> FatigueLevel:
    """Where they are on the six levels. Both kinds count together, and one In
    Creation is Fresh whatever is saved."""
    if character.play_state == "In Creation":
        return FATIGUE_LEVELS[0]
    lost = character.short_term_fatigue + character.long_term_fatigue
    return FATIGUE_LEVELS[min(lost, len(FATIGUE_LEVELS) - 1)]


def is_unconscious(character: Character) -> bool:
    return fatigue_level(character) is FATIGUE_LEVELS[-1]


def fatigue_penalty(context: RuleContext) -> Breakdown:
    """What their Fatigue takes from every roll but Soak (DE p. 403). What they
    hold changes a penalty there already is, and never makes it a bonus (DE
    pp. 78, 135)."""
    level = fatigue_level(context.character)
    if not level.penalty:
        return Breakdown(total_kind="fatigue_penalty", lines=())
    lost = Line(
        source_id="fatigue",
        label=f"Fatigue ({level.name})",
        amount=level.penalty,
        citation=FATIGUE_CITATION,
    )
    changes, unknown = collect_modifiers(context, "fatigue_penalty")
    over = max(0, lost.amount + sum(line.amount for line in changes))
    held: list[Line] = []
    for line in changes:
        cut = min(over, max(0, line.amount))
        over -= cut
        held.append(replace(line, amount=line.amount - cut))
    return Breakdown(total_kind="fatigue_penalty", lines=(lost, *held), unknown=unknown)


def lose_fatigue(
    character: Character, now: SagaDate, *, short_term: int = 0, long_term: int = 0
) -> Character:
    """The character with so many more levels lost, as far as a saga keeps."""
    return set_fatigue(
        character,
        now,
        short_term=min(MOST_FATIGUE, character.short_term_fatigue + short_term),
        long_term=min(MOST_FATIGUE, character.long_term_fatigue + long_term),
    )


def regain_fatigue(
    character: Character, now: SagaDate, *, short_term: int = 0, long_term: int = 0
) -> Character:
    """The character with so many levels back, or as many as they had lost."""
    return set_fatigue(
        character,
        now,
        short_term=max(0, character.short_term_fatigue - short_term),
        long_term=max(0, character.long_term_fatigue - long_term),
    )


def set_fatigue(
    character: Character, now: SagaDate, *, short_term: int, long_term: int
) -> Character:
    """The character with just so many levels lost. ValueError for more than a
    saga keeps, or fewer than none."""
    after = replace(
        character, short_term_fatigue=short_term, long_term_fatigue=long_term
    )
    return still_counting(character, after, now)


def rested(character: Character, now: SagaDate, *, all_of_it: bool) -> Character:
    """The character with one Short-Term level back, or all of them. With both
    kinds lost, the more serious are the Short-Term ones, so those go first (DE
    p. 404). ValueError if rest gives them nothing."""
    if character.baneful_circumstances:
        raise ValueError(
            f"{character.name} recovers no Fatigue while Baneful Circumstances apply."
        )
    if not character.short_term_fatigue:
        raise ValueError(f"{character.name} has no Short-Term Fatigue to rest from.")
    levels = character.short_term_fatigue if all_of_it else 1
    return regain_fatigue(character, now, short_term=levels)


def is_sick_unless_on_foot(context: RuleContext) -> bool:
    return any(True for _ in facts_in_force(context, SickUnlessOnFoot))


def is_weakened_by_circumstances(context: RuleContext) -> bool:
    return any(True for _ in facts_in_force(context, WeakenedByCircumstances))


def travel_loss(context: RuleContext) -> int:
    """The Long-Term levels a day of hard travel costs (DE p. 408), twice as
    many and two at least for someone it sickens (DE p. 138)."""
    walked = context.character.travelling_on_foot
    daily = 1
    if walked or not is_sick_unless_on_foot(context):
        return daily
    return max(2, 2 * daily)


def next_fatigue(character: Character, now: SagaDate) -> FatigueDue | None:
    """The next thing time does to their Fatigue, `now` included; None if
    nothing is to come. Any passing of time is long enough to clear what is
    Short-Term, so that is due at once, after what already waits."""
    if character.play_state == "In Creation":
        return None
    counted = _next_counted(character)
    if passes_with_time(character) and (counted is None or counted.when > now):
        return FatigueDue(now, "short-term")
    return counted


def passes_with_time(character: Character) -> bool:
    """Whether they have lost Short-Term levels that any move of the date
    gives back."""
    return (
        character.short_term_fatigue > 0
        and character.play_state != "In Creation"
        and not character.baneful_circumstances
    )


def after_passing(context: RuleContext, passing: Passing, when: SagaDate) -> Character:
    """The character once what was due at `when` has come about, so that it is
    due no longer."""
    character = context.character
    match passing:
        case "short-term":
            return replace(character, short_term_fatigue=0)
        case "rest":
            after = regain_fatigue(character, when, long_term=1)
        case "travel":
            after = lose_fatigue(character, when, long_term=travel_loss(context))
    return counting_from(after, when)


def settled(
    context: RuleContext, now: SagaDate
) -> Iterator[tuple[FatigueDue, Character]]:
    """Each night and day of travel that has passed by `now` and still waits to
    be worked out, with the character once it has come about."""
    while (due := _next_counted(context.character)) and due.when <= now:
        after = after_passing(context, due.passing, due.when)
        yield due, after
        context = replace(context, character=after)


def after_date_set(character: Character, now: SagaDate) -> Character:
    """The character once the date is set to `now` by hand, earlier or later:
    what is Short-Term has passed, unless Baneful Circumstances keep it, and
    their nights and days count again from `now`."""
    if character.play_state == "In Creation":
        return character
    left = 0 if passes_with_time(character) else character.short_term_fatigue
    return counting_from(replace(character, short_term_fatigue=left), now)


def still_counting(before: Character, after: Character, now: SagaDate) -> Character:
    """`after`, changed `now` from `before`: what already waits to be worked out
    waits still, and nothing earlier than now is counted besides."""
    due = _next_counted(before)
    waits = due is not None and due.when <= now
    return counting_from(after, moment_before(now) if waits else now)


def counting_from(character: Character, since: SagaDate) -> Character:
    """The character with their nights and days counted from after `since`."""
    counts = _rests(character) or character.travelling_hard
    return replace(character, fatigue_counts_from=since if counts else None)


def _rests(character: Character) -> bool:
    """Whether a night's rest gives them a Long-Term level back (DE p. 404)."""
    kept_from_it = character.not_resting or character.baneful_circumstances
    return character.long_term_fatigue > 0 and not kept_from_it


def _next_counted(character: Character) -> FatigueDue | None:
    since = character.fatigue_counts_from
    if since is None:
        return None
    due: list[FatigueDue] = []
    if _rests(character) and (morning := next_morning(since)):
        due.append(FatigueDue(morning, "rest"))
    if character.travelling_hard and (night := next_night(since)):
        due.append(FatigueDue(night, "travel"))
    return min(due, default=None)
