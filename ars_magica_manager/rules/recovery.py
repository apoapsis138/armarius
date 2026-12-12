"""Recovery from wounds and Fatigue (DE pp. 403-406).

- **Recovery Total** = Stamina + the medic's Chirurgy (for an injury) or
  Medicine (for a disease, poison or deprivation) + magical aid + stress
  die (DE p. 405). The app adds what the books add to it: the stable rolls'
  +3s, the laboratory's Health for those who live in it (p. 289), a
  familiar's Bronze Cord (p. 267), Virtues such as Rapid Convalescence,
  half a Healing-aligned Magic aura's strength, rounded up (Realms of
  Power: Magic p. 16), and minus an Infernal aura's strength where they
  live (Realms of Power: The Infernal p. 12, where a disease never
  improves). Recovery rolls don't take
  the Wound Penalty.
- **Intervals and Ease Factors**: Light weekly, Stable 4, Improvement 10;
  Medium monthly, 6 and 12; Heavy once a season, 9 and 15. At or over
  Improvement the wound improves a level; at or over Stable it stays, with
  +3 to its later rolls; below, it worsens (infection).
- **Incapacitated**: two rolls a day; 0 or less dies; 9+ makes it Heavy;
  anything else a cumulative -1 to later rolls.
- **A season** plays these out week by week: 13 weeks, a Medium wound
  rolling every fourth week (and the season's last), a Heavy one at the
  season's end, an Incapacitating one first, twice a day until it ends.
- **Fatigue** is rested away within hours (short-term) or a night a level
  (long-term), so a season clears it.

With the Art & Academe medicine option, an injury's medic's Chirurgy is
instead first aid and palliative care, half the Chirurgy of each (pp.
61-62), and a chirurgeon may try a surgical intervention when a roll fails
(p. 62; rules.chirurgy). Without it the Definitive Edition's rule is used:
the medic's whole Chirurgy, and no intervention.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

from .. import catalog
from ..models import Character, Saga, Wounds, WoundState, without_one
from ..models.character import WOUND_SEVERITIES, WoundSeverity
from ..models.common import WOUND_SOURCES, is_one_of
from . import (
    aura_kinds,
    chirurgy,
    conditions,
    derived,
    dice,
    disease,
    effects,
    fatigue,
    lab_stats,
    realms,
    roll_engine,
)
from .breakdown import Breakdown, Line
from .roll_engine import RollContext
from .scores import effective_ability, sources

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, Recovering "
    "From Wounds, pp. 405-406"
)
HEALTH_SOURCE = "Ars Magica Definitive Edition, Laboratory Health, p. 289"
CORD_SOURCE = "Ars Magica Definitive Edition, Bronze Cord, p. 267"
INFERNAL_SOURCE = "Realms of Power: The Infernal, Effects of an Infernal Aura, p. 12"

INJURY: Final = "injury"
#: The severities wounds take, least first (the incapacitated flag is the
#: last).
SEVERITIES = WOUND_SEVERITIES
#: What a Recovery roll that heals a Light wound leaves.
HEALED: Final = "healed"
#: severity -> (interval, Stable Ease Factor, Improvement Ease Factor).
TABLE: dict[WoundSeverity, tuple[str, int, int]] = {
    "light": ("week", 4, 10),
    "medium": ("month", 6, 12),
    "heavy": ("season", 9, 15),
}
STABLE_BONUS = 3
INCAPACITATED_DIES = 0  # a roll of this or less
INCAPACITATED_RECOVERS = 9
WEEKS = 13  # in a season
MONTH_WEEKS = (4, 8, 13)  # when a Medium wound rolls within a season
DAYS = 91
HALF_DAY = disease.HALF_DAY  # between an Incapacitating wound's rolls


def medic_ability(source: str) -> str:
    """The Ability that tends a wound: Chirurgy for an injury, Medicine for
    the rest (DE p. 405)."""
    return "Chirurgy" if source == INJURY else "Medicine"


# -- the counts and the states --


def states(wounds: Wounds) -> list[WoundState]:
    """Each wound's state, lined up with the counts: the kept states of
    each severity first, then plain injuries for the rest."""
    counts = {
        "light": wounds.light,
        "medium": wounds.medium,
        "heavy": wounds.heavy,
        "incapacitating": 1 if wounds.incapacitated else 0,
    }
    found: list[WoundState] = []
    for severity in SEVERITIES:
        kept = [s for s in wounds.states if s.severity == severity]
        for index in range(counts[severity]):
            found.append(kept[index] if index < len(kept) else WoundState(severity))
    return found


def set_states(wounds: Wounds, found: Sequence[WoundState]) -> None:
    """Make the counts what `found` says, and keep it as the states."""
    wounds.light = sum(s.severity == "light" for s in found)
    wounds.medium = sum(s.severity == "medium" for s in found)
    wounds.heavy = sum(s.severity == "heavy" for s in found)
    wounds.incapacitated = any(s.severity == "incapacitating" for s in found)
    wounds.states = list(found)
    if not wounds.incapacitated:
        wounds.crisis = 0


def add_wound(wounds: Wounds, severity: str, source: str = INJURY) -> None:
    """One more wound of `severity` ("dead" marks the character dead)."""
    if severity == "dead":
        wounds.dead = True
        return
    if not is_one_of(severity, SEVERITIES) or not is_one_of(source, WOUND_SOURCES):
        raise ValueError(f"There is no {severity!r} wound from {source!r}.")
    found = states(wounds)
    if severity == "incapacitating" and wounds.incapacitated:
        return  # one Incapacitating wound is the state, not a count
    found.append(WoundState(severity, source))
    set_states(wounds, found)


def heal_wound(wounds: Wounds, severity: str) -> None:
    """One fewer wound of `severity`, its state gone with it: a plain wound
    first, so those that matter for Recovery stay, else the most recent
    ("dead" clears the mark, as add_wound sets it)."""
    if severity == "dead":
        wounds.dead = False
        return
    set_states(wounds, without_one(states(wounds), severity))


# -- the Recovery Total --


def medic(
    saga: Saga | None, character: Character, ability: str, days: float
) -> tuple[str, int]:
    """Who tends the wound: the best `ability` among the character's
    covenant-mates (not the patient), with the score and the Conditions
    that hold the wound's interval of `days`, as the patient's own do;
    ("", 0) for none."""
    if saga is None or character.covenant_id is None:
        return "", 0
    best = ("", 0)
    for other in saga.characters:
        if other.id == character.id or other.covenant_id != character.covenant_id:
            continue
        if other.wounds.dead:
            continue
        score = effective_ability(other, ability, days=days)
        if score > best[1]:
            best = (other.name, score)
    return best


def _nurse(saga: Saga | None, character: Character) -> Character | None:
    """Who gives an injured character palliative care: the covenant-mate
    with the most Chirurgy, his palliative care specialty counted."""
    if saga is None or character.covenant_id is None:
        return None
    found = [
        other
        for other in saga.characters
        if other.id != character.id
        and other.covenant_id == character.covenant_id
        and not other.wounds.dead
        and chirurgy.chirurgy(other, chirurgy.PALLIATIVE) > 0
    ]
    return max(
        found, key=lambda c: chirurgy.chirurgy(c, chirurgy.PALLIATIVE), default=None
    )


def _infernal_aura(saga: Saga | None, character: Character) -> int:
    if saga is None:
        return 0
    aura, realm = realms.home_aura(saga, character)
    return aura if realm == "Infernal" else 0


def interval_days(severity: str) -> float:
    """The days between a wound's Recovery rolls: half a day for an
    Incapacitating one's twice-daily rolls."""
    if severity in TABLE:
        return disease.INTERVAL_DAYS[TABLE[severity][0]]
    return HALF_DAY


