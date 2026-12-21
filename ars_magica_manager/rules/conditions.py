"""Conditions: the named states spells leave on whoever they land on, each
holding Modifiers for the spell's Duration (ADR 0002). While one holds,
its Modifiers count on every total that collects the holder's effects: a
Condition is one more effect source beside the Virtues and Flaws. A
Diameter Condition ends by itself after twenty rounds of the fight it
began in, or when that fight ends or begins again; the storyguide ends
any other."""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from ..models import (
    CHARACTER_FIGHTER,
    DIAMETER,
    Character,
    Combatant,
    Condition,
    Fight,
    Modifier,
    Saga,
    VirtueFlawInstance,
)
from . import effects, rounding
from .breakdown import Line

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Ten: Hermetic Magic, Durations, "
    "p. 304 (Diameter: about twenty combat rounds)"
)
#: The rounds a Diameter Condition holds in its fight (DE p. 304).
DIAMETER_ROUNDS = 20
#: The `kind` a Condition's effects carry in a breakdown.
KIND = "condition"
#: The modifier type of a healing spell's bonus to Recovery rolls.
MAGICAL_AID = "magical_aid"
AID_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, magical aid "
    "to Recovery rolls, p. 406; Chapter Nine: Hermetic Magic, Durations, p. 304"
)
#: How many days into a season each Duration holds for certain (DE p.
#: 304): Sun until the next sunrise or sunset, Moon until the new and the
#: full moon have both set, Ring and Year past the season's end. A Condition
#: of any other Duration never lasts a whole recovery interval.
REACH: dict[str, float] = {"Sun": 0.5, "Moon": 14, "Ring": math.inf, "Year": math.inf}
#: The season ends a Year Condition holds through: it ends at the fourth
#: equinox or solstice after its casting (DE p. 304).
YEAR_SEASONS = 4
#: Durations a magus may recast at the end of their period so the effect
#: is continuous (DE p. 304).
RECASTABLE: tuple[str, ...] = ("Diameter", "Sun", "Moon", "Year")
#: The Durations that end inside a season (DE p. 304): a Condition with
#: one, unless kept up, can't last a season's work.
RECOVERY_EXPIRY: dict[str, float] = {
    "Momentary": 1,
    "Concentration": 1,
    "Diameter": 1,
    "Sun": 0.5,
    "Moon": 28,
}
PASSING = tuple(RECOVERY_EXPIRY)


@dataclass(frozen=True)
class _Entry:
    """A Condition as the effect lookup sees a catalog entry."""

    id: str
    name: str
    modifiers: list[Modifier]
    type: str = "Condition"


def source(conditions: Sequence[Condition]) -> effects.EffectSource:
    """The Conditions on a holder as a source for the shared effect lookup:
    each is an instance of itself."""
    return effects.EffectSource(
        KIND,
        [VirtueFlawInstance(vf_id=c.id) for c in conditions],
        {c.id: _Entry(c.id, c.name, c.modifiers) for c in conditions},
    )


def amount(conditions: Sequence[Condition], applies_to: str) -> int:
    """What the Conditions add to one total of a typed fighter or creature,
    whose figures are written down rather than worked out, rounded down
    (DE p. 6)."""
    return rounding.round_down(
        effects.amount_total(effects.collect([source(conditions)], applies_to))
    )


def name(condition: Condition) -> str:
    """The Condition's name, or a stand-in when it has none."""
    return condition.name or "(unnamed)"


def can_keep_up(condition: Condition) -> bool:
    """Whether `condition` may be kept up by recasting its spell: any
    Condition from a Diameter, Sun, Moon or Year spell (DE p. 304)."""
    return not condition.virtue_id and condition.duration in RECASTABLE


def holding(holder: object, days: float, *, elapsed: bool = False) -> list[Condition]:
    """The holder's Conditions that hold an interval ending `days` from
    its start: kept up, or a Duration reaching that far; at 0 days, a roll
    made now, every one. `elapsed` for an interval just played on the
    recovery clock: a Duration the clock ends counts only once it has held
    the whole interval (DE p. 406)."""
    held: Sequence[Condition] = getattr(holder, "conditions", ())
    return [
        condition
        for condition in held
        if condition.kept_up
        or days <= 0
        or (
            condition.duration in REACH
            and (
                condition.days >= days
                if elapsed and condition.duration in RECOVERY_EXPIRY
                else REACH[condition.duration] >= days
            )
        )
    ]


def line_source(effect: effects.Effect, other: str) -> str:
    """The source a breakdown line for `effect` names: a Condition's own
    kind, or `other` for a Virtue or Flaw."""
    return KIND if effect.kind == KIND else other


def lasting_season(holder: object) -> list[Condition]:
    """The holder's Conditions that last a season's work, for its lab,
    study and writing totals: kept up, or of a Duration the season doesn't
    end (a Virtue's state, Ring, Year, or one the storyguide entered with
    none)."""
    held: Sequence[Condition] = getattr(holder, "conditions", ())
    return [c for c in held if c.kept_up or c.duration not in PASSING]


