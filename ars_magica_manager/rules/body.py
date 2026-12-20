"""The body's named changes: the only code that changes a character's
wounds, the diseases among them, their bruises and the crisis of an
Incapacitating wound (DE pp. 404-407). Rolls and seasons decide what
happens; these functions record it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Final, Literal, NamedTuple, Protocol, get_args

from ..markup import a_or_an, escape, problem, todo
from ..models import (
    Character,
    DiaryEntry,
    Disease,
    Saga,
    Season,
    Wounds,
    WoundState,
    without_one,
)
from ..models.character import (
    DISEASE_STAGES,
    WOUND_SEVERITIES,
    BruiseSeverity,
    WoundSeverity,
)
from ..models.common import WOUND_SOURCES, WoundSource, is_one_of
from . import aging

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, Wounds and "
    "Recovering From Wounds, pp. 404-407; Art & Academe, Disease, pp. 46-47, "
    "surgery and first aid, p. 61, surgical intervention, p. 62; Lords of Men, "
    "Bruises, pp. 131-132"
)

INJURY: Final = "injury"
RECOVERY: Final = "recovery"
#: What deals or worsens a wound: a wound's own source, or a Recovery roll.
type DealtBy = WoundSource | Literal["recovery"]
#: What a Recovery roll that reaches the Stable Ease Factor adds to the
#: wound's next rolls (DE p. 405).
STABLE_BONUS: Final = 3
#: What a successful surgery adds to a disease's next Recovery roll (Art &
#: Academe p. 61).
SURGERY_BONUS: Final = 3
#: A bruise's residual wound (Lords of Men p. 132).
BRUISE_RESIDUAL: dict[BruiseSeverity, WoundSeverity] = {
    "heavy": "light",
    "incapacitating": "medium",
    "fatal": "incapacitating",
}


def incapacitating_count(wounds: Wounds) -> int:
    return wounds.incapacitating or int(wounds.incapacitated)


def states(wounds: Wounds) -> list[WoundState]:
    """Each wound's state, lined up with the counts: the kept states of
    each severity first, then plain injuries for the rest."""
    counts = {
        "light": wounds.light,
        "medium": wounds.medium,
        "heavy": wounds.heavy,
        "incapacitating": incapacitating_count(wounds),
    }
    found: list[WoundState] = []
    for severity in WOUND_SEVERITIES:
        kept = [s for s in wounds.states if s.severity == severity]
        for index in range(counts[severity]):
            found.append(kept[index] if index < len(kept) else WoundState(severity))
    return found


def set_states(wounds: Wounds, found: Sequence[WoundState]) -> None:
    """Make the counts what `found` says, and keep it as the states."""
    wounds.light = sum(s.severity == "light" for s in found)
    wounds.medium = sum(s.severity == "medium" for s in found)
    wounds.heavy = sum(s.severity == "heavy" for s in found)
    wounds.states = list(found)
    _set_incapacitating(wounds, sum(s.severity == "incapacitating" for s in found))


def _set_incapacitating(wounds: Wounds, count: int) -> None:
    wounds.incapacitating = count
    wounds.incapacitated = count > 0
    if not count:
        wounds.crisis = 0


def with_counts(
    wounds: Wounds,
    *,
    light: int,
    medium: int,
    heavy: int,
    incapacitating: int,
    dead: bool = False,
    soak: int | None = None,
) -> Wounds:
    """Keep the states of the remaining wounds, dropping plain ones first."""
    light, medium, heavy, incapacitating = (
        max(0, count) for count in (light, medium, heavy, incapacitating)
    )
    kept: list[WoundState] = []
    for severity, before, after in (
        ("light", wounds.light, light),
        ("medium", wounds.medium, medium),
        ("heavy", wounds.heavy, heavy),
        ("incapacitating", incapacitating_count(wounds), incapacitating),
    ):
        shown = [state for state in wounds.states if state.severity == severity]
        shown = shown[: max(0, before)]
        while len(shown) > after:
            shown = without_one(shown, severity)
        kept.extend(shown)
    updated = replace(
        wounds,
        light=light,
        medium=medium,
        heavy=heavy,
        dead=dead,
        soak=wounds.soak if soak is None else soak,
        states=kept,
        bruises=dict(wounds.bruises),
        spent_bruises=dict(wounds.spent_bruises),
        diseases=list(wounds.diseases),
        conditions=list(wounds.conditions),
    )
    _set_incapacitating(updated, incapacitating)
    return updated


class Dealt(NamedTuple):
    """The handover: a wound as the path dealing it knows it. `crushing`
    is True for a blow, fall or weight, False where it surely isn't, and
    None where the path can't tell (a fight's blow, a spell); Art &
    Academe's lasting damage asks only after a crushing one (p. 43)."""

    size: WoundSeverity
    source: DealtBy
    crushing: bool | None