@dataclass(frozen=True)
class RecoveryInputs:
    """The wound a Recovery roll is for, and the days its interval lasts,
    which say which Conditions and magical aid hold it out."""

    state: WoundState
    interval: float


def _stamina(context: RollContext, _inputs: RecoveryInputs) -> list[Line]:
    stamina = context.roller.characteristics.stamina
    return [Line("Stamina", amount=stamina, source=SOURCE)]


def _medic(context: RollContext, inputs: RecoveryInputs) -> list[Line]:
    """The medic's Chirurgy or Medicine, or with Art & Academe's medicine
    an injury's first aid and palliative care."""
    saga, character = context.saga, context.roller
    ability = medic_ability(inputs.state.source)
    if ability == chirurgy.ABILITY and chirurgy.on(saga):
        nurse = _nurse(saga, character)
        return chirurgy.care_lines(
            inputs.state.first_aid,
            nurse.name if nurse else "",
            chirurgy.chirurgy(nurse, chirurgy.PALLIATIVE) if nurse else 0,
        )
    name, score = medic(saga, character, ability, inputs.interval)
    return [Line(f"{ability} ({name})", amount=score, source=SOURCE)] if score else []


def _stable(_context: RollContext, inputs: RecoveryInputs) -> list[Line]:
    bonus = inputs.state.bonus
    return [Line("Stable rolls", amount=bonus, source=SOURCE)] if bonus else []