def magical_aid(character: Character, days: float, *, elapsed: bool = False) -> int:
    """The magical aid to a Recovery roll whose interval ends `days` from
    its start: the better of the aid entered by hand and each Condition's
    that holds the whole interval, never their sum (DE p. 406)."""
    held = [
        modifier.amount
        for condition in holding(character, days, elapsed=elapsed)
        for modifier in condition.modifiers
        if modifier.applies_to == MAGICAL_AID and modifier.amount
    ]
    return rounding.round_down(max([character.wounds.aid, *held]))


def aid_lines(
    character: Character,
    days: float,
    source: str = AID_SOURCE,
    *,
    elapsed: bool = False,
) -> list[Line]:
    """The Magical aid line of a Recovery-like roll's total, for an
    interval ending `days` from its start; none without aid."""
    aid = magical_aid(character, days, elapsed=elapsed)
    return [Line("Magical aid", amount=aid, source=source)] if aid else []


def _on_the_clock(character: Character) -> list[Condition]:
    return [
        condition
        for condition in character.conditions
        if not (condition.virtue_id or condition.kept_up)
        and condition.duration in RECOVERY_EXPIRY
    ]


def age(character: Character, days: float) -> None:
    """Add `days` to each temporary Condition's time held, before that
    half-day's Recovery rolls ask what held their interval."""
    for condition in _on_the_clock(character):
        condition.days += days


def expire(character: Character) -> list[str]:
    """End each temporary Condition whose Duration has run out (DE p. 304)."""
    return [
        _expire(character, condition)
        for condition in _on_the_clock(character)
        if condition.days >= RECOVERY_EXPIRY[condition.duration]
    ]


def _expire(character: Character, condition: Condition) -> str:
    character.conditions.remove(condition)
    return f"{name(condition)} ends ({condition.duration})."


def season_end(character: Character) -> list[str]:
    """End temporary Conditions and each Year one at its fourth season's end."""
    lines: list[str] = []
    for condition in list(character.conditions):
        if condition.virtue_id or condition.kept_up:
            continue
        if condition.duration == "Year":
            condition.seasons_held += 1
            if condition.seasons_held < YEAR_SEASONS:
                continue
        elif condition.duration not in PASSING:
            continue
        lines.append(_expire(character, condition))
    return lines


def end(holder: Character | Combatant, condition_id: str) -> Condition | None:
    """End the Condition `condition_id` on `holder`; the one ended, or None
    when it holds no such Condition."""
    found = next((c for c in holder.conditions if c.id == condition_id), None)
    if found is not None:
        holder.conditions.remove(found)
    return found


def refresh(holder: Character | Combatant, made: Condition) -> Condition | None:
    """Put `made` on `holder`: in place of the Condition its spell already
    left there (the same spell and name), so a spell cast again starts its
    Condition anew rather than stacking it; else beside the rest. The one
    replaced, None for none. A Virtue's state is never replaced. A spell's
    aid kept up stays kept up: casting it again is what keeps it up."""
    old = next(
        (
            c
            for c in holder.conditions
            if made.spell_id
            and c.spell_id == made.spell_id
            and c.name == made.name
            and not c.virtue_id
        ),
        None,
    )
    if old is None:
        holder.conditions.append(made)
    else:
        made.kept_up = made.kept_up or old.kept_up
        holder.conditions[holder.conditions.index(old)] = made
    return old


def swap(holder: Character | Combatant, condition_id: str, back: Condition) -> None:
    """Put `back` in place of the Condition `condition_id` on `holder`, if
    it still holds (one ended since stays ended)."""
    at = next(
        (i for i, c in enumerate(holder.conditions) if c.id == condition_id), None
    )
    if at is not None:
        holder.conditions[at] = back


def _holders(saga: Saga, fight: Fight) -> Iterator[Character | Combatant]:
    """Whoever bears each combatant's state: its sheet, else itself."""
    for side in fight.sides:
        for combatant in side.combatants:
            character = (
                saga.character(combatant.ref_id)
                if combatant.kind == CHARACTER_FIGHTER
                else None
            )
            yield character if character is not None else combatant


def lapse(saga: Saga, fight: Fight, *, every: bool = False) -> list[str]:
    """End every Diameter Condition begun in `fight` that has held for
    twenty rounds of it (with `every`, all of them: the fight is over or
    begins again); a line for each."""
    lines: list[str] = []
    for holder in _holders(saga, fight):
        for condition in list(holder.conditions):
            if (
                condition.duration == DIAMETER
                and not condition.kept_up
                and condition.fight_id == fight.id
                and (every or fight.round - condition.round >= DIAMETER_ROUNDS)
            ):
                holder.conditions.remove(condition)
                lines.append(f"{holder.name}'s {condition.name} ends (Diameter).")
    return lines
