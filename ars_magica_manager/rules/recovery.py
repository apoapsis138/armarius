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
- **Elapsed time** steps through half-days, with the shortest intervals
  first. A new interval starts after each roll.
- **Fatigue** is rested away within hours (short-term) or a night a level
  (long-term), subject to deprivation and disease.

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
from ..models import Character, Disease, Saga, WoundState
from ..models.character import WOUND_SEVERITIES, WoundSeverity
from . import (
    bjornaer,
    body,
    chirurgy,
    conditions,
    derived,
    dice,
    disease,
    effects,
    fatigue,
    lab_stats,
    living,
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
STABLE_BONUS = body.STABLE_BONUS
INCAPACITATED_DIES = 0  # a roll of this or less
INCAPACITATED_RECOVERS = 9
DAYS = disease.DAYS
HALF_DAY = disease.HALF_DAY  # between an Incapacitating wound's rolls


def medic_ability(source: str) -> str:
    """The Ability that tends a wound: Chirurgy for an injury, Medicine for
    the rest (DE p. 405)."""
    return "Chirurgy" if source == body.INJURY else "Medicine"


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
    elapsed: bool = False


def _stamina(context: RollContext, _inputs: RecoveryInputs) -> list[Line]:
    stamina = bjornaer.human_characteristics(context.roller).stamina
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
    return conditions.aid_lines(context.roller, inputs.interval, elapsed=inputs.elapsed)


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
    held = sources(
        character,
        conditions.holding(character, inputs.interval, elapsed=inputs.elapsed),
    )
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
    return realms.recovery_aura(context.saga, context.roller)


def _sickness(context: RollContext, inputs: RecoveryInputs) -> list[Line]:
    """Art & Academe's medicine: a disease's penalty slows a wound's
    healing, and the patient's surroundings are Recovery Modifiers (pp.
    46, 54)."""
    saga, character = context.saga, context.roller
    if not chirurgy.on(saga):
        return []
    lines: list[Line] = []
    if sick := derived.disease_penalty(character.wounds):
        lines.append(Line("Disease Penalty", amount=sick, source=disease.SOURCE))
    medicine = medic_ability(inputs.state.source) == "Medicine"
    return lines + disease.condition_lines(saga, character, medicine=medicine)


def _kind_botch_dice(context: RollContext, inputs: RecoveryInputs) -> int:
    return _botch_dice(context.saga, context.roller, inputs.state)


#: Recovery Total = Stamina + the medic's Ability + magical aid, with what
#: the books add to it (DE pp. 405-406).
RECOVERY = roll_engine.RollKind[RecoveryInputs](
    "Recovery",
    sources=(_stamina, _medic, _stable, _aid, _home, _held, _auras, _sickness),
    botch_dice=_kind_botch_dice,
)


def _crisis(context: RollContext, _inputs: RecoveryInputs) -> list[Line]:
    """An Incapacitating wound's cumulative -1 for each roll that neither
    killed nor improved it (DE p. 405)."""
    crisis = context.roller.wounds.crisis
    return [Line("Crisis", amount=-crisis, source=SOURCE)] if crisis else []


#: An Incapacitating wound's twice-daily roll: the Recovery Total, less its
#: crisis so far (DE p. 405).
INCAPACITATED = roll_engine.RollKind[RecoveryInputs](
    "Recovery while Incapacitated",
    sources=(*RECOVERY.sources, _crisis),
    botch_dice=_kind_botch_dice,
)


def _inputs(
    state: WoundState, days: float | None, elapsed: bool = False
) -> RecoveryInputs:
    return RecoveryInputs(
        state, interval_days(state.severity) if days is None else days, elapsed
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
    return roll_engine.run(
        RECOVERY, RollContext(roller=character, saga=saga), _inputs(state, days)
    )


# -- rolls --


def _botch_dice(saga: Saga | None, character: Character, state: WoundState) -> int:
    """No medicinal herbs is an extra botch die only where Medicine tends
    the wound (Art & Academe p. 54)."""
    if not chirurgy.on(saga):
        return 1
    medicine = medic_ability(state.source) == "Medicine"
    return disease.botch_dice(character, medicine=medicine)


@dataclass
class Roll:
    """One Recovery roll: the wound before and after, the total, what
    happened in words (`head`, with `note` beside it), and the die and the
    terms that made the total."""

    before: WoundSeverity
    after: WoundSeverity | Literal["healed", "dead"]
    total: int
    head: str
    die: dice.DieResult
    lines: tuple[Line, ...]
    note: str = ""

    @property
    def text(self) -> str:
        """The roll in a line, as the Diary keeps it: "Light wound holds (+3
        to its next rolls) (8)"."""
        note = f" ({self.note})" if self.note else ""
        return f"{self.head}{note} ({self.total})"


def roll_wound(
    saga: Saga | None,
    character: Character,
    state: WoundState,
    rng: random.Random,
    *,
    can_improve: bool = True,
    days: float | None = None,
    elapsed: bool = False,
) -> Roll:
    """One Recovery roll for a Light, Medium or Heavy wound, applied to
    `state` (its severity and bonus; a Light wound that heals is left as it
    was, its Roll HEALED, for the caller to take off). `can_improve` False
    is the roll for doing more than the wounds allow: it can only stay or
    worsen. `days` as for `total`; `elapsed` for a roll at the end of an
    interval played on the recovery clock."""
    rolled = roll_engine.roll(
        RECOVERY,
        RollContext(roller=character, saga=saga),
        _inputs(state, days, elapsed),
        rng,
        saga,
    )
    result, die, terms = rolled.total, rolled.die, rolled.lines
    _, stable, improve = TABLE[state.severity]
    before = state.severity
    wound = f"{before.title()} wound"
    body.reset_recovery_time(state)
    if chirurgy.on(saga) and state.source == body.INJURY:
        body.spend_first_aid(state)
    stalled = (
        state.source == "disease" and realms.infernal_home_aura(saga, character) > 0
    )
    if result >= improve and can_improve and not stalled:
        body.improve_wound(state)
        if before == "light":
            return Roll(before, HEALED, result, f"{wound} heals", die, terms)
        return Roll(before, state.severity, result, f"{wound} improves", die, terms)
    if result >= stable:
        if not can_improve:
            return Roll(before, before, result, f"{wound} holds", die, terms)
        body.hold_wound(state)
        note = f"+{STABLE_BONUS} to its next rolls"
        return Roll(before, before, result, f"{wound} holds", die, terms, note)
    body.worsen_wound(state)
    return Roll(before, state.severity, result, f"{wound} worsens", die, terms)


def _roll_incapacitated(
    saga: Saga | None,
    character: Character,
    found: Sequence[WoundState],
    rng: random.Random,
    *,
    days: float | None = None,
    elapsed: bool = False,
) -> Roll:
    """Roll once for the character (DE p. 405), using the highest total."""
    group = [wound for wound in found if wound.severity == "incapacitating"]
    context = RollContext(roller=character, saga=saga)
    best = max(
        group,
        key=lambda wound: (
            roll_engine.run(
                INCAPACITATED, context, _inputs(wound, days, elapsed)
            ).total,
            _botch_dice(saga, character, wound),
        ),
    )
    rolled = roll_engine.roll(
        INCAPACITATED, context, _inputs(best, days, elapsed), rng, saga
    )
    result, die, terms = rolled.total, rolled.die, rolled.lines
    first_aid_applies = chirurgy.on(saga)
    for wound in group:
        body.reset_recovery_time(wound)
        if first_aid_applies and wound.source == body.INJURY:
            body.spend_first_aid(wound)
    if result <= INCAPACITATED_DIES:
        body.dies(character, "An Incapacitating wound", body.today(saga))
        return Roll("incapacitating", "dead", result, "Dies", die, terms)
    if result >= INCAPACITATED_RECOVERS:
        infernal = realms.infernal_home_aura(saga, character) > 0
        improving = [w for w in group if not (infernal and w.source == "disease")]
        for wound in improving:
            body.improve_wound(wound)
        if improving:
            note = ""
            if len(improving) == len(group):
                body.end_crisis(character.wounds)
            else:
                note = "Disease wounds remain Incapacitating"
            return Roll(
                "incapacitating", "heavy", result, "Improves to Heavy", die, terms, note
            )
    body.worsen_crisis(character.wounds)
    return Roll("incapacitating", "incapacitating", result, "Worse", die, terms)


def _wound_roll_targets(found: Sequence[WoundState]) -> list[WoundState]:
    """Each regular wound is rolled on its own, then the shared crisis."""
    normal = [state for state in found if state.severity != "incapacitating"]
    crisis = next(
        (state for state in found if state.severity == "incapacitating"), None
    )
    return normal if crisis is None else [*normal, crisis]


@dataclass
class Season:
    """A season of recovery: the rolls made, in words, and how it ended."""

    rolls: list[str] = field(default_factory=list)
    died: bool = False
    died_of_disease: bool = False
    dice_marks: dict[int, tuple[bool, bool]] = field(default_factory=dict)


def advance_recovery(
    saga: Saga | None, character: Character, days: int, rng: random.Random
) -> Season:
    """Play the character's recovery over the given days (DE p. 405)."""
    return advance_recoveries(saga, [character], days, rng)[character.id]


def advance_recoveries(
    saga: Saga | None, characters: Sequence[Character], days: int, rng: random.Random
) -> dict[str, Season]:
    """Step living characters together, half a day at a time."""
    start = saga.season_day if saga is not None else 0
    played = {character.id: Season() for character in characters}
    for half in range(1, 2 * days + 1):
        day = start + half * HALF_DAY
        alive = [character for character in characters if not character.wounds.dead]
        for character in alive:
            conditions.age(character, HALF_DAY)
        due = [
            (interval, character, state)
            for character in alive
            for interval, state in _accrue_recovery(character)
        ]
        for _, character, state in sorted(due, key=lambda item: item[0]):
            if not character.wounds.dead:
                _roll_due(saga, character, state, rng, day, played[character.id])
        for character in alive:
            if not character.wounds.dead:
                _rest_tick(character, day, played[character.id])
    return played


def _accrue_recovery(character: Character) -> list[tuple[float, WoundState | Disease]]:
    wounds = character.wounds
    found = body.states(wounds)
    if found:
        body.set_states(wounds, found)
    due: list[tuple[float, WoundState | Disease]] = []
    for state in _wound_roll_targets(found):
        interval = interval_days(state.severity)
        if body.pass_recovery_time(state, HALF_DAY) >= interval:
            due.append((interval, state))
    for ailment in wounds.diseases:
        if ailment.level and ailment.interval != disease.LIFELONG:
            interval = disease.interval_days(ailment)
            if body.pass_recovery_time(ailment, HALF_DAY) >= interval:
                due.append((interval, ailment))
    return due


def _roll_due(
    saga: Saga | None,
    character: Character,
    state: WoundState | Disease,
    rng: random.Random,
    day: float,
    played: Season,
) -> None:
    wounds = character.wounds
    entered_before, app_before = dice.counted(rng)
    if isinstance(state, Disease):
        dice.rolling(rng, f"{character.name}'s disease: {state.name}")
        modifier = living.living_conditions(saga, character) if saga else 0
        line = disease.roll(saga, character, state, modifier, rng, elapsed=True)
        played.died_of_disease = wounds.dead
        if not state.level:
            body.drop_cured(wounds)
    else:
        found = list(wounds.states)
        dice.rolling(rng, f"{character.name}'s recovery: {state.severity}")
        rolled = (
            _roll_incapacitated(saga, character, found, rng, elapsed=True)
            if state.severity == "incapacitating"
            else roll_wound(saga, character, state, rng, elapsed=True)
        )
        line = rolled.text
        if wounds.dead:
            found = [other for other in found if other.severity != "incapacitating"]
        elif rolled.after == HEALED:
            found = [other for other in found if other is not state]
        body.set_states(wounds, found)
    played.died = wounds.dead
    entered, app = dice.counted(rng)
    if (entered, app) != (entered_before, app_before):
        played.dice_marks[len(played.rolls)] = (
            entered > entered_before,
            app > app_before,
        )
    played.rolls.append(f"Day {day:g}: {line}")


def _rest_tick(character: Character, day: float, played: Season) -> None:
    wounds = character.wounds
    held = wounds.deprived_fatigue + sum(
        disease.SAP_THE_LIFE.fatigue
        for ailment in wounds.diseases
        if ailment.name == disease.SAP_THE_LIFE.name
    )
    night = day % 1 == 0
    rested = fatigue.rest(character, night=night, unregainable=held)
    if rested:
        played.rolls.append(
            f"Day {day:g}: Fatigue rests to {character.fatigue_level.title()}."
        )
    played.rolls.extend(f"Day {day:g}: {line}" for line in conditions.expire(character))
    if night and wounds.bruises:
        played.rolls.extend(
            f"Day {day:g}: {line}" for line in body.heal_bruises(wounds)
        )


def season(saga: Saga | None, character: Character, rng: random.Random) -> Season:
    """Play the remaining Recovery time for one character (DE p. 405)."""
    passed = saga.season_day if saga is not None else 0
    return advance_recovery(saga, character, max(0, DAYS - passed), rng)


def roll_now(
    saga: Saga | None,
    character: Character,
    rng: random.Random,
    *,
    worst_only: bool = False,
    surgeon: chirurgy.Surgeon | None = None,
) -> list[Roll | str]:
    """One Recovery roll for each wound now, with one shared by the
    Incapacitating wounds. Use `worst_only` for the roll for doing more
    than the wounds allow, which can't improve it (DE p. 405). A `surgeon`
    tries a surgical intervention on each roll that fails (Art & Academe
    p. 62), keeping its consequences, its words after the roll's."""
    wounds = character.wounds
    found = body.states(wounds)
    chosen = _wound_roll_targets(found)
    if worst_only:
        chosen = chosen[-1:]
    lines: list[Roll | str] = []
    healed: list[WoundState] = []
    for state in chosen:
        bonus, crisis = state.bonus, wounds.crisis
        dice.rolling(
            rng, f"{character.name}'s Recovery roll, {state.severity.title()} wound"
        )
        if state.severity == "incapacitating":
            rolled = _roll_incapacitated(saga, character, found, rng)
        else:
            rolled = roll_wound(saga, character, state, rng, can_improve=not worst_only)
        lines.append(rolled)
        if surgeon is not None and chirurgy.on(saga) and _failed(rolled):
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
        if wounds.dead:
            break
    kept = [s for s in found if not any(s is h for h in healed)]
    if wounds.dead:
        kept = [s for s in kept if s.severity != "incapacitating"]
    body.set_states(wounds, kept)
    return lines


def texts(said: list[Roll | str]) -> list[str]:
    """`roll_now`'s rolls and words as the Diary's lines."""
    return [line if isinstance(line, str) else line.text for line in said]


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
    if outcome == "success":
        if rolled.before == "incapacitating":
            body.set_wound(state, rolled.before, state.bonus)
            body.revive(character, crisis=crisis)
        else:
            held = bonus + (STABLE_BONUS if can_improve else 0)
            body.set_wound(state, rolled.before, held)
    elif outcome == "botch":
        index = SEVERITIES.index(rolled.before) + 2
        if index >= len(SEVERITIES):
            body.set_wound(state, "incapacitating", state.bonus)
            body.dies(character, "A botched surgical intervention", body.today(saga))
        else:
            body.set_wound(state, SEVERITIES[index], 0)
    return text