def _aid(context: RollContext, inputs: RecoveryInputs) -> list[Line]:
    return conditions.aid_lines(context.roller, inputs.interval)


def _home(context: RollContext, _inputs: RecoveryInputs) -> list[Line]:
    """The laboratory's Health for one who lives in it, and a familiar's
    Bronze Cord."""
    saga, character = context.saga, context.roller
    if saga is None:
        return []
    lines: list[Line] = []
    lab = saga.laboratory(character.assigned_lab_id)
    if lab is not None:
        by_id = catalog.load_lab_virtue_flaw_catalog_by_id()
        health = lab_stats.lab_characteristic_total(lab, by_id, "health", saga)[3]
        if health:
            lines.append(Line("Laboratory Health", amount=health, source=HEALTH_SOURCE))
    familiar = saga.familiar_of(character.id)
    if familiar is not None and familiar.bronze_cord:
        lines.append(
            Line("Bronze Cord", amount=familiar.bronze_cord, source=CORD_SOURCE)
        )
    return lines


def _held(context: RollContext, inputs: RecoveryInputs) -> list[Line]:
    """The Virtues and the Conditions holding the interval that change
    Recovery rolls (Rapid Convalescence)."""
    character = context.roller
    held = sources(character, conditions.holding(character, inputs.interval))
    return [
        Line(
            effect.name,
            amount=effect.modifier.amount,
            source=conditions.line_source(effect, ""),
        )
        for effect in effects.collect(held, "recovery")
        if effect.modifier.amount
    ]


def _auras(context: RollContext, _inputs: RecoveryInputs) -> list[Line]:
    """A Healing-aligned Magic aura's help, and an Infernal aura's harm,
    where they live."""
    saga, character = context.saga, context.roller
    lines: list[Line] = []
    if saga is not None:
        aura, realm = realms.home_aura(saga, character)
        healing = aura_kinds.healing_line(
            realms.home_aura_kind(saga, character), realm, aura
        )
        if healing is not None:
            lines.append(healing)
    infernal = _infernal_aura(saga, character)
    if infernal:
        lines.append(Line("Infernal aura", amount=-infernal, source=INFERNAL_SOURCE))
    return lines


def _sickness(context: RollContext, inputs: RecoveryInputs) -> list[Line]:
    """Art & Academe's medicine: a disease's penalty slows a wound's
    healing, and the patient's surroundings are Recovery Modifiers (pp.
    46, 54)."""
    saga, character = context.saga, context.roller
    lines: list[Line] = []
    if sick := derived.disease_penalty(character.wounds):
        lines.append(Line("Disease Penalty", amount=sick, source=disease.SOURCE))
    medicine = medic_ability(inputs.state.source) == "Medicine"
    return lines + [
        line
        for line in disease.condition_lines(saga, character)
        if medicine or line.label != disease.CONDITIONS[disease.NO_HERBS][0]
    ]


#: Recovery Total = Stamina + the medic's Ability + magical aid, with what
#: the books add to it (DE pp. 405-406).
RECOVERY = roll_engine.RollKind[RecoveryInputs](
    "Recovery",
    sources=(_stamina, _medic, _stable, _aid, _home, _held, _auras, _sickness),
)