def add_wound(wounds: Wounds, dealt: Dealt) -> WoundState:
    severity, source = dealt.size, dealt.source
    if not is_one_of(severity, WOUND_SEVERITIES) or not is_one_of(
        source, WOUND_SOURCES
    ):
        raise ValueError(f"There is no {severity!r} wound from {source!r}.")
    found = states(wounds)
    added = WoundState(severity, source)
    set_states(wounds, [*found, added])
    return added


def worsen_kept(wounds: Wounds, state: WoundState) -> Dealt:
    """`state`, one of `wounds`' own, a level worse by its own cause, the
    counts with it (deprivation's one wound, DE p. 407)."""
    found = states(wounds)
    dealt = worsen_wound(state, state.source)
    set_states(wounds, found)
    return dealt


def add_wounds(wounds: Wounds, *, heavy: int, incapacitating: int) -> None:
    for _ in range(heavy):
        add_wound(wounds, Dealt("heavy", INJURY, crushing=False))
    for _ in range(incapacitating):
        add_wound(wounds, Dealt("incapacitating", INJURY, crushing=False))


def heal_wound(wounds: Wounds, severity: WoundSeverity) -> None:
    """One fewer wound of `severity`, its state gone with it: a plain wound
    first, so those that matter for Recovery stay, else the most recent."""
    if not is_one_of(severity, WOUND_SEVERITIES):
        raise ValueError(f"There is no {severity!r} wound to heal.")
    set_states(wounds, without_one(states(wounds), severity))


def die(wounds: Wounds, cause: str = "") -> None:
    wounds.dead, wounds.death_cause = True, cause.strip()


def revive(character: Character, *, crisis: int) -> None:
    """Back from death to an Incapacitating wound at its crisis so far (a
    successful surgical intervention, Art & Academe p. 62): the Diary
    entry saying how they died goes."""
    unmark_dead(character)
    character.wounds.crisis = crisis


def clear_death(wounds: Wounds) -> None:
    """The storyguide takes back a Dead mark: the wounds stay as they
    were, the cause goes."""
    wounds.dead, wounds.death_cause = False, ""


#: The name of the Diary entry every death of a character writes.
DIED: Final = "Died"

#: A saga date, (year, season).
type SagaDate = tuple[int, Season]


def today(saga: Saga | None) -> SagaDate | None:
    """The saga's current season, the date a death is written under."""
    return None if saga is None else (saga.current_year, saga.current_season)


class HasWounds(Protocol):
    """A record with Wounds: a character, a familiar, a creature or a
    fight's combatant."""

    wounds: Wounds


def dies(holder: HasWounds, cause: str, when: SagaDate | None) -> None:
    """`holder` dies of `cause`: a character's Diary entry dated `when`
    says how. With no date (no saga to read it from) only the cause is
    kept. A holder already dead keeps the first death's cause: only the
    storyguide's `mark_dead` rewrites it."""
    if holder.wounds.dead:
        return
    if isinstance(holder, Character) and when is not None:
        mark_dead(holder, cause, *when)
    else:
        die(holder.wounds, cause)


def undies(holder: HasWounds) -> None:
    """Take back `holder`'s death, a character's Diary entry with it."""
    if isinstance(holder, Character):
        unmark_dead(holder)
    else:
        clear_death(holder.wounds)


def _death_entry(character: Character) -> DiaryEntry | None:
    """The Diary entry saying how a dead `character` died: named "Died"
    and holding the cause, the last such written, so an older entry
    written by hand under that name stays."""
    if not character.wounds.dead:
        return None
    cause = character.wounds.death_cause
    found = (e for e in reversed(character.diary) if e.name == DIED)
    return next((e for e in found if e.details == cause), None)


