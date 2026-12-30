"""Recovery from wounds: when each is next rolled for, what is added to the die,
and what the roll does (DE pp. 405-406).

Pattern: State machine, reduced to a table and a plain function. A wound's level
is its state, and the table says when it leaves it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from types import MappingProxyType
from typing import Final, Literal, NamedTuple

from ..calendarium import Interval, later, next_morning, next_night
from ..catalog import DE_BOOK, Citation, HalvedOutsideSpecialty
from ..records import (
    WOUND_LEVELS,
    AbilityKey,
    Character,
    MagicalAid,
    Medic,
    SagaDate,
    Wound,
    WoundCause,
    WoundLevel,
)
from .abilities import ability_held, specialty_in_use
from .ability_use import ability_score_total
from .breakdown import Breakdown, Line
from .characteristics import characteristic_total
from .condition import has_days, is_incapacitated
from .context import RuleContext
from .modifiers import collect_modifiers, facts_in_force
from .wounds import cant_die, killed, with_wounds

RECOVERY_CITATION = Citation(book=DE_BOOK, page=405, verified=True)
#: Magical aid, and Medicine for a disease or a poison.
AID_CITATION = Citation(book=DE_BOOK, page=406, verified=True)

#: What a stable wound adds to its next Recovery roll (DE p. 405).
STABLE_BONUS: Final = 3

#: What a Recovery roll does to a wound.
RecoveryResult = Literal["better", "stable", "worse"]


class RecoveryStep(NamedTuple):
    """One row of the Wound Recovery table."""

    #: How long to the next roll; None for one at each sunrise and sunset.
    interval: Interval | None
    stable: int
    better: int


#: The Wound Recovery table, and Incapacitation as a row of it: they live on a
#: total above 0, and all their Incapacitating Wounds are Heavy on 9 (DE p. 405).
RECOVERY_TABLE: Final[Mapping[WoundLevel, RecoveryStep]] = MappingProxyType(
    {
        "Light": RecoveryStep("week", 4, 10),
        "Medium": RecoveryStep("month", 6, 12),
        "Heavy": RecoveryStep("season", 9, 15),
        "Incapacitating": RecoveryStep(None, 1, 9),
    }
)


class RecoveryDue(NamedTuple):
    when: SagaDate
    #: The wound rolled for: the one taken first, where one roll is for every
    #: Incapacitating Wound.
    wound: Wound


def recovery_result(level: WoundLevel, total: int) -> RecoveryResult:
    step = RECOVERY_TABLE[level]
    return (
        "better"
        if total >= step.better
        else "stable"
        if total >= step.stable
        else "worse"
    )


def recoveries_due(character: Character) -> tuple[RecoveryDue, ...]:
    """The next Recovery roll for each of their wounds, with one for all that
    are Incapacitating: the more serious first, then the one taken first. None
    are due while Baneful Circumstances keep their wounds from healing (DE p.
    119)."""
    return () if character.baneful_circumstances else _next_rolls(character)


def _next_rolls(character: Character) -> tuple[RecoveryDue, ...]:
    if not has_days(character):
        return ()
    ordered = _worst_first(character)
    due: list[RecoveryDue] = []
    dying = [each for each in ordered if each.level == "Incapacitating"]
    if dying:
        since = _counted_from(character, dying[0])
        ends = [end for end in (next_morning(since), next_night(since)) if end]
        if ends:
            due.append(RecoveryDue(min(ends), dying[0]))
    for wound in ordered[len(dying) :]:
        if (interval := RECOVERY_TABLE[wound.level].interval) is None:
            continue
        try:
            due.append(RecoveryDue(later(wound.interval_from, interval), wound))
        except ValueError:
            # The calendar ends before the interval does.
            continue
    return tuple(due)


def recovery_waiting(
    character: Character, now: SagaDate, wound_id: str
) -> Wound | None:
    """The wound a Recovery roll that waits by `now` is for, if `wound_id` is
    one it covers."""
    return _waiting(character, recoveries_due(character), now, wound_id)


def _waiting(
    character: Character, rolls: tuple[RecoveryDue, ...], now: SagaDate, wound_id: str
) -> Wound | None:
    asked = next((each for each in character.wounds if each.id == wound_id), None)
    if asked is None:
        return None
    for when, wound in rolls:
        together = wound.level == "Incapacitating" == asked.level
        if when <= now and (wound.id == asked.id or together):
            return wound
    return None


def _counted_from(character: Character, wound: Wound) -> SagaDate:
    """When the interval a roll for `wound` ends began: for one roll for every
    Incapacitating Wound, the earliest of theirs."""
    if wound.level != "Incapacitating":
        return wound.interval_from
    return min(
        each.interval_from
        for each in character.wounds
        if each.level == "Incapacitating"
    )


def worst_wound(character: Character) -> Wound | None:
    """Their most serious wound, and between equals the one taken first."""
    return next(iter(_worst_first(character)), None)


def _worst_first(character: Character) -> list[Wound]:
    return sorted(
        character.wounds,
        key=lambda each: (-WOUND_LEVELS.index(each.level), each.day_taken),
    )


def medic_for(character: Character, cause: WoundCause) -> Medic | None:
    return character.chirurgeon if cause == "injury" else character.physician


def recovery_roll(context: RuleContext, wound: Wound) -> tuple[Breakdown, Line]:
    """What is added to the die to recover from a wound, and what keeps it from
    getting worse (DE p. 405). `context.medic` is the character who tends it,
    if one does."""
    character = context.character
    stamina = characteristic_total(context, "stamina", RECOVERY_CITATION)
    tended = _tended(context, wound)
    aid = character.magical_aid
    since = _counted_from(character, wound)
    helped = aid.bonus if aid and _covers(aid, since, context.saga.date) else 0
    dying = wound.level == "Incapacitating"
    ran = -character.incapacitated_penalty if dying else wound.bonus
    added, unknown = collect_modifiers(context, "recovery")
    others = (
        ("medic", f"Medic's {_ability_name(context, wound.cause)}", tended),
        ("magical_aid", "Magical aid", helped),
        ("recovery_so_far", "Recovery rolls so far", ran),
    )
    terms = Breakdown(
        total_kind="recovery",
        lines=(
            *stamina.lines,
            *(
                _line(source_id, label, amount)
                for source_id, label, amount in others
                if amount
            ),
            *added,
        ),
        botch_dice=stamina.botch_dice,
        unknown=unknown,
        notes=stamina.notes,
    )
    label = "Ease Factor to live" if dying else "Stable Ease Factor"
    return terms, _line("ease_factor", label, RECOVERY_TABLE[wound.level].stable)


def _line(source_id: str, label: str, amount: int) -> Line:
    page = AID_CITATION if source_id == "magical_aid" else RECOVERY_CITATION
    return Line(source_id=source_id, label=label, amount=amount, citation=page)


def _covers(aid: MagicalAid, since: SagaDate, now: SagaDate) -> bool:
    """Whether it lasts for all of an interval (DE p. 406), counted in whole
    days."""
    began, ends = replace(since, night=False), replace(now, night=False)
    return aid.first_day <= began and ends <= aid.last_day


def _ability_name(context: RuleContext, cause: WoundCause) -> str:
    ability = context.catalog.tends(cause)
    return ability.name if ability else "score"


def _tended(context: RuleContext, wound: Wound) -> int:
    """What the medic adds: their score as it is on the day of the roll, or
    nothing from one who is dead, Incapacitated or gone."""
    medic = medic_for(context.character, wound.cause)
    if medic is None:
        return 0
    if medic.character_id is None:
        return medic.score
    who = context.medic
    ability = context.catalog.tends(wound.cause)
    if who is None or ability is None or not has_days(who) or is_incapacitated(who):
        return 0
    tending = RuleContext(
        saga=context.saga, character=who, place=context.place, catalog=context.catalog
    )
    held = ability_held(who, ability.id, "")
    if not held.xp:
        return 0
    ticked = wound.id in medic.specialization_fits
    fits = ticked and bool(specialty_in_use(tending, held))
    score = ability_score_total(tending, ability, specialty=fits).total
    key = AbilityKey(ability.id, "")
    halved = not ticked and any(
        fact.names(key) for *_, fact in facts_in_force(tending, HalvedOutsideSpecialty)
    )
    # Rounded down, as whatever the book doesn't say is (DE p. 6).
    return score // 2 if halved else score


def after_recovery(context: RuleContext, wound: Wound, total: int) -> Character:
    """The character once a Recovery roll for `wound` came to `total` (DE p.
    405). One for an Incapacitating Wound is for all of them."""
    character, now = context.character, context.saga.date
    result = recovery_result(wound.level, total)
    if wound.level == "Incapacitating":
        if result == "better":
            return _changed(character, now, level="Heavy")
        again = _changed(character, now, level="Incapacitating")
        if result == "worse" and not cant_die(context):
            return killed(again, now, wound.cause, None)
        return replace(again, incapacitated_penalty=again.incapacitated_penalty + 1)
    if result == "stable":
        after = replace(wound, interval_from=now, bonus=wound.bonus + STABLE_BONUS)
        return _with_one(character, wound, after)
    at = WOUND_LEVELS.index(wound.level) + (1 if result == "worse" else -1)
    after = (
        replace(wound, level=WOUND_LEVELS[at], interval_from=now, bonus=0)
        if at >= 0
        else None
    )
    return _with_one(character, wound, after)


def after_overdoing_it(context: RuleContext, wound: Wound, total: int) -> Character:
    """The character once the roll for doing too much with `wound` came to
    `total`: it can make the wound worse and does nothing else (DE p. 405)."""
    if recovery_result(wound.level, total) != "worse":
        return context.character
    if wound.level == "Incapacitating" and cant_die(context):
        return context.character
    return after_recovery(context, wound, total)


def recovery_from(character: Character, since: SagaDate) -> Character:
    """The character with each wound's interval begun again from `since`."""
    begun = tuple(replace(each, interval_from=since) for each in character.wounds)
    return replace(character, wounds=begun)