def total(
    saga: Saga | None,
    character: Character,
    state: WoundState,
    *,
    days: float | None = None,
) -> Breakdown:
    """The Recovery Total for one wound, before the stress die, for a roll
    whose interval ends `days` from its start (its own interval for
    None), which says which spells' magical aid lasts it out."""
    interval = interval_days(state.severity) if days is None else days
    return roll_engine.run(
        RECOVERY,
        RollContext(roller=character, saga=saga),
        RecoveryInputs(state, interval),
    )


# -- rolls --


@dataclass
class Roll:
    """One Recovery roll: the wound before and after, the total, and what
    happened in words."""

    before: WoundSeverity
    after: WoundSeverity | Literal["healed", "dead"]
    total: int
    text: str


def _worse(severity: WoundSeverity) -> WoundSeverity:
    index = SEVERITIES.index(severity)
    return SEVERITIES[min(index + 1, len(SEVERITIES) - 1)]


def roll_wound(
    saga: Saga | None,
    character: Character,
    state: WoundState,
    rng: random.Random,
    *,
    can_improve: bool = True,
    days: float | None = None,
) -> Roll:
    """One Recovery roll for a Light, Medium or Heavy wound, applied to
    `state` (its severity and bonus; a Light wound that heals is left as it
    was, its Roll HEALED, for the caller to take off). `can_improve` False
    is the roll for doing more than the wounds allow: it can only stay or
    worsen. `days` as for `total`."""
    base = int(total(saga, character, state, days=days).total)
    die = dice.stress_die(rng, disease.botch_dice(character), saga=saga)
    value = 0 if die.botched else die.value
    result = base + value
    _, stable, improve = TABLE[state.severity]
    before = state.severity
    stalled = state.source != INJURY and _infernal_aura(saga, character) > 0
    if result >= improve and can_improve and not stalled:
        state.bonus = 0
        if before == "light":
            line = f"{before.title()} wound heals ({result})"
            return Roll(before, HEALED, result, line)
        state.severity = SEVERITIES[SEVERITIES.index(before) - 1]
        text = "improves"
    elif result >= stable:
        if can_improve:
            state.bonus += STABLE_BONUS
        text = "holds (+3 to its next rolls)" if can_improve else "holds"
    else:
        state.bonus = 0
        state.severity = _worse(before)
        text = "worsens"
    return Roll(
        before, state.severity, result, f"{before.title()} wound {text} ({result})"
    )


def roll_incapacitated(
    saga: Saga | None,
    character: Character,
    state: WoundState,
    rng: random.Random,
    *,
    days: float | None = None,
) -> Roll:
    """One of the twice-daily rolls for an Incapacitating wound, with the
    cumulative -1 kept on the character's wounds; `days` as for `total`."""
    base = int(total(saga, character, state, days=days).total) - character.wounds.crisis
    die = dice.stress_die(rng, disease.botch_dice(character), saga=saga)
    result = base + (0 if die.botched else die.value)
    if result <= INCAPACITATED_DIES:
        character.wounds.dead = True
        return Roll("incapacitating", "dead", result, f"Dies ({result})")
    if result >= INCAPACITATED_RECOVERS:
        state.severity = "heavy"
        state.bonus = 0
        character.wounds.crisis = 0
        return Roll("incapacitating", "heavy", result, f"Improves to Heavy ({result})")
    character.wounds.crisis += 1
    return Roll("incapacitating", "incapacitating", result, f"Worse ({result})")


@dataclass
class Season:
    """A season of recovery: the rolls made, in words, and how it ended."""

    rolls: list[str] = field(default_factory=list)
    died: bool = False


def season_text(character: Character, played: Season) -> str:
    """A season's recovery for the Diary."""
    if played.died:
        return f"{character.name} died of their wounds.\n" + "\n".join(played.rolls)
    return "\n".join(played.rolls)