def mark_dead(character: Character, cause: str, year: int, season: Season) -> None:
    """The storyguide marks `character` dead of `cause` (blank allowed):
    one Diary entry dated `year` and `season` says how. Marking again
    rewrites the cause and keeps the date of the death."""
    entry = _death_entry(character)
    die(character.wounds, cause)
    if entry is None:
        entry = DiaryEntry(year, season, DIED, activity="")
        character.diary.append(entry)
    entry.details = character.wounds.death_cause


def unmark_dead(character: Character) -> None:
    """The storyguide takes back `character`'s death: the Diary entry
    saying how goes with it."""
    entry = _death_entry(character)
    clear_death(character.wounds)
    character.diary = [e for e in character.diary if e is not entry]


def hold_wound(state: WoundState) -> None:
    """A Recovery roll that reaches the Stable Ease Factor: +3 to the
    wound's next rolls (DE p. 405)."""
    state.bonus += STABLE_BONUS
    state.days = 0


def improve_wound(state: WoundState) -> None:
    """A Recovery roll that reaches the Improvement Ease Factor: a level
    better, the +3s lost (DE p. 405). A Light wound that improves heals,
    which its caller records by leaving it out."""
    index = WOUND_SEVERITIES.index(state.severity)
    set_wound(state, WOUND_SEVERITIES[max(index - 1, 0)], 0)


def worsen_wound(state: WoundState, by: DealtBy = RECOVERY) -> Dealt:
    """A Recovery roll short of the Stable Ease Factor: a level worse, the
    +3s lost (DE p. 405). Handed over as `by`'s, never crushing."""
    index = WOUND_SEVERITIES.index(state.severity)
    last = len(WOUND_SEVERITIES) - 1
    set_wound(state, WOUND_SEVERITIES[min(index + 1, last)], 0)
    return Dealt(state.severity, by, crushing=False)


def set_wound(state: WoundState, severity: WoundSeverity, bonus: int) -> None:
    """A wound put back as it was before a roll (a surgical intervention,
    Art & Academe p. 62)."""
    state.severity, state.bonus = severity, bonus
    state.days = 0


def pass_recovery_time(state: WoundState | Disease, days: float) -> float:
    state.days += days
    return state.days


def reset_recovery_time(state: WoundState | Disease) -> None:
    state.days = 0


def worsen_crisis(wounds: Wounds) -> None:
    """An Incapacitating wound's roll neither kills nor improves: a
    cumulative -1 to its later rolls (DE p. 405)."""
    wounds.crisis += 1


def end_crisis(wounds: Wounds) -> None:
    wounds.crisis = 0


def set_crisis(wounds: Wounds, crisis: int) -> None:
    wounds.crisis = crisis


def set_aid(wounds: Wounds, aid: int) -> None:
    """Magical aid to every Recovery roll (DE p. 405)."""
    wounds.aid = aid


def add_disease(wounds: Wounds, disease: Disease) -> None:
    wounds.diseases.append(disease)


def drop_cured(wounds: Wounds) -> None:
    wounds.diseases = [d for d in wounds.diseases if d.level]


def hold_disease(disease: Disease) -> None:
    """A Disease Recovery roll at or over the Stable Ease Factor: +3 to its
    next rolls, cumulative (Art & Academe p. 46)."""
    disease.bonus += STABLE_BONUS


def improve_disease(disease: Disease) -> None:
    """A roll at or over the Improvement Ease Factor: a stage better, the
    +3s lost; a Minor disease is cured, its stage "" for drop_cured (Art &
    Academe p. 46)."""
    index = DISEASE_STAGES.index(disease.level)
    disease.level = DISEASE_STAGES[index - 1] if index else ""
    disease.bonus = 0


def worsen_disease(disease: Disease) -> None:
    """A roll short of the Stable Ease Factor: a stage worse, the +3s lost
    (Art & Academe p. 46)."""
    index = DISEASE_STAGES.index(disease.level)
    disease.level = DISEASE_STAGES[min(index + 1, len(DISEASE_STAGES) - 1)]
    disease.bonus = 0


