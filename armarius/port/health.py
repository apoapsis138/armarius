"""How a character fares in body, as the sheet shows it: their wounds, their
Fatigue, what harm takes from their totals and who tends them (DE pp. 403-408).
Its forms are in `health_forms`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial
from typing import Final

from ..catalog import Citation
from ..commands import FatigueLost
from ..records import WOUND_LEVELS, Character, SagaDate, Wound, WoundLevel
from ..rules import (
    BURDEN_CITATION,
    FATIGUE_LEVELS,
    RECOVERY_CITATION,
    SOAK_CITATION,
    WOUND_CITATION,
    WOUND_PENALTIES,
    Breakdown,
    RuleContext,
    WoundRange,
    encumbrance_total,
    fatigue_level,
    fatigue_penalty,
    has_days,
    healing,
    is_dead,
    is_incapacitated,
    is_unconscious,
    recoveries_due,
    recovery_roll,
    recovery_waiting,
    size_total,
    sleep_roll,
    soak_total,
    wound_penalty,
    wound_ranges,
)
from .almanac import full_date
from .care_form import EditCareForm
from .conditions import CONDITIONS, CONDITIONS_ADDED
from .creation import signed
from .death import DEATH, with_death
from .forms import Act
from .health_forms import (
    DeleteWoundForm,
    FatigueRollForm,
    RecordWoundForm,
    SetFatigueForm,
    SleepRollForm,
    wound_named,
)
from .medics import Medics, medic_named, with_medic
from .recovery_forms import BoundRollForm, OverdidItForm, RecoveryRollForm
from .sheet import (
    Entry,
    Fact,
    Section,
    SectionView,
    SeenContext,
    StateLabel,
    Summary,
)
from .subject import Subject

NONE: Final = "—"
RECOVERY_ROLL: Final = "Recovery Roll"


def alive_in_play(context: SeenContext) -> bool:
    return has_days(context.character)


# --- Wounds ---


def _next_roll(character: Character, wound: Wound) -> str:
    """The day it is next rolled for, with the time of it where there are two a
    day; a dash for none."""
    dying = wound.level == "Incapacitating"
    for when, due in recoveries_due(character):
        if due.id == wound.id or (dying and due.level == wound.level):
            return in_brief(when) if dying else full_date(when)
    return NONE


def in_brief(when: SagaDate) -> str:
    """Such as "10 June 1220, night"."""
    return f"{full_date(when)}, {'night' if when.night else 'morning'}"


def _wounds(context: SeenContext) -> tuple[Entry, ...]:
    who = context.character
    penalty = -who.incapacitated_penalty

    def listed(wound: Wound) -> Entry:
        dying = wound.level == "Incapacitating"
        aggravated = wound == who.lingering_injury_aggravated
        cells = (
            wound_named(who, wound) if aggravated else wound.level,
            wound.cause.capitalize(),
            full_date(wound.day_taken),
            _next_roll(who, wound),
            signed(penalty if dying else wound.bonus),
        )
        facts = zip(WOUND_COLUMNS[1:], cells[1:], strict=True)
        return Entry(
            key=wound.id,
            cells=cells,
            citation=RECOVERY_CITATION,
            details=Summary(
                title=wound_named(who, wound),
                facts=tuple(Fact(label=label, value=said) for label, said in facts),
            ),
        )

    worst_first = sorted(
        healing(who), key=lambda w: (-WOUND_LEVELS.index(w.level), w.day_taken)
    )
    return tuple(listed(each) for each in worst_first)


def with_wound_acts(
    found: Subject, listed: SectionView, medics: Medics, *, stays_well_waits: bool
) -> SectionView:
    """Each wound with what its next roll has added, and what may be done."""
    who, rules = found.character, found.context
    wounds = {each.id: each for each in healing(who)}
    storyguide, reads_only = (
        found.standing == "storyguide",
        found.standing == "anyone",
    )

    def acting(entry: Entry) -> Entry:
        wound = wounds[entry.key]
        terms, _ = recovery_roll(with_medic(rules, wound, medics), wound)
        waits = recovery_waiting(who, rules.saga.date, wound.id) is not None
        acts = (
            *(
                (
                    Act(
                        label=RECOVERY_ROLL,
                        form=RecoveryRollForm(character_id=who.id, wound_id=wound.id),
                    ),
                )
                if waits and not reads_only
                else ()
            ),
            *(
                (
                    Act(
                        label="Delete",
                        form=DeleteWoundForm(character_id=who.id, wound_id=wound.id),
                        intent="take_off",
                    ),
                )
                if storyguide
                else ()
            ),
        )
        return replace(entry, breakdown=terms, acts=acts)

    entries = tuple(acting(each) for each in listed.entries)
    labels = {act.label for each in entries for act in each.acts}
    offered = (
        *((RECOVERY_ROLL,) if RECOVERY_ROLL in labels else ()),
        *(("Delete",) if storyguide else ()),
    )
    adds = (
        Act(label="Record a Wound", form=RecordWoundForm(character_id=who.id)),
        Act(
            label="Overdid It",
            form=OverdidItForm(character_id=who.id),
            why_not="" if who.wounds else "No wounds",
        ),
        *(
            (Act(label="Stamina Roll", form=BoundRollForm(character_id=who.id)),)
            if stays_well_waits
            else ()
        ),
    )
    return replace(
        listed,
        entries=entries,
        acts=() if reads_only else adds,
        entry_acts=offered,
    )


def wound_bands(context: SeenContext) -> tuple[Entry, ...]:
    """What damage past their Soak does, each with how many they have taken."""
    who = context.character
    taken = {
        level: sum(wound.level == level for wound in who.wounds)
        for level in WOUND_LEVELS
    }

    def said(band: WoundRange) -> str:
        reach = f"{band.low}–{band.high}" if band.high else f"{band.low}+"
        if band.low == band.high:
            reach = str(band.low)
        penalty = WOUND_PENALTIES[band.name]
        return f"{reach} · {penalty}" if penalty else reach

    return tuple(
        Entry(
            key=band.name,
            cells=(band.name, said(band)),
            score=int(is_dead(who)) if band.name == "Dead" else taken[band.name],
            citation=WOUND_CITATION,
        )
        for band in wound_ranges(size_total(context.rules).total)
    )


def _with_band_acts(found: Subject, listed: SectionView) -> SectionView:
    if found.standing == "anyone" or is_dead(found.character):
        return listed
    levels: dict[str, WoundLevel] = {each: each for each in WOUND_LEVELS}

    def acting(entry: Entry) -> Entry:
        if entry.key not in levels:
            return entry
        level = levels[entry.key]
        form = RecordWoundForm(character_id=found.character.id, level=level)
        act = Act(label="Record", form=form, in_full=f"Record a {level} Wound")
        return replace(entry, acts=(act,))

    return replace(listed, entries=tuple(acting(each) for each in listed.entries))


# --- Fatigue ---


def _fatigue(context: SeenContext) -> tuple[Entry, ...]:
    now = fatigue_level(context.character)
    return tuple(
        Entry(
            key=level.name,
            cells=(f"{level.name} {level.penalty}" if level.penalty else level.name,),
            score=int(level is now),
        )
        for level in FATIGUE_LEVELS
    )


def _with_fatigue_acts(found: Subject, listed: SectionView) -> SectionView:
    who = found.character
    long_term = who.long_term_fatigue
    notes = (f"{long_term} Long-Term",) if long_term else ()
    listed = replace(listed, notes=notes)
    if found.standing == "anyone":
        return listed
    version = found.read.versions[who.id]

    def acting(at: int, entry: Entry) -> Entry:
        if entry.score:
            return entry
        # The Long-Term levels are lost first, so the fewest are changed.
        lasting = min(long_term, at)
        to = FatigueLost(short_term=at - lasting, long_term=lasting)
        form = SetFatigueForm(character_id=who.id, version=version, to=to)
        label = f"Set Fatigue to {entry.key}"
        return replace(
            entry, acts=(Act(label=entry.cells[0], form=form, in_full=label),)
        )

    return replace(
        listed,
        entries=tuple(acting(at, each) for at, each in enumerate(listed.entries)),
        acts=(
            Act(
                label="Rest",
                form=SetFatigueForm(character_id=who.id, version=version, to="all"),
                why_not=_why_no_rest(who),
            ),
            Act(
                label="Fatigue Roll",
                form=FatigueRollForm(character_id=who.id),
                why_not=why_idle(who),
            ),
            *_sleep_acts(found),
        ),
    )


def _why_no_rest(who: Character) -> str:
    if who.baneful_circumstances:
        return "Baneful Circumstances"
    return "" if who.short_term_fatigue else "No Short-Term Fatigue"


def why_idle(who: Character) -> str:
    """Why they can't act, in a word; empty if they can."""
    if is_incapacitated(who):
        return "Incapacitated"
    return "Unconscious" if is_unconscious(who) else ""