def season(saga: Saga | None, character: Character, rng: random.Random) -> Season:
    """Play out a season's Recovery rolls for every wound (DE p. 405), and
    rest away the Fatigue. A spell's magical aid counts on each roll whose
    interval, from the season's start, its Duration lasts through."""
    fatigue.set_fatigue(character, "fresh")
    wounds = character.wounds
    found = states(wounds)
    played = Season()
    if wounds.dead or not found:
        return played
    for state in found:
        if state.severity != "incapacitating":
            continue
        for index in range(2 * DAYS):
            rolled = roll_incapacitated(
                saga, character, state, rng, days=(index + 1) * HALF_DAY
            )
            if rolled.after != "incapacitating":
                played.rolls.append(f"Incapacitated: {rolled.text}")
                break
        else:
            played.rolls.append("Still Incapacitated at the season's end")
        if wounds.dead:
            played.died = True
            set_states(wounds, [s for s in found if s.severity != "incapacitating"])
            return played
    for week in range(1, WEEKS + 1):
        for state in found:
            due = (
                state.severity == "light"
                or (state.severity == "medium" and week in MONTH_WEEKS)
                or (state.severity == "heavy" and week == WEEKS)
            )
            if due:
                rolled = roll_wound(
                    saga, character, state, rng, days=week * disease.DAYS_A_WEEK
                )
                played.rolls.append(f"Week {week}: {rolled.text}")
                if rolled.after == HEALED:
                    found = [s for s in found if s is not state]
    set_states(wounds, found)
    return played


def roll_now(
    saga: Saga | None,
    character: Character,
    rng: random.Random,
    *,
    worst_only: bool = False,
    surgeon: chirurgy.Surgeon | None = None,
) -> list[str]:
    """One Recovery roll for each wound now (a story's moment), or, with
    `worst_only`, for the most serious one only: the roll for doing more
    than the wounds allow, which can't improve it (DE p. 405). A `surgeon`
    tries a surgical intervention on each roll that fails (Art & Academe
    p. 62), keeping its consequences."""
    wounds = character.wounds
    found = states(wounds)
    chosen = found[-1:] if worst_only else list(found)
    lines: list[str] = []
    healed: list[WoundState] = []
    for state in chosen:
        bonus, crisis = state.bonus, wounds.crisis
        dice.rolling(
            rng, f"{character.name}'s Recovery roll, {state.severity.title()} wound"
        )
        if state.severity == "incapacitating":
            rolled = roll_incapacitated(saga, character, state, rng)
        else:
            rolled = roll_wound(saga, character, state, rng, can_improve=not worst_only)
        lines.append(rolled.text)
        if surgeon is not None and _failed(rolled):
            lines.append(
                _intervene(
                    saga,
                    character,
                    surgeon,
                    state,
                    rolled,
                    bonus,
                    crisis,
                    rng,
                    can_improve=not worst_only,
                )
            )
        if rolled.after == HEALED:
            healed.append(state)
    kept = [s for s in found if not any(s is h for h in healed)]
    if wounds.dead:
        kept = [s for s in kept if s.severity != "incapacitating"]
    set_states(wounds, kept)
    return lines


def _failed(rolled: Roll) -> bool:
    """Whether a Recovery roll failed: the wound worsened, or an
    Incapacitated character grew worse or died."""
    if rolled.before == "incapacitating":
        return rolled.after != "heavy"
    return rolled.after != "healed" and (
        rolled.after not in SEVERITIES
        or SEVERITIES.index(rolled.after) > SEVERITIES.index(rolled.before)
    )


def _intervene(
    saga: Saga | None,
    character: Character,
    surgeon: chirurgy.Surgeon,
    state: WoundState,
    rolled: Roll,
    bonus: int,
    crisis: int,
    rng: random.Random,
    *,
    can_improve: bool,
) -> str:
    """A surgical intervention on a failed roll, applied to the wound: a
    success holds it as a stable result, a botch worsens it two steps from
    where it was (Art & Academe p. 62)."""
    outcome, text = chirurgy.intervene(saga, character, surgeon, rolled.before, rng)
    wounds = character.wounds
    if outcome == "success":
        state.severity = rolled.before
        if rolled.before == "incapacitating":
            wounds.dead, wounds.crisis = False, crisis
        else:
            state.bonus = bonus + (STABLE_BONUS if can_improve else 0)
    elif outcome == "botch":
        index = SEVERITIES.index(rolled.before) + 2
        if index >= len(SEVERITIES):
            state.severity = "incapacitating"
            wounds.dead = True
        else:
            state.severity = SEVERITIES[index]
            state.bonus = 0
    return text