def worsen_disease_crisis(disease: Disease) -> None:
    """A Crisis roll that neither kills nor passes it: a cumulative -1 to
    the later rolls (Art & Academe p. 47)."""
    disease.crisis += 1


def pass_disease_crisis(disease: Disease) -> None:
    """A Crisis roll at or over the Stable Ease Factor: it becomes Major
    (Art & Academe p. 47)."""
    disease.level, disease.crisis = "Major", 0


def operate(disease: Disease) -> bool:
    """A successful surgery: the disease returns to its starting Severity
    if it had worsened (clearing stale bonus, crisis and recovery time),
    and +3 to its next Recovery roll (Art & Academe p. 61). Returns
    whether the stage moved back."""
    stage = DISEASE_STAGES.index
    back = stage(disease.level) > stage(disease.first_level)
    if back:
        disease.level = disease.first_level
        disease.bonus = 0
        disease.crisis = 0
        disease.days = 0
    disease.surgery = SURGERY_BONUS
    return back


def spend_surgery(disease: Disease) -> None:
    """A surgery's +3 helps the next Recovery roll only."""
    disease.surgery = 0


def give_first_aid(state: WoundState, chirurgy: int) -> None:
    """First aid by a chirurgeon of `chirurgy`: half of it to the wound's
    next Wound Recovery roll (Art & Academe p. 61)."""
    state.first_aid = chirurgy


def spend_first_aid(state: WoundState) -> None:
    """The Wound Recovery roll first aid helped is made: its bonus is gone
    (Art & Academe p. 61)."""
    state.first_aid = 0


def mark_deprived_fatigue(wounds: Wounds) -> None:
    wounds.deprived_fatigue += 1


def clamp_deprived_fatigue(wounds: Wounds, long_term: int) -> None:
    wounds.deprived_fatigue = max(0, min(wounds.deprived_fatigue, long_term))


def add_bruise(wounds: Wounds, bruise: BruiseSeverity, *, spent: bool = False) -> None:
    """One more bruise of `bruise`; `spent` when its residual wound is
    already left (Lords of Men pp. 131-132)."""
    _count_on(wounds.bruises, bruise)
    if spent:
        _count_on(wounds.spent_bruises, bruise)


def take_bruise(wounds: Wounds, bruise: BruiseSeverity, *, spent: bool = False) -> None:
    _count_off(wounds.bruises, bruise)
    if spent:
        _count_off(wounds.spent_bruises, bruise)


def _count_on(counts: dict[BruiseSeverity, int], key: BruiseSeverity) -> None:
    counts[key] = counts.get(key, 0) + 1


def _count_off(counts: dict[BruiseSeverity, int], key: BruiseSeverity) -> None:
    counts[key] -= 1
    if not counts[key]:
        del counts[key]


def clear_bruises(wounds: Wounds) -> None:
    """Bruises heal within hours (Lords of Men pp. 131-132): gone, with the
    count of those that have left their residual wound."""
    wounds.bruises, wounds.spent_bruises = {}, {}


def leave_bruise_wound(wounds: Wounds, residual: WoundSeverity) -> None:
    add_wound(wounds, Dealt(residual, INJURY, crushing=None))


def heal_bruises(wounds: Wounds) -> list[str]:
    """Clear bruises, leaving the residual wounds not already recorded."""
    lines: list[str] = []
    for severity, count in sorted(wounds.bruises.items()):
        label = a_or_an(severity.title())
        bruise = f"{label[0].upper()}{label[1:]} Bruise"
        residual = BRUISE_RESIDUAL.get(severity)
        spent = wounds.spent_bruises.get(severity, 0)
        for number in range(count):
            if residual and number >= spent:
                leave_bruise_wound(wounds, residual)
                lines.append(f"{bruise} left {a_or_an(residual.title())} Wound.")
            else:
                lines.append(f"{bruise} healed.")
    clear_bruises(wounds)
    return lines


#: The bruises that leave their bearer unconscious (Lords of Men p. 131).
UNCONSCIOUS_BRUISES: tuple[BruiseSeverity, ...] = ("incapacitating", "fatal")