def _sleep_acts(found: Subject) -> tuple[Act, ...]:
    """The roll for tonight's sleep, for one who may not sleep soundly."""
    context = found.context
    unrolled = replace(
        context, character=replace(context.character, tonights_sleep=None)
    )
    try:
        sleep_roll(unrolled, 0)
    except ValueError:
        return ()
    rolled = context.character.tonights_sleep is not None
    return (
        Act(
            label="Roll Tonight's Sleep",
            form=SleepRollForm(character_id=context.character.id),
            why_not="Rolled for tonight" if rolled else "",
            is_spent=rolled,
        ),
    )


# --- What harm takes from their totals, and who tends them ---


def total_penalty(context: RuleContext) -> Breakdown:
    """What wounds and Fatigue together take from a roll, the most first."""
    wounds, tired = wound_penalty(context), fatigue_penalty(context)
    taken = (each for each in (*wounds.lines, *tired.lines) if each.amount)
    lines = tuple(sorted(taken, key=lambda each: each.amount))
    unknown = tuple(dict.fromkeys((*wounds.unknown, *tired.unknown)))
    return replace(wounds, lines=lines, unknown=unknown)


#: How many of what is so of them a header names.
_NAMED: Final = 2


def header_labels(context: SeenContext) -> tuple[StateLabel, ...]:
    """What weighs on one In Play, the worst first. Of the dead, that alone."""
    who = context.character
    if is_dead(who):
        return (StateLabel(words="Dead", tone="danger"),)
    if not alive_in_play(context):
        return ()
    penalty = total_penalty(context.rules).total
    harm = [why_idle(who), f"{signed(penalty)} to rolls" if penalty else ""]
    names = [each.cells[0] for each in CONDITIONS["conditions"].entries(context)]
    told = names[:_NAMED]
    if more := len(names) - len(told):
        told[-1] += f" +{more} more"
    return (
        *(StateLabel(words=each, tone="danger") for each in harm if each),
        *(StateLabel(words=each, tone="warning") for each in told),
    )


