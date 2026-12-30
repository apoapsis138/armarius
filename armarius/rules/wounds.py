"""Wounds: what a Damage Total does past someone's Soak, what their wounds take
from a roll, and death (DE pp. 75, 78, 135, 404-405)."""

from __future__ import annotations

import secrets
from collections import Counter
from dataclasses import replace

from ..calendarium import days_between, days_later
from ..catalog import DE_BOOK, AggravatedByBotch, CantDieUntilMet, Citation
from ..records import (
    UNNAMED,
    WOUND_LEVELS,
    Character,
    SagaDate,
    Wound,
    WoundCause,
    WoundLevel,
)
from .breakdown import Breakdown, Line
from .condition import (
    WOUND_PENALTIES,
    Severity,
    has_days,
    is_incapacitated,
    wound_ranges,
)
from .context import RuleContext
from .fatigue import counting_from
from .modifiers import facts_in_force, penalty_total
from .reserves import done_with_reserves

WOUND_CITATION = Citation(book=DE_BOOK, page=404, verified=True)


def wound_dealt(past_soak: int, size: int) -> Severity | None:
    """What damage does to someone of that Size, by how far it passed their
    Soak; None if it didn't (DE p. 404)."""
    for each in wound_ranges(size):
        if past_soak >= each.low and (each.high is None or past_soak <= each.high):
            return each.name
    return None


def wound_penalty(context: RuleContext) -> Breakdown:
    """What their wounds take from every roll but Soak and Recovery: the
    penalties of all of them together (DE pp. 404-405). What they hold changes
    that total once, and only where there is a penalty (DE pp. 78, 135)."""
    counted = Counter[WoundLevel]()
    if context.character.play_state != "In Creation":
        counted.update(wound.level for wound in context.character.wounds)
    lines = tuple(
        Line(
            source_id="wounds",
            label=_named(level, counted[level]),
            amount=counted[level] * penalty,
            citation=WOUND_CITATION,
        )
        for level in WOUND_LEVELS
        if counted[level] and (penalty := WOUND_PENALTIES[level])
    )
    return penalty_total(context, "wound_penalty", lines)


def _named(level: WoundLevel, count: int) -> str:
    return f"{level} Wound" if count == 1 else f"{count} {level} Wounds"


def cant_die(context: RuleContext) -> bool:
    """Whether a condition put on their death is still to be met (DE p. 75)."""
    return not context.character.death_prophecy_met and has_death_prophecy(context)


def has_death_prophecy(context: RuleContext) -> bool:
    return any(True for _ in facts_in_force(context, CantDieUntilMet))


def wounded(
    character: Character, now: SagaDate, level: WoundLevel, cause: WoundCause
) -> Character:
    """The character with one more wound. ValueError for more than a saga
    keeps."""
    return _with(character, level, cause, taken=now, counted=now)


def harm_of(character: Character) -> tuple[object, ...]:
    """All that a roll for one of their wounds can change."""
    return (
        character.wounds,
        character.lingering_injury_aggravated,
        character.incapacitated_penalty,
        character.dead_on,
        character.death_cause,
        character.death_past_soak,
    )


def with_wounds(character: Character, wounds: tuple[Wound, ...]) -> Character:
    """The character with those wounds alone. What a time Incapacitated takes
    from its rolls ends with it."""
    dying = any(each.level == "Incapacitating" for each in wounds)
    penalty = character.incapacitated_penalty if dying else 0
    return replace(character, wounds=wounds, incapacitated_penalty=penalty)


def killed(
    character: Character, now: SagaDate, cause: WoundCause, past_soak: int | None
) -> Character:
    """The character, dead: of damage that passed their Soak by so much, whose
    wound isn't among the ones they had, or of a wound that is, with None."""
    return replace(character, dead_on=now, death_cause=cause, death_past_soak=past_soak)


def brought_back(character: Character, now: SagaDate) -> Character:
    """The character with their death taken back: Incapacitated by the wound that
    killed them, one they had or one more, and with nothing counted of the days
    they were dead. ValueError for someone alive."""
    died = character.dead_on
    if died is None or character.death_cause is None:
        raise ValueError(f"{character.name or UNNAMED} isn't dead.")

    def counting_again(wound: Wound) -> Wound:
        return replace(wound, interval_from=_without_days_dead(wound, died, now))

    injury = character.lingering_injury_aggravated
    alive = replace(
        character,
        dead_on=None,
        death_cause=None,
        death_past_soak=None,
        epitaph="",
        wounds=tuple(counting_again(wound) for wound in character.wounds),
        lingering_injury_aggravated=injury and counting_again(injury),
    )
    hurt = alive
    if character.death_past_soak is not None or not is_incapacitated(alive):
        hurt = _with(
            alive,
            "Incapacitating",
            character.death_cause,
            taken=died,
            counted=now,
        )
    if now == died:
        return hurt
    rested = done_with_reserves(
        replace(hurt, tonights_sleep=None, night_terrors_sleeping_until=None), died
    )
    return counting_from(rested, now)


def aggravated(context: RuleContext) -> Character:
    """The character with their Lingering Injury aggravated, to recover as a
    Light Wound does from now on (DE p. 135). ValueError if they have none, or
    it is already."""
    character = context.character
    name = character.name or UNNAMED
    if not any(True for _ in facts_in_force(context, AggravatedByBotch)):
        raise ValueError(f"{name} has no injury to aggravate.")
    if character.lingering_injury_aggravated is not None:
        raise ValueError(f"{name}'s injury is already aggravated.")
    now = context.saga.date
    injury = _new_wound("Light", "injury", taken=now, counted=now)
    return replace(character, lingering_injury_aggravated=injury)


def is_aggravated_by(context: RuleContext, *, botched: bool) -> bool:
    """Whether a roll, made as `context` says, aggravates an injury of theirs by
    its botch."""
    character = context.character
    return (
        botched
        and has_days(character)
        and character.lingering_injury_aggravated is None
        and any(
            fact.circumstance in context.claimed_circumstances
            for *_, fact in facts_in_force(context, AggravatedByBotch)
        )
    )


def _without_days_dead(wound: Wound, died: SagaDate, now: SagaDate) -> SagaDate:
    """When a wound counts from, so that the days it had counted before they died
    still count. A date set back to before they died starts it again."""
    if now < died:
        return now
    counted = days_later(min(wound.interval_from, died), days_between(died, now))
    # From a night to a morning is less than the days between them.
    return min(counted, now)


def _with(
    character: Character,
    level: WoundLevel,
    cause: WoundCause,
    *,
    taken: SagaDate,
    counted: SagaDate,
) -> Character:
    wound = _new_wound(level, cause, taken=taken, counted=counted)
    return replace(character, wounds=(*character.wounds, wound))


def _new_wound(
    level: WoundLevel, cause: WoundCause, *, taken: SagaDate, counted: SagaDate
) -> Wound:
    return Wound(
        id=secrets.token_hex(16),
        level=level,
        cause=cause,
        day_taken=taken,
        interval_from=counted,
    )
