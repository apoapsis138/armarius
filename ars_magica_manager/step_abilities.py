"""The Abilities of a Creation Worksheet xp step as one table to type in:
each Ability the stages so far have given xp, the xp each earlier stage
put in (read-only), and this step's xp in a box. One save writes the step's
entries for every row shown, one entry an Ability, replacing what the step
spent on them before; the step's noted entries (the Native Language) and
the other steps are left alone. Over budget is allowed: the meters say so.

Pattern: Builder. `ability_table` builds the rows from the character, and
`save` applies what was typed in one go (the desktop runs it as one Act,
so a Remote seat sends it as one change).
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import creation
from .arts import FORMS, TECHNIQUES
from .commands import Act, Form, Picked, Refuse
from .forms import worksheet as wf
from .markup import escape, problem
from .models import Character, CreationXp, Saga
from .rules import creation_later as later
from .rules import creation_magus as magus
from .rules import creation_xp as cx
from .rules.creation_access import GILD_POOL
from .worksheet import ENTRY_STEPS, GRID_STEPS, target_score
from .worksheet_feedback import Meter

#: How far into a life each stage is: a step shows the stages up to its own.
_RANK = {
    "childhood": 0,
    "youth": 0,
    "later_life": 1,
    "package": 1,
    "virtue": 1,
    "free": 1,
    "training": 2,
    "apprenticeship": 2,
    "gauntlet": 3,
}

#: Early Childhood's own read-only column: the Native Language's 75 xp.
NATIVE_COLUMN = "native"


def column_title(key: str) -> str:
    """An earlier stage's column heading."""
    return "Native Language" if key == NATIVE_COLUMN else ENTRY_STEPS[key]


@dataclass(frozen=True)
class AbilityRow:
    """One Ability: the xp this step spent on it (its box), the xp each
    earlier column gave it, and its Specialty."""

    name: str
    xp: int
    earlier: dict[str, int] = field(default_factory=dict[str, int])
    specialty: str = ""
    #: Whether the step's xp may buy it (a Virtue's Ability may not): if
    #: not, and the step spent nothing on it, its box is shut.
    buys: bool = True


@dataclass(frozen=True)
class AbilityTable:
    step: str
    #: The earlier columns, in order (ENTRY_STEPS keys, or NATIVE_COLUMN).
    stages: list[str]
    rows: list[AbilityRow]


#: What each table step's xp may buy (its Spend xp form's targets).
_TARGETS: dict[str, Callable[[Character], Sequence[str]]] = {
    "childhood": cx.childhood_targets,
    "later_life": later.later_life_targets,
    "apprenticeship": magus.targets,
    "gauntlet": magus.gauntlet_targets,
}


def _buys(targets: Sequence[str], name: str) -> bool:
    """Whether `name` is one of `targets`, a family's ("Area Lore:
    {region}") taking any of its members."""
    return name in targets or any(
        (prefix := wf.family_prefix(t)) and name.startswith(prefix) for t in targets
    )


def _own(character: Character, step: str, target: str) -> list[CreationXp]:
    """The step's unnoted entries on `target`: what its box writes."""
    return [x for x in cx.entries(character, step) if x.target == target and not x.note]


def _column(step: str, entry: CreationXp) -> str | None:
    """The read-only column `entry` shows in on `step` (None: not shown)."""
    if cx.is_art(entry.target) or entry.step not in _RANK:
        return None
    if entry.step == step:
        return NATIVE_COLUMN if entry.note == cx.NATIVE else None
    return entry.step if _RANK[entry.step] <= _RANK[step] else None