def _harm(context: SeenContext) -> tuple[Entry, ...]:
    rules = context.rules

    def worked(name: str, total: Breakdown, page: Citation) -> Entry:
        said = signed(total.total) if "Penalty" in name else str(total.total)
        return Entry(
            key=name,
            cells=(name, said),
            citation=page,
            breakdown=total,
            details=Summary(title=name, subtitle=said),
        )

    return (
        worked("Soak", soak_total(rules), SOAK_CITATION),
        worked("Encumbrance", encumbrance_total(rules), BURDEN_CITATION),
        worked("Wound Penalty", wound_penalty(rules), WOUND_CITATION),
        worked("Total Penalty", total_penalty(rules), WOUND_CITATION),
    )


def _care(context: SeenContext) -> tuple[Entry, ...]:
    aid = context.character.magical_aid
    said = f"{aid.name} {signed(aid.bonus)}" if aid else NONE
    entry = Entry(key="Magical Aid", cells=("Magical Aid", said))
    if aid is not None:
        days = f"{full_date(aid.first_day)} to {full_date(aid.last_day)}"
        entry = replace(entry, details=Summary(title=aid.name, subtitle=days))
    return (
        Entry(key="Chirurgeon", cells=("Chirurgeon", NONE)),
        Entry(key="Physician", cells=("Physician", NONE)),
        entry,
    )


