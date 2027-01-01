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
from ..catalog import (
    DE_BOOK,
    Citation,
    SickUnlessOnFoot,
    TerrorsAtNight,
    WeakenedByCircumstances,
)
from ..records import MOST_FATIGUE, Character, SagaDate, VisHunger
from .breakdown import Breakdown, Line
from .condition import FATIGUE_LEVELS, FatigueLevel, has_days
from .context import RuleContext
from .modifiers import facts_in_force, penalty_total
from .reserves import done_with_reserves

FATIGUE_CITATION = Citation(book=DE_BOOK, page=403, verified=True)

#: What the passing of time does to someone's Fatigue: clears what is
#: Short-Term, does what the night's sleep did, a Long-Term level back if it was
#: sound, or takes one for a day of hard travel.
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
    """What their Fatigue takes from every roll but Soak (DE p. 403)."""
    level = fatigue_level(context.character)
    lost = Line(
        source_id="fatigue",
        label=f"Fatigue ({level.name})",
        amount=level.penalty or 0,
        citation=FATIGUE_CITATION,
    )
    return penalty_total(context, "fatigue_penalty", (lost,))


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
    saga keeps, or fewer than none. What a hunger for vis took is never more than
    the Long-Term levels lost."""
    after = replace(
        character,
        short_term_fatigue=short_term,
        long_term_fatigue=long_term,
        vis_hungers=_hungers_within(character, long_term),
    )
    return still_counting(character, _woken_if_up(after), now)


def _hungers_within(character: Character, long_term: int) -> tuple[VisHunger, ...]:
    room, kept = max(0, long_term), list[VisHunger]()
    for hunger in character.vis_hungers:
        levels = min(hunger.levels_lost, room)
        room -= levels
        kept.append(replace(hunger, levels_lost=levels))
    return tuple(kept)


def _taken_by_hunger(character: Character) -> int:
    """How many of their Long-Term levels no rest gives back, only vis (DE p.
    133)."""
    return sum(hunger.levels_lost for hunger in character.vis_hungers)


def _woken_if_up(character: Character) -> Character:
    """The character, no longer in the sleep a string of terrors ends in if they
    aren't Unconscious."""
    if is_unconscious(character):
        return character
    return replace(character, night_terrors_sleeping_until=None)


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


def has_night_terrors(context: RuleContext) -> bool:
    return any(True for _ in facts_in_force(context, TerrorsAtNight))


def travel_loss(context: RuleContext) -> int:
    """The Long-Term levels a day of hard travel costs (DE p. 408), twice as
    many and two at least for someone it sickens (DE p. 138)."""
    walked = context.character.travelling_on_foot
    daily = 1
    if walked or not is_sick_unless_on_foot(context):
        return daily
    return max(2, 2 * daily)


def next_fatigue(character: Character) -> FatigueDue | None:
    """The next night or day of hard travel to be counted for them, one that
    has already passed included; None if nothing is to come."""
    return _next_counted(character) if has_days(character) else None


def next_hard_travel(character: Character) -> SagaDate | None:
    """The night that ends the next day of hard travel to tire them; None if
    none is to come."""
    since = character.fatigue_counts_from
    if since is None or not has_days(character) or not _travels(character):
        return None
    return next_night(since)


def passes_with_time(character: Character) -> bool:
    """Whether they have lost Short-Term levels, or are drawing on their
    Reserves of Strength, which any move of the date ends. While Baneful
    Circumstances apply it ends neither: the levels stay, so the Fatigue rolls
    for the Reserves are still to be made (DE pp. 106, 119)."""
    return (
        (character.short_term_fatigue > 0 or character.reserves_on)
        and has_days(character)
        and not character.baneful_circumstances
    )


def after_passing(context: RuleContext, passing: Passing, when: SagaDate) -> Character:
    """The character once what was due at `when` has come about, so that it is
    due no longer."""
    character = context.character
    match passing:
        case "short-term":
            after = _without_what_passes(character, when)
        case "rest":
            after = _after_night(context, when)
        case "travel":
            after = lose_fatigue(character, when, long_term=travel_loss(context))
    return counting_from(after, when)