def ability_table(
    character: Character, step: str, added: Iterable[str] = ()
) -> AbilityTable:
    """The step's Abilities, by name: those the stages up to this one gave
    xp, those on the sheet the worksheet never touched (from a Virtue, say),
    and `added`."""
    rank = _RANK[step]
    worked = [x for x in character.creation_xp if x.step in _RANK]
    names = {
        x.target for x in worked if not cx.is_art(x.target) and _RANK[x.step] <= rank
    }
    touched = {x.target for x in worked}
    names |= {a.name for a in character.abilities if a.name not in touched}
    names |= set(added)
    earlier: dict[str, dict[str, int]] = {}
    for x in worked:
        key = _column(step, x)
        if key is not None:
            cell = earlier.setdefault(x.target, {})
            cell[key] = cell.get(key, 0) + creation.gained_xp(x)
    used = {key for cells in earlier.values() for key in cells}
    stages = [k for k in (NATIVE_COLUMN, *ENTRY_STEPS) if k in used]
    specialties = {a.name: a.specialty or "" for a in character.abilities}
    targets = _TARGETS[step](character)
    rows = [
        AbilityRow(
            name,
            sum(x.xp for x in _own(character, step, name)),
            earlier.get(name, {}),
            specialties.get(name, ""),
            _buys(targets, name),
        )
        for name in sorted(names)
    ]
    return AbilityTable(step, stages, rows)


@dataclass(frozen=True)
class ArtRow:
    """One Art: the xp this step spent on it (its box), and the xp it had
    before this step (shown on Years past Gauntlet)."""

    name: str
    xp: int
    before: int = 0
    buys: bool = True


@dataclass(frozen=True)
class ArtGroup:
    """One column of the grid: its heading (Technique or Form) and its
    Arts."""

    title: str
    rows: list[ArtRow]


@dataclass(frozen=True)
class ArtGrid:
    """A magus's Arts on an xp step, in three groups: the Techniques, the
    first five Forms and the last five. `before`: the step shows what each
    Art had already (Years past Gauntlet)."""

    before: bool
    groups: list[ArtGroup]

    def rows(self) -> list[ArtRow]:
        return [row for group in self.groups for row in group.rows]


#: The step whose Arts grid shows each Art's xp before it.
BEFORE_STEPS = ("gauntlet",)


def art_grid(character: Character, step: str) -> ArtGrid | None:
    """The step's Arts grid, or None on a step with no grid or when its xp
    buys no Art and it has spent none on one (a character with no Arts)."""
    if step not in GRID_STEPS:
        return None
    targets = _TARGETS[step](character)
    if not any(cx.is_art(t) for t in targets) and not any(
        cx.is_art(x.target) for x in cx.entries(character, step) if not x.note
    ):
        return None

    def row(art: str) -> ArtRow:
        own = _own(character, step, art)
        had, _ = target_score(character, art)
        # Not below 0 where the sheet's xp was lowered by hand.
        before = max(0, had.total - sum(creation.gained_xp(x) for x in own))
        return ArtRow(art, sum(x.xp for x in own), before, art in targets)

    half = len(FORMS) // 2
    groups = [
        ArtGroup("Technique", [row(t) for t in TECHNIQUES]),
        ArtGroup("Form", [row(f) for f in FORMS[:half]]),
        ArtGroup("Form", [row(f) for f in FORMS[half:]]),
    ]
    return ArtGrid(step in BEFORE_STEPS, groups)


def _merging_changes_gain(
    character: Character, target: str, entries: Sequence[CreationXp]
) -> bool:
    """Whether one spend of `entries`' xp together would add a different
    xp to `target` than they add apart."""
    gained, _total = creation.spend_preview(
        character, target, sum(x.xp for x in entries)
    )
    return gained != sum(creation.gained_xp(x) for x in entries)


def save(
    character: Character,
    step: str,
    typed: Mapping[str, int],
    specialties: Mapping[str, str],
) -> None:
    """Write `typed` (Ability or Art -> this step's xp, below 0 taken as
    0) as the step's one entry on each, one not typed but spent on more
    than once kept as one entry too (unless an Affinity would make the one
    gain less than the several), and give the Abilities their
    `specialties` ("" clears one)."""
    stacked: dict[str, int] = {}
    for entry in cx.entries(character, step):
        if not entry.note:
            stacked[entry.target] = stacked.get(entry.target, 0) + entry.xp
    for target, wanted in {**stacked, **typed}.items():
        xp = max(0, wanted)
        old = _own(character, step, target)
        if len(old) == 1 and old[0].xp == xp:
            continue
        if target not in typed and _merging_changes_gain(character, target, old):
            # An Affinity rounds up on each spend: merged, it would gain less.
            continue
        keep = old[0] if old and xp else None
        for entry in old:
            if entry is not keep:
                creation.refund_creation_xp(character, entry)
        if keep is not None:
            creation.change_creation_xp(character, keep, target, xp)
        elif xp:
            creation.spend_creation_xp(character, CreationXp(step, target, xp))
    for target, specialty in specialties.items():
        if specialty:
            creation.set_specialty(character, target, specialty)
        else:
            for ability in character.abilities:
                if ability.name == target:
                    ability.specialty = None