def with_care(found: Subject, listed: SectionView, medics: Medics) -> SectionView:
    """Who tends them by name, and the form that changes it."""
    who, catalog = found.character, found.context.catalog
    tended: dict[str, str] = {
        "Chirurgeon": medic_named(who.chirurgeon, "injury", medics, catalog),
        "Physician": medic_named(who.physician, "disease", medics, catalog),
    }
    entries = tuple(
        replace(each, cells=(each.key, tended.get(each.key) or each.cells[1]))
        for each in listed.entries
    )
    form = EditCareForm(character_id=who.id)
    acts = () if found.standing == "anyone" else (Act(label="Edit Care", form=form),)
    return replace(listed, entries=entries, acts=acts)


WOUND_COLUMNS: Final = ("Wound", "Cause", "Taken", "Next Roll", "Bonus")
_FACT: Final = ("Fact", "Value")
_HURT: Final = ("wounds", "lingering_injury_aggravated", "incapacitated_penalty")
_TIRED: Final = ("short_term_fatigue", "long_term_fatigue")
#: What changes a total that someone's Virtues, Flaws and gear change.
_HELD: Final = (
    "virtues_and_flaws",
    "states",
    "gear",
    "stamina",
    "strength",
    "year_of_birth",
)
_ALIVE: Final = ("play_state", "dead_on")

HEALTH: Final[Mapping[str, Section]] = {
    "death": DEATH,
    "wounds": Section(
        title="Health",
        columns=WOUND_COLUMNS,
        numeric_columns=("Bonus",),
        reads=(*_ALIVE, *_HURT, *_HELD, "magical_aid", "baneful_circumstances"),
        entries=_wounds,
        given=alive_in_play,
    ),
    "wound_track": Section(
        title="Wound Track",
        columns=("Wound", "Damage past Soak"),
        reads=(*_ALIVE, *_HURT, *_HELD),
        entries=wound_bands,
        given=lambda context: context.character.play_state == "In Play",
    ),
    "fatigue": Section(
        title="Fatigue",
        columns=("Level",),
        reads=(*_ALIVE, *_TIRED),
        entries=_fatigue,
        given=alive_in_play,
    ),
    **CONDITIONS,
    "harm": Section(
        title="Harm",
        columns=_FACT,
        reads=(*_ALIVE, *_HURT, *_TIRED, *_HELD),
        entries=_harm,
        given=alive_in_play,
    ),
    "care": Section(
        title="Care",
        columns=_FACT,
        reads=(*_ALIVE, "chirurgeon", "physician", "magical_aid"),
        entries=_care,
        given=alive_in_play,
    ),
}


def health_added(
    medics: Medics, *, events: tuple[str, ...], stays_well_waits: bool
) -> dict[str, Callable[[Subject, SectionView], SectionView]]:
    """What adds to each section what its viewer may do there; `events` are what
    fell on the day they died."""
    return {
        "death": partial(with_death, events=events),
        "wounds": partial(
            with_wound_acts, medics=medics, stays_well_waits=stays_well_waits
        ),
        "wound_track": _with_band_acts,
        "fatigue": _with_fatigue_acts,
        **CONDITIONS_ADDED,
        "care": partial(with_care, medics=medics),
    }