def _without_what_passes(character: Character, last: SagaDate) -> Character:
    """The character once time has left `last`, the moment they were in."""
    after = replace(character, short_term_fatigue=0)
    return _woken_if_up(done_with_reserves(after, last))


def _after_night(context: RuleContext, morning: SagaDate) -> Character:
    """The character as they wake: from a bad night with a Long-Term level lost,
    from the day and night a string of terrors ends in at Winded, or as low as a
    hunger for vis keeps them, and from any other as rest leaves them (DE pp. 133,
    139, 144, 404)."""
    character = context.character
    if character.night_terrors_sleeping_until is not None:
        woken = replace(character, night_terrors_sleeping_until=None)
        levels = max(1, _taken_by_hunger(character))
        return set_fatigue(woken, morning, short_term=0, long_term=levels)
    slept = replace(character, tonights_sleep=None)
    if character.tonights_sleep == "bad":
        tired = lose_fatigue(slept, morning, long_term=1)
        fell = is_unconscious(tired) and not is_unconscious(character)
        if fell and has_night_terrors(context):
            until = next_morning(morning)
            return replace(tired, night_terrors_sleeping_until=until)
        return tired
    return regain_fatigue(slept, morning, long_term=1) if _rests(slept) else slept


def settled(
    context: RuleContext, now: SagaDate
) -> Iterator[tuple[FatigueDue, Character]]:
    """Each night and day of travel that has passed by `now` and still waits to
    be worked out, with the character once it has come about."""
    while (due := _next_counted(context.character)) and due.when <= now:
        after = after_passing(context, due.passing, due.when)
        yield due, after
        context = replace(context, character=after)


def after_date_set(character: Character, was: SagaDate, now: SagaDate) -> Character:
    """The character once the date is set from `was` to `now` by hand, earlier
    or later: what passes with time has passed, unless Baneful Circumstances
    keep it, the night rolled for is no longer tonight, and their nights and
    days count again from `now`."""
    if not has_days(character):
        return character
    after = replace(character, tonights_sleep=None)
    if passes_with_time(after):
        after = _without_what_passes(after, was)
    if after.night_terrors_sleeping_until is not None:
        after = replace(after, night_terrors_sleeping_until=next_morning(now))
    return counting_from(after, now)


def still_counting(before: Character, after: Character, now: SagaDate) -> Character:
    """`after`, changed `now` from `before`: what already waits to be worked out
    waits still, and nothing earlier than now is counted besides."""
    due = _next_counted(before)
    waits = due is not None and due.when <= now
    return counting_from(after, moment_before(now) if waits else now)


def counting_from(character: Character, since: SagaDate) -> Character:
    """The character with their nights and days counted from after `since`."""
    counts = _night_changes(character) or _travels(character)
    return replace(character, fatigue_counts_from=since if counts else None)


def _night_changes(character: Character) -> bool:
    """Whether the next morning does anything to them."""
    asleep = character.night_terrors_sleeping_until is not None
    wakes = asleep and not character.baneful_circumstances
    return wakes or character.tonights_sleep is not None or _rests(character)


def _travels(character: Character) -> bool:
    """Whether a day of hard travel tires them. None does while a string of
    terrors has them asleep (DE p. 139)."""
    asleep = character.night_terrors_sleeping_until is not None
    return character.travelling_hard and not asleep


def _rests(character: Character) -> bool:
    """Whether a night's rest gives them a Long-Term level back (DE p. 404)."""
    kept_from_it = character.not_resting or character.baneful_circumstances
    from_rest = character.long_term_fatigue - _taken_by_hunger(character)
    return from_rest > 0 and not kept_from_it


def _next_counted(character: Character) -> FatigueDue | None:
    since = character.fatigue_counts_from
    if since is None:
        return None
    due: list[FatigueDue] = []
    if _night_changes(character) and (morning := next_morning(since)):
        wakes = character.night_terrors_sleeping_until or morning
        due.append(FatigueDue(max(morning, wakes), "rest"))
    if _travels(character) and (night := next_night(since)):
        due.append(FatigueDue(night, "travel"))
    return min(due, default=None)