SPELL_STEPS = {"apprenticeship": magus.SPELLS_STEP, "gauntlet": magus.GAUNTLET_SPELLS}


@dataclass
class SpellChanges:
    added: list[tuple[str, int, bool]] = field(default_factory=list)
    removed: set[str] = field(default_factory=set)
    funding: dict[str, bool] = field(default_factory=dict)

    def apply(self, saga: Saga, character: Character, step: str) -> None:
        ledger = SPELL_STEPS[step]
        for entry in cx.entries(character, ledger):
            if entry.target in self.removed:
                creation.forget_creation_spell(saga, character, entry)
            elif entry.target in self.funding:
                entry.note = GILD_POOL if self.funding[entry.target] else ""
        for spell_id, level, gild in self.added:
            creation.learn_creation_spell(
                saga, character, ledger, spell_id, level, pool=GILD_POOL if gild else ""
            )


def save_command(
    character: Character,
    step: str,
    typed: Mapping[str, int],
    specialties: Mapping[str, str],
    *,
    saga: Saga | None = None,
    spells: SpellChanges | None = None,
) -> Act | Refuse:
    """The step's Save, as one command; refused if a Specialty is given
    to an Ability the save leaves off the sheet (it has no xp)."""
    typed, specialties = dict(typed), dict(specialties)
    after = preview(character, step, typed, specialties)
    held = {a.name for a in after.abilities}
    lost = sorted(n for n, s in specialties.items() if s and n not in held)
    if lost:
        return Refuse(
            "Save",
            f"{escape(', '.join(lost))}: give it some xp before its Specialty, "
            "or clear the Specialty.",
        )

    def apply() -> None:
        save(character, step, typed, specialties)
        if spells is not None and saga is not None:
            spells.apply(saga, character, step)

    return Act(apply)


#: A meter's unit as the points line says it.
_UNIT_WORDS = {"levels": "spell levels"}


def points_line(meters: Sequence[Meter]) -> str:
    """ "Points: 180 of 240 xp, 60 left · 35 of 120 spell levels, 85
    left" (what is left in bold), a budget that is over marked with the
    app's ✘; budgets in the same unit are named, so the line says which is
    which."""
    units = [m.unit for m in meters]
    parts = []
    for meter in meters:
        rest = f"{-meter.left} over" if meter.over else f"{meter.left} left"
        unit = _UNIT_WORDS.get(meter.unit, meter.unit)
        words = f"{meter.spent} of {meter.total} {unit}, [b]{rest}[/]"
        if units.count(meter.unit) > 1:
            words = f"{escape(meter.label)} {words}"
        parts.append(problem(words) if meter.over else words)
    return "[b]Points:[/] " + " · ".join(parts)


def add_ability(character: Character, step: str) -> Form:
    """Add an Ability…: an Ability the step's xp may buy that isn't a row
    yet (a family, "Area Lore", asks which one). It ends with the name
    picked and changes nothing: the row waits for Save."""
    shown = {row.name for row in ability_table(character, step).rows}
    targets = [
        t for t in _TARGETS[step](character) if not cx.is_art(t) and t not in shown
    ]

    def missing(values: dict[str, Any]) -> str | None:
        prefix = wf.family_prefix(values["target"] or "")
        if prefix and not (values.get("detail") or "").strip():
            return f"Say which {prefix.rstrip(': ')}."
        return None

    return Form(
        "Add an Ability",
        lambda: wf.creation_xp_fields(targets)[:2],
        lambda values: Picked(wf.creation_xp_target(values)),
        validate=missing,
        save_label="Add",
    )


def preview(
    character: Character,
    step: str,
    typed: Mapping[str, int],
    specialties: Mapping[str, str],
) -> Character:
    """A copy of `character` as if `typed` were saved: its scores and the
    step's meters as they would be."""
    after = copy.deepcopy(character)
    save(after, step, typed, specialties)
    return after