def knockout_bruise(wounds: Wounds) -> str | None:
    """The worst bruise leaving its bearer Unconscious ("fatal" or
    "incapacitating"), or None (Lords of Men p. 131)."""
    return next(
        (b for b in reversed(UNCONSCIOUS_BRUISES) if wounds.bruises.get(b, 0)), None
    )


#: How freely the body lets a character act: freely, at a cost the player
#: weighs (a Crisis roll), or not at all.
type ActLevel = Literal["free", "cost", "none"]
ACT_LEVELS_MILDEST_FIRST: tuple[ActLevel, ...] = get_args(ActLevel.__value__)
#: What the character sets out to do: anything, or a fight.
type Doing = Literal["act", "fight"]


class Reason(NamedTuple):
    """One reason the body limits what a character may do, in a sentence
    without its full stop; `problem` marks it ✘ rather than ☞."""

    level: ActLevel
    text: str
    cite: str
    problem: bool = True

    @property
    def line(self) -> str:
        return f"{self.text} ({self.cite})."

    @property
    def marked(self) -> str:
        return (problem if self.problem else todo)(escape(self.line))


class MayAct(NamedTuple):
    """What the body lets a character do now: the worst of its reasons."""

    level: ActLevel
    reasons: tuple[Reason, ...]

    @property
    def bars(self) -> tuple[Reason, ...]:
        return tuple(r for r in self.reasons if r.level == "none")

    @property
    def costs(self) -> tuple[Reason, ...]:
        return tuple(r for r in self.reasons if r.level == "cost")


def _dead(character: Character, _doing: Doing) -> Reason | None:
    if character.wounds.dead:
        return Reason("none", f"{character.name} is dead", "DE p. 404")
    return None


def _incapacitated(character: Character, _doing: Doing) -> Reason | None:
    if character.wounds.incapacitated:
        return Reason(
            "none", f"{character.name} is Incapacitated: no actions", "DE p. 404"
        )
    return None


def _critical(character: Character, _doing: Doing) -> Reason | None:
    found = next((d for d in character.wounds.diseases if d.level == "Critical"), None)
    if found is None:
        return None
    return Reason(
        "none",
        f"{character.name} has a Critical disease ({found.name}): no actions",
        "Art & Academe p. 46",
    )


def _unconscious(character: Character, _doing: Doing) -> Reason | None:
    if character.fatigue_level == "unconscious":
        return Reason("none", f"{character.name} is Unconscious", "DE p. 403")
    if bruise := knockout_bruise(character.wounds):
        return Reason(
            "none",
            f"{character.name} is Unconscious ({a_or_an(bruise.title())} Bruise)",
            "Lords of Men p. 131",
        )
    return None


_FRAIL_TEXT: dict[Doing, str] = {
    "act": (
        "Decrepitude 4: extremely frail; a long journey, a fight or other "
        "stressful activity means a roll on the Crisis Table"
    ),
    "fight": "Decrepitude 4: this fight means a roll on the Crisis Table for them",
}


def _frail(character: Character, doing: Doing) -> Reason | None:
    """Decrepitude 4: a Crisis roll for stress; 5 or more: bedridden and
    dying, a cost the player still may pay, never a bar (DE p. 392)."""
    if character.wounds.dead:
        return None
    if aging.dying(character):
        return Reason(
            "cost",
            f"Decrepitude {character.aging.decrepitude}: bedridden, dying within "
            "a few months; no mortal help can save them",
            "DE p. 392",
        )
    if aging.frail(character):
        return Reason("cost", _FRAIL_TEXT[doing], "DE p. 392", problem=False)
    return None


CHECKS: tuple[Callable[[Character, Doing], Reason | None], ...] = (
    _dead,
    _incapacitated,
    _critical,
    _unconscious,
    _frail,
)


def may_act(character: Character, doing: Doing = "act") -> MayAct:
    """What the body lets `character` do now, setting out to do `doing`:
    every check's reason, and the worst of their levels."""
    reasons = tuple(r for check in CHECKS if (r := check(character, doing)))
    worst = max((ACT_LEVELS_MILDEST_FIRST.index(r.level) for r in reasons), default=0)
    return MayAct(ACT_LEVELS_MILDEST_FIRST[worst], reasons)