def recovery_with_aid(
    character: Character, aid: MagicalAid, now: SagaDate
) -> Character:
    """The character with each interval begun again from when `aid` did, but for
    a wound whose roll already waits, or will once their circumstances are no
    longer baneful. ValueError if the aid is still to come or is over."""
    today = replace(now, night=False)
    if not aid.first_day <= today <= aid.last_day:
        raise ValueError("An interval begins again only while the aid lasts.")
    since = now if aid.first_day == today else aid.first_day
    rolls = _next_rolls(character)
    return replace(
        character,
        wounds=tuple(
            each
            if _waiting(character, rolls, now, each.id)
            else replace(each, interval_from=max(each.interval_from, since))
            for each in character.wounds
        ),
    )


def _changed(character: Character, now: SagaDate, *, level: WoundLevel) -> Character:
    """The character with each Incapacitating Wound at `level`, counted from
    `now`."""
    return with_wounds(
        character,
        tuple(
            replace(each, level=level, interval_from=now, bonus=0)
            if each.level == "Incapacitating"
            else each
            for each in character.wounds
        ),
    )


def _with_one(character: Character, wound: Wound, after: Wound | None) -> Character:
    changed = (after if each == wound else each for each in character.wounds)
    return with_wounds(character, tuple(each for each in changed if each))
