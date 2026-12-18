"""The Creation Worksheet, independent of how it is drawn: for each step
of a record In Creation (rules.creation.steps_for), what the step shows
and what its buttons and list rows do.

A step's `Panel` has its budget text, its buttons (`Action`s) and its
list (`StepList`: a heading line and `Row`s, with what Add does). Every
button and row verb starts a command (commands.py), the same steps the
sheets' own buttons run, so the desktop draws the worksheet once and runs
its commands as it runs the sheets'. `PANELS` holds each step's panel; a
step with none shows only its checks. The last step ends with
worksheet_forms.move_to_play.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from . import aging_chart, catalog, creation, sourcebooks, storage, traditions
from . import books as bk
from . import covenants as cov_rules
from . import laboratories as lab_rules
from . import possessions as pos
from . import sheet_text as st
from .arts import ART_DESCRIPTIONS, ARTS
from .boon_hook_text import boon_hook_info_text
from .commands import (
    Act,
    Choice,
    Choose,
    Command,
    Confirm,
    PickerKind,
    Refuse,
    SectionOps,
)
from .covenants import boon_hook_points, covenant_boon_points, covenant_hook_points
from .forms import animal as animal_forms
from .forms import character as cf
from .forms import covenant as covf
from .forms import device as device_forms
from .forms import inhabitant as inhf
from .forms import interests as interests_forms
from .forms import lab_item as item_forms
from .forms import laboratory as labf
from .forms import library as library_forms
from .forms import more
from .forms import possession as posf
from .forms import trait as tf
from .forms import virtue as vf
from .forms import worksheet as wf
from .forms.worksheet import MARKS, Record
from .markup import aligned, escape, plural
from .models import (
    INCOME_TYPE_DEFAULTS,
    ArtScore,
    Book,
    Character,
    Covenant,
    CreationXp,
    EnchantedDevice,
    IncomeSource,
    Inhabitant,
    InhabitantKind,
    Laboratory,
    Possession,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from .rules import aging as aging_rules
from .rules import (
    animal_aging,
    base_covenants,
    childhood,
    covenfolk,
    harm,
    realms,
    schools,
    scores,
)
from .rules import animal_grogs as ag
from .rules import creation as rules
from .rules import creation_access as access
from .rules import creation_character as cc
from .rules import creation_characteristics as cch
from .rules import creation_covenant as cov
from .rules import creation_later as later
from .rules import creation_magus as magus
from .rules import creation_packages as packages
from .rules import creation_tradition as ct
from .rules import creation_virtues as cv
from .rules import creation_xp as cx
from .rules import library as book_rules
from .rules import xp as xp_rules

Start = Callable[[], Command]


@dataclass
class Action:
    """A button on a step: `start` builds its first step."""

    label: str
    start: Start
    #: The anchor the button is marked with when `start` asks a menu (the
    #: menu's Choose.anchor); "" when it asks none.
    anchor: str = ""
    #: The titled section the button is drawn in, apart from the step's
    #: own buttons ("": beside the step's heading).
    group: str = ""


@dataclass
class Row:
    """A row of a step's list: its label (markup, in the list's columns),
    the details shown while it is chosen, and what Edit and Delete start
    (None: that verb does nothing on this row). A heading row has no
    verbs and can't be chosen. `cells` is the same row a cell per column
    of its list's `columns`, for the desktop's real table (a
    heading's other cells, when set, title the columns of the rows under
    it)."""

    label: str
    details: str = ""
    edit: Start | None = None
    delete: Start | None = None
    heading: bool = False
    cells: list[str] | None = None


@dataclass
class StepList:
    """A step's list: its column headings, rows, and what Add starts."""

    header: str
    rows: Callable[[Saga, Record], list[Row]]
    add: Callable[[Saga, Record], Command] | None = None
    #: What Add, Edit and Delete do here, as their buttons say ("Spend xp").
    add_label: str = "Add"
    #: None: no row can be edited.
    edit_label: str | None = "Edit"
    delete_label: str = "Delete"
    #: The details before a row is chosen.
    hint: str = "Choose a row to see its details."
    #: `header`'s column titles, one a cell of each row (Row.cells).
    columns: list[str] = field(default_factory=list)
    #: The anchor Add is marked with when `add` asks a menu (the menu's
    #: Choose.anchor); "" when it asks none.
    anchor: str = ""


@dataclass
class Panel:
    """What a step shows above its checks."""

    #: The step's budget and what's spent, as markup (may be "").
    budget: Callable[[Saga, Record], str] = lambda saga, record: ""
    #: The step's buttons for this record.
    actions: Callable[[Saga, Record], list[Action]] = lambda saga, record: []
    #: The step's list (None: it has none).
    list: StepList | None = field(default=None)
    #: The line shown in the section holding the grouped buttons.
    group_hint: Callable[[Saga, Record], str] = lambda saga, record: ""
    #: A heading of its own for the step's table, below the grouped
    #: section ("": the table sits under the step's heading).
    table_title: str = ""


#: (record kind, step key) -> the step's panel. Record kind:
#: "character", "covenant" or "laboratory".
PANELS: dict[tuple[str, str], Panel] = {}


def record_kind(record: Record) -> str:
    if isinstance(record, Character):
        return "character"
    if isinstance(record, Covenant):
        return "covenant"
    return "laboratory"


def panel_for(record: Record, step: str) -> Panel:
    return PANELS.get((record_kind(record), step), Panel())


def check_lines(found: list[rules.Check]) -> str:
    """Creation checks as worksheet lines: a mark, the rule, what the record
    has."""
    if not found:
        return "[dim]No creation checks at this step.[/]"
    return "\n".join(check_line(c) for c in found)


def check_line(c: rules.Check) -> str:
    """One check as a worksheet line; a must with nothing entered says
    so in the mark's own words."""
    detail = escape(c.detail)
    if c.status == "todo":
        detail = f"not done yet ({detail})"
    return f"{MARKS[c.status]} {escape(c.label)}: {detail}"


def step_statuses(
    saga: Saga, record: Record
) -> list[tuple[rules.Step, rules.StepStatus]]:
    """Every step of the record's worksheet, in order, with how its checks
    stand: the one place a step's state is worked out."""
    return [
        (step, rules.step_status(rules.checks(saga, record, step.key)))
        for step in rules.steps_for(record)
    ]


def step_label(saga: Saga, record: Record, step: rules.Step) -> str:
    """A step as the progress list shows it: its mark and title."""
    return (
        f"{MARKS[rules.step_status(rules.checks(saga, record, step.key))]} {step.title}"
    )


@dataclass(frozen=True)
class Progress:
    """How far a record's worksheet is: `done` of the `checked` steps are
    done (every must met: only advice, if anything, is left), and `tally`
    is every check's count ("1 rule broken, 3 not done yet")."""

    done: int
    checked: int
    tally: str


def progress(saga: Saga, record: Record) -> Progress:
    statuses = [status for _step, status in step_statuses(saga, record)]
    # Steps with no checks (a review) don't count either way.
    checked = [status for status in statuses if status != "none"]
    return Progress(
        sum(status in ("pass", "advice") for status in checked),
        len(checked),
        rules.summary(rules.checks(saga, record)),
    )


def progress_text(saga: Saga, record: Record, found: Progress | None = None) -> str:
    """How many steps are done, and every check's tally (`found`: worked out
    already)."""
    found = found or progress(saga, record)
    return f"{found.done} of {found.checked} steps done\n{found.tally}"


def next_step(saga: Saga, record: Record) -> rules.Step | None:
    """The step to work on next: the first with a rule broken, else the
    first not done yet; None once neither is left (advice alone never
    holds a record back)."""
    statuses = step_statuses(saga, record)
    for wanted in ("warn", "todo"):
        for step, status in statuses:
            if status == wanted:
                return step
    return None


def mode(record: Record) -> str:
    """Whether the record is being made or already in play."""
    return "In Creation" if record.in_creation else "In Play"


def title(record: Record) -> str:
    return f"Creation Worksheet: {escape(record.name)} ({mode(record)})"


def pad(text: str, width: int) -> str:
    """`text` escaped for markup and padded to `width` columns (cut with an
    ellipsis if it's longer), counting the text as shown."""
    if len(text) >= width:
        text = text[: width - 2] + "…"
    return escape(text) + " " * (width - len(text))


def review_lines(saga: Saga, record: Record) -> list[str]:
    """Each step with its open checks: "Concept: 1 rule broken"."""
    lines = []
    for step in rules.steps_for(record):
        found = rules.checks(saga, record, step.key)
        open_checks = [c for c in found if c.status != "pass"]
        if open_checks:
            lines.append(f"  {step.title}: {rules.summary(open_checks)}")
    return lines or ["  every check passes"]


def _character(record: Record) -> Character:
    assert isinstance(record, Character)
    return record


def _covenant(record: Record) -> Covenant:
    assert isinstance(record, Covenant)
    return record


def _laboratory(record: Record) -> Laboratory:
    assert isinstance(record, Laboratory)
    return record


# -- Concept: type, House and age --


def _concept_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    years = cc.age(saga, character)
    rows: list[tuple[str, object]] = [("Type", character.type)]
    if character.type == "magus":
        house = character.hermetic.house
        rows.append(("House", escape(cc.house_name(house)) if house else "(none)"))
        house_def = catalog.load_house_catalog_by_id().get(house or "")
        held = cv.held_house_virtue(character, house_def)
        if held is not None:
            by_id = catalog.load_virtue_flaw_catalog_by_id()
            benefit = catalog.describe_virtue_flaw(held, by_id)
            rows.append(("House benefit", escape(benefit)))
        elif house_def is not None and house_def.benefit:
            rows.append(("House benefit", escape(house_def.benefit)))
    else:
        member = ct.tradition(character)
        if member is not None or traditions.joinable(saga, character):
            rows.append(("Tradition", escape(member.name) if member else "(none)"))
    rows.append(
        (
            "Age",
            f"{years} (born {character.background.year_born})"
            if years is not None
            else "(set Year Born)",
        )
    )
    if character.animal is not None:
        rows += [
            ("Animal", escape(ag.describe(character.animal))),
            ("Aging", escape(animal_aging.schedule_text(character))),
            ("With humans", escape(ag.penalties_text(character))),
        ]
    return aligned(rows)


def _description_edit(saga: Saga, character: Character, section: str) -> Start:
    return lambda: cf.description_edits(saga, character)[section]


def _concept_actions(saga: Saga, record: Record) -> list[Action]:
    character = _character(record)
    actions = [
        Action("Edit type", lambda: cf.character_info_form(saga, character)),
        Action(
            "Edit Year Born",
            _description_edit(saga, character, "Biographical Detail"),
        ),
    ]
    if character.type == "magus":
        actions.append(
            Action(
                "Edit House", _description_edit(saga, character, "Hermetic Background")
            )
        )
        missing = cc.missing_type_virtues(character)
        if missing:
            by_id = catalog.load_virtue_flaw_catalog_by_id()
            names = " and ".join(by_id[vf_id].name for vf_id in missing)
            actions.append(
                Action(f"Add {names}", lambda: wf.add_type_virtues(character))
            )
        house = catalog.load_house_catalog_by_id().get(character.hermetic.house or "")
        if (
            house is not None
            and house.virtues
            and not any(cv.held_option(character, o) for o in house.virtues)
        ):
            actions.append(
                Action(
                    "Add the House Virtue",
                    lambda: wf.add_house_virtue(saga, character),
                )
            )
    if character.type == "mythic companion":
        actions.append(
            Action("Choose status Virtue", lambda: wf.mythic_status(saga, character))
        )
    if character.type == "grog":
        actions.append(
            Action("Animal form", lambda: animal_forms.animal_form(saga, character))
        )
    # A member can always leave, even a tradition the saga no longer offers.
    if traditions.joinable(saga, character) or character.traditions:
        actions.append(
            Action("Choose tradition", lambda: wf.choose_tradition(saga, character))
        )
    if cv.needs_house_virtues(character):
        actions.append(
            Action(
                "Add the House Virtues",
                lambda: wf.add_house_virtues(saga, character),
            )
        )
    if ct.missing_virtues(character):
        actions.append(
            Action(
                "Add the tradition's Virtues",
                lambda: wf.add_tradition_virtues(character),
            )
        )
    return actions


PANELS[("character", "concept")] = Panel(_concept_budget, _concept_actions)


# -- Virtues and Flaws --


def _virtues_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    t = cv.tally(character)
    fewest, most = cv.virtue_allowance(
        character, t.flaw_points, books=sourcebooks.rule_books(saga)
    )
    allowed = f"{most}" if fewest == most else f"{fewest}-{most}"
    rows: list[tuple[str, object]] = [
        ("Virtue points", f"{t.virtue_points} (allowed {allowed})"),
        (
            "Flaw points",
            f"{t.flaw_points} of {cv.max_flaw_points(character)}, "
            f"{t.minor_flaws} of {cv.max_minor_flaws(character)} Minor Flaws",
        ),
    ]
    house = cv.free_benefit(character, books=sourcebooks.rule_books(saga))
    giver = {"the House": "the House", "the tradition": "the Tradition"}.get(
        house.giver, house.giver
    )
    if house.held:
        rows.append((f"Free from {giver}", escape(", ".join(house.held))))
    if house.missing:
        rows.append(
            (
                f"{giver.removeprefix('the ')} still gives",
                escape("; ".join(house.missing)),
            )
        )
    return aligned(rows)


#: The Virtues and Flaws list's columns.
VF_NAME = 44
VF_TIER = 8
VF_HEADER = f"  {'Virtue or Flaw':<{VF_NAME}}{'Tier':<{VF_TIER}}Type"
VF_COLUMNS = ["Virtue or Flaw", "Tier", "Type"]


def _remove_virtue_flaw(saga: Saga, owner: Any, instance: Any) -> Start:
    """Delete `instance` from the owner's Virtues and Flaws (found again
    when asked, since the list may have changed)."""
    return lambda: vf.remove_virtue_flaw(
        saga, owner, owner.virtues_flaws.index(instance)
    )


def virtue_flaw_rows(saga: Saga, character: Character, side: str) -> list[Row]:
    """The worksheet's table for one side, including its free entries."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    benefits = cv.free_benefit(character, books=sourcebooks.rule_books(saga))
    rows: list[Row] = []
    for index, instance in enumerate(character.virtues_flaws):
        definition = by_id.get(instance.vf_id)
        if definition is None or definition.side != side:
            continue
        counted = ag.counted(character, definition)
        points = abs(int(counted.cost)) if counted is not None else 0
        from_house = index in benefits.free_indices
        free = from_house or not points
        name = escape(catalog.describe_virtue_flaw(instance, by_id))
        rows.append(
            Row(
                name,
                st.vf_info_text(character.virtues_flaws, index, None),
                # The sheet's own Edit, offered only where the entry names
                # something to change (Educated's school, Puissant's Art),
                # and not on the House's free Virtue: changed, it could stop
                # being the House's and start to cost a point unasked.
                edit=(lambda index=index: vf.edit_virtue_flaw(saga, character, index))
                if definition.parameters and not from_house
                else None,
                delete=None
                if free
                else lambda index=index: _remove_worksheet_virtue_flaw(
                    saga, character, index
                ),
                cells=[
                    name,
                    (counted or definition).tier,
                    escape(definition.category_label),
                    "free" if free else str(points),
                ],
            )
        )
    return rows


def _remove_worksheet_virtue_flaw(
    saga: Saga, character: Character, index: int
) -> Command:
    confirm = vf.remove_virtue_flaw(saga, character, index)
    after = replace(
        character,
        virtues_flaws=character.virtues_flaws[:index]
        + character.virtues_flaws[index + 1 :],
    )
    lost = access.granted_supernatural(character) - access.granted_supernatural(after)
    retained = [
        f"{escape(name)} keeps its {xp} xp"
        for name in sorted(lost)
        if (xp := creation.target_xp(character, name)) > 0
    ]
    if retained:
        return replace(
            confirm,
            question=f"{confirm.question} {'. '.join(retained)}. Review Ability access in Later Life.",
        )
    return confirm


def _add_virtue_flaw(saga: Saga, owner: Any, side: str | None) -> Command:
    add = vf.virtue_flaw_ops(saga, owner, side).add
    assert add is not None
    return add()


def batch_virtues_flaws(saga: Saga, character: Character, side: str) -> Command:
    def summary(after: Character, picks: Sequence[VirtueFlawInstance]) -> str:
        by_id = catalog.load_virtue_flaw_catalog_by_id()
        names = ", ".join(catalog.describe_virtue_flaw(pick, by_id) for pick in picks)
        tally = cv.tally(after)
        points = f"{tally.virtue_points} in Virtues, {tally.flaw_points} in Flaws"
        open_checks = [
            check
            for check in rules.checks(saga, after, "virtues_flaws")
            if check.status != "pass"
        ]
        lines = [escape(names) if names else "Tick the entries to add.", points]
        if open_checks:
            lines.append(check_lines(open_checks))
        return "\n".join(lines)

    if side == "Virtue":
        return vf.choose_virtue_flaws(
            saga, character, side, summary, picker="worksheet_virtues"
        )
    return vf.choose_virtue_flaws(
        saga, character, side, summary, picker="worksheet_flaws"
    )


PANELS[("character", "virtues_flaws")] = Panel(_virtues_budget)


# -- Characteristics --


def _characteristics_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    found = cch.lines(saga, character)
    spent = sum(line.cost for line in found)
    rows = [
        (
            line.name,
            f"{line.score:+d}  (bought {line.bought:+d}, cost {line.cost:+d}"
            + (f", Great x{line.virtue}" if line.virtue > 0 else "")
            + (f", Poor x{-line.virtue}" if line.virtue < 0 else "")
            + (f", heritage {line.free:+d}" if line.free else "")
            + (f", Size {line.size:+d}" if line.size else "")
            + ")",
        )
        for line in found
    ]
    rows.append(("Points", f"{spent} of {cch.budget(character)}"))
    withheld = cch.arrays_withheld(character)
    if withheld:
        rows.append(("Arrays", f"not offered: {withheld}"))
    return aligned(rows)


def _characteristics_actions(saga: Saga, record: Record) -> list[Action]:
    character = _character(record)
    actions = [
        Action("Edit Characteristics", lambda: cf.characteristics_form(saga, character))
    ]
    if cch.arrays_offered(character):
        actions.append(
            Action(
                "Fill from an array",
                lambda: wf.characteristic_array(character),
                wf.FILL_FROM_AN_ARRAY,
            )
        )
    return actions


PANELS[("character", "characteristics")] = Panel(
    _characteristics_budget, _characteristics_actions
)


# -- the xp steps --


#: Each kind of creation entry, as the details say where xp came from.
ENTRY_STEPS: dict[str, str] = {
    "childhood": "Early Childhood",
    "youth": "Pre-adult Life",
    "later_life": "Later Life",
    "package": "Training package",
    "virtue": "Virtue xp",
    "free": "Free Virtue score",
    "training": "Tradition Training",
    "apprenticeship": "Apprenticeship",
    "gauntlet": "Years past Gauntlet",
}

#: The xp list's columns.
XP_NAME = 30
XP_HEADER = (
    f"  {'Ability or Art':<{XP_NAME}}{'Spent':>6}{'Gained':>8}{'Score':>7}   Specialty"
)
XP_COLUMNS = ["Ability or Art", "Spent", "Gained", "Score", "Specialty"]


def target_score(character: Character, target: str) -> tuple[xp_rules.Progress, str]:
    """`target`'s score and xp on the sheet, and its Specialty."""
    if target in ARTS:
        score = character.arts.get(target.lower(), ArtScore())
        return score.progress, ""
    ability = next((a for a in character.abilities if a.name == target), None)
    if ability is None:
        return xp_rules.progress(0, access.ability_factor(target)), ""
    return ability.progress, ability.specialty or ""


def xp_label(character: Character, entry: CreationXp, suffix: str = "") -> str:
    """An xp row: what it went on, the pool xp spent and the xp it gained
    (more with an Affinity), the score now and the Specialty."""
    progress, specialty = target_score(character, entry.target)
    gained = creation.gained_xp(entry)
    gained_text = f"{gained:>8}"
    if gained != entry.xp:
        gained_text = f"[$text-success]{gained_text}[/]"
    return (
        f"{pad(entry.target + suffix, XP_NAME)}{entry.xp:>6}{gained_text}"
        f"{progress.score:>7}   {escape(specialty)}"
    )


def xp_cells(character: Character, entry: CreationXp, suffix: str = "") -> list[str]:
    """xp_label's row, a cell per XP_COLUMNS."""
    progress, specialty = target_score(character, entry.target)
    gained = creation.gained_xp(entry)
    gained_text = str(gained)
    if gained != entry.xp:
        gained_text = f"[$text-success]{gained_text}[/]"
    return [
        escape(entry.target + suffix),
        str(entry.xp),
        gained_text,
        str(progress.score),
        escape(specialty),
    ]


def xp_details(saga: Saga, character: Character, target: str) -> str:
    """The details of an Art or Ability xp was spent on: its score and xp,
    any Affinity and the creation cap, every worksheet spend on it, and
    what it is."""
    progress, _ = target_score(character, target)
    is_art = target in ARTS
    if is_art:
        bonus, bonus_from = 0, []
        description = ART_DESCRIPTIONS.get(target, "")
        kind = "Art"
    else:
        bonus, bonus_from = scores.ability_bonus(character.virtues_flaws, target)
        definition = st.ability_definition(target)
        description = definition.description if definition else ""
        kind = f"{definition.category} Ability" if definition else "Ability"
    lines = [f"[b]{escape(target)}[/]  [dim]{escape(kind)}[/]"]
    lines.append(st.xp_line(progress, bonus, bonus_from))
    if access.xp_multiplier(character, target) > 1:
        lines.append("[b]Affinity:[/] pool xp spent on it gains half again, rounded up")
    if not is_art:
        cap = access.ability_cap_for(character, ag.cap_age(saga, character), target)
        if cap is None and access.ability_xp_table(target) == "art":
            lines.append("[b]Creation cap:[/] none (it advances as an Art)")
        elif cap is None:
            lines.append("[b]Creation cap:[/] none (Mentored by Demons)")
        else:
            over = " [$text-error](over it)[/]" if progress.score > cap else ""
            taught = schools.cap(character, target)
            why = (
                f" [dim](its school teaches it to {taught}, {schools.SOURCE})[/]"
                if taught is not None and taught == cap
                else ""
            )
            lines.append(f"[b]Creation cap:[/] {cap}{over}{why}")
    spends = [
        f"{ENTRY_STEPS.get(x.step, x.step)} {x.xp}"
        + (
            f" (gained {creation.gained_xp(x)})"
            if creation.gained_xp(x) != x.xp
            else ""
        )
        for x in character.creation_xp
        if x.target == target and x.step in ENTRY_STEPS
    ]
    if spends:
        lines.append(f"[b]Spent on it:[/] {escape(', '.join(spends))}")
    if description:
        lines += ["", escape(description)]
    return "\n".join(lines)


def xp_row(
    saga: Saga,
    character: Character,
    entry: CreationXp,
    targets: Sequence[str] | None,
) -> Row:
    """A row for an xp spend: Edit changes it (with `targets` to choose
    from; None: it can't be changed, only taken back), Delete takes it
    back."""
    return Row(
        xp_label(character, entry),
        xp_details(saga, character, entry.target),
        edit=(
            None
            if targets is None
            else lambda: wf.change_xp(saga, character, entry, targets)
        ),
        delete=lambda: wf.refund_xp(character, entry),
        cells=xp_cells(character, entry),
    )


#: The xp steps whose Abilities are typed in a table (step_abilities):
#: their list keeps the rest, the noted spends and the spells.
TABLE_STEPS = ("childhood", "later_life", "apprenticeship", "gauntlet")
#: The table steps whose Arts are typed too, in a grid.
GRID_STEPS = ("apprenticeship", "gauntlet")


def typed_in_table(entry: CreationXp) -> bool:
    """Whether the step's Abilities table or Arts grid types `entry` (its
    list then leaves it out)."""
    return (
        entry.step in TABLE_STEPS
        and not entry.note
        and (entry.step in GRID_STEPS or not cx.is_art(entry.target))
    )


def xp_rows(
    saga: Saga, character: Character, step: str, targets: Sequence[str]
) -> list[Row]:
    return [
        xp_row(saga, character, x, targets)
        for x in cx.entries(character, step)
        if not typed_in_table(x)
    ]


def xp_list(
    step: str,
    targets: Callable[[Saga, Character], Sequence[str]],
    rows: Callable[[Saga, Record], list[Row]] | None = None,
    add_label: str = "Spend xp",
    *,
    spends: bool = True,
) -> StepList:
    """An xp step's list: Add spends the step's pool xp, Edit changes the
    chosen spend, Delete takes it back. A table step has no Add (its
    Abilities, and on a grid step its Arts, are typed there), nor has one
    with `spends` False."""
    return StepList(
        XP_HEADER,
        rows
        or (
            lambda saga, record: xp_rows(
                saga, _character(record), step, targets(saga, _character(record))
            )
        ),
        add=(
            lambda saga, record: wf.spend_xp(
                saga, _character(record), step, targets(saga, _character(record))
            )
        )
        if spends and step not in TABLE_STEPS
        else None,
        add_label=add_label,
        edit_label="Change its xp",
        delete_label="Take it back",
        hint="Choose a row to see what the xp bought.",
        columns=XP_COLUMNS,
    )


# -- Early Childhood --


def _childhood_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    native = wf.native_entry(character)
    others = cx.spent(character, "childhood") - (native.xp if native else 0)
    return aligned(
        [
            (
                "Native Language",
                f"{escape(native.target)} ({native.xp} xp)" if native else "(not set)",
            ),
            ("Other childhood xp", f"{others} of {cx.childhood_xp(character)}"),
        ]
    )


def _childhood_rows(saga: Saga, record: Record) -> list[Row]:
    """The childhood's spends; the Native Language's row changes the
    language."""
    character = _character(record)
    targets = cx.childhood_targets(character)
    rows = []
    for entry in cx.entries(character, "childhood"):
        if typed_in_table(entry):
            continue
        row = xp_row(saga, character, entry, targets)
        if entry.note == cx.NATIVE:
            row.label = xp_label(character, entry, " (native)")
            row.cells = xp_cells(character, entry, " (native)")
            row.edit = lambda: wf.native_language(character)
        rows.append(row)
    return rows


PANELS[("character", "childhood")] = Panel(
    _childhood_budget,
    lambda saga, record: [
        Action("Native Language", lambda: wf.native_language(_character(record))),
        Action(
            "Use a sample childhood",
            lambda: wf.sample_childhood(saga, _character(record)),
        ),
    ],
    xp_list(
        "childhood",
        lambda saga, c: cx.childhood_targets(c),
        rows=_childhood_rows,
        spends=False,
    ),
)


# -- Pre-adult Life (an animal's) --


def _youth_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    own = animal_forms.language_entry(character)
    others = cx.spent(character, "youth") - (own.xp if own else 0)
    grown = ag.grown(character)
    return aligned(
        [
            (
                "Its Language",
                f"{escape(own.target)} {ag.LANGUAGE_SCORE} ({own.xp} xp), fixed"
                if own
                else "(not set)",
            ),
            ("Pre-adult xp", f"{others} of {ag.YOUTH_XP} (to age {grown})"),
        ]
    )


def youth_targets(character: Character) -> list[str]:
    """What an animal's pre-adult xp may buy: what it may learn, but its
    own Language."""
    return later.later_life_targets(character)


def _youth_rows(saga: Saga, record: Record) -> list[Row]:
    """The pre-adult spends; the animal Language's row can't change."""
    character = _character(record)
    targets = youth_targets(character)
    rows = []
    for entry in cx.entries(character, "youth"):
        row = xp_row(saga, character, entry, targets)
        if entry.note == ag.LANGUAGE_NOTE:
            row.label = xp_label(character, entry, " (its own)")
            row.cells = xp_cells(character, entry, " (its own)")
            row.edit = None
        rows.append(row)
    return rows


def _youth_actions(saga: Saga, record: Record) -> list[Action]:
    character = _character(record)
    actions = [Action("Animal form", lambda: animal_forms.animal_form(saga, character))]
    animal = character.animal
    if (
        animal is not None
        and animal.language
        and animal_forms.language_entry(character) is None
    ):
        actions.append(
            Action(
                f"Set {animal.language} at {ag.LANGUAGE_SCORE}",
                lambda: Act(
                    lambda: animal_forms.set_language(character, animal.language)
                ),
            )
        )
    return actions


PANELS[("character", "youth")] = Panel(
    _youth_budget,
    _youth_actions,
    xp_list("youth", lambda saga, c: youth_targets(c), rows=_youth_rows),
)


# -- Later Life --


def _later_life_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    years = later.bought_years(saga, character)
    ends = cc.later_life_ends(saga, character)
    until = "apprenticeship" if character.type == "magus" else "now"
    budget = later.later_life_budget(saga, character)
    spent = cx.spent(character, "later_life")
    # Name the years the training packages take, or the bought years
    # look short of the age span.
    in_packages = packages.years_used(character)
    apprenticed = later.apprenticed_years(saga, character)
    taken = [
        f"{n} in {what}"
        for n, what in (
            (in_packages, "training packages"),
            (apprenticed, "apprenticeship"),
        )
        if n
    ]
    span = (
        f"{cc.later_life_years(saga, character)} years: {', '.join(taken)}, {years}"
        if taken
        else f"{years}"
    )
    lines = [
        f"Later Life: age {cc.later_life_starts(character)} to "
        f"{ends if ends is not None else '?'} ({until}), "
        f"{span} years at {later.xp_a_year(character)} xp = {budget} xp, "
        f"[b]{spent} spent, {budget - spent} left[/]"
    ]
    for vf_id, rule in access.virtue_xp(character).items():
        own = access.pool_spent(character, vf_id)
        lines.append(f"{escape(access.pool_name(vf_id))}: {rule.xp} xp, {own} spent")
    cap = access.character_ability_cap(character, ag.cap_age(saga, character))
    moved = aging_chart.cap_text(character.creation_conditions.aging_chart_cap)
    lines.append(
        f"Ability cap at this age: {cap} (2 more with an Affinity)"
        + (f"; {moved} for the Grogs Aging Chart" if moved else "")
    )
    if character.animal is not None:
        lines[-1] = (
            f"Ability cap: {cap}, as a person of {ag.cap_age(saga, character)} "
            "(the storyguide's choice for an animal)"
        )
    return "\n".join(lines)


def _later_life_rows(saga: Saga, record: Record) -> list[Row]:
    """Later Life's own spends, then each training package, each Virtue's
    own xp and the free Virtue scores, under headings."""
    character = _character(record)
    rows = xp_rows(saga, character, "later_life", later.later_life_targets(character))
    for taken in packages.taken(character):
        rows.append(
            Row(
                label
                := f"Training package: {escape(taken.name)} ({taken.years} years)",
                heading=True,
                cells=[label],
            )
        )
        for entry in cx.entries(character, "package"):
            if entry.note == taken.note:
                row = xp_row(saga, character, entry, None)
                row.delete = lambda note=taken.note: wf.drop_package(character, note)
                rows.append(row)
    for vf_id in access.virtue_xp(character):
        own = [x for x in cx.entries(character, "virtue") if x.note == vf_id]
        if own:
            heading = f"{escape(access.pool_name(vf_id))} xp"
            rows.append(Row(heading, heading=True, cells=[heading]))
            targets = later.virtue_targets(character, vf_id)
            rows += [xp_row(saga, character, x, targets) for x in own]
    free = cx.entries(character, "free")
    if free:
        rows.append(
            Row("Free Virtue scores", heading=True, cells=["Free Virtue scores"])
        )
        rows += [xp_row(saga, character, x, None) for x in free]
    return rows


def _virtue_xp_action(saga: Saga, character: Character, vf_id: str) -> Action:
    name = access.pool_name(vf_id)
    return Action(
        f"Spend {name} xp",
        lambda: wf.spend_xp(
            saga,
            character,
            "virtue",
            later.virtue_targets(character, vf_id),
            note=vf_id,
            title=f"Spend {name} xp",
        ),
    )


def _later_life_actions(saga: Saga, record: Record) -> list[Action]:
    character = _character(record)
    actions = [
        _virtue_xp_action(saga, character, vf_id)
        for vf_id in access.virtue_xp(character)
    ]
    if later.free_scores_missing(character):
        actions.append(
            Action(
                "Record free Virtue scores", lambda: wf.record_free_scores(character)
            )
        )
    if packages.offered(saga, character):
        actions.append(
            Action("Take a training package", lambda: wf.training_package(character))
        )
    if childhood.vocation_offered(saga, character):
        actions.append(
            Action("Parent's vocation", lambda: wf.parent_vocation(character))
        )
    return actions


PANELS[("character", "later_life")] = Panel(
    _later_life_budget,
    _later_life_actions,
    xp_list(
        "later_life",
        lambda saga, c: later.later_life_targets(c),
        rows=_later_life_rows,
        spends=False,
    ),
)


# -- Tradition Training --


def _training_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    member = ct.tradition(character)
    if member is None:
        return ""
    lines = [
        f"{escape(member.name)}, {'Gifted' if ct.gifted(character) else 'unGifted'}"
    ]
    budget = ct.xp_budget(character)
    if budget:
        used = cx.spent(character, ct.STEP)
        lines.append(
            f"Apprenticeship: {budget} xp for the tradition's Arts and Abilities, "
            f"[b]{used} spent, {budget - used} left[/]"
        )
    levels = ct.level_budget(character)
    if levels:
        lines.append(
            f"Spells or scripts: {levels} levels (kept on the tradition's "
            "chapter for now)"
        )
    if ct.opening(character):
        left = ct.unopened(character)
        lines.append(
            "Opening: "
            + (f"{len(left)} Arts and Abilities to give" if left else "done")
        )
    if member.training.notes:
        lines.append(f"[dim]{escape(member.training.notes)}[/]")
    return "\n".join(lines)


def _training_actions(saga: Saga, record: Record) -> list[Action]:
    character = _character(record)
    actions = []
    if ct.unopened(character):
        actions.append(Action("Open the Arts", lambda: wf.open_tradition(character)))
    return actions


PANELS[("character", ct.STEP)] = Panel(
    _training_budget,
    _training_actions,
    xp_list(ct.STEP, lambda saga, c: ct.targets(c)),
)


# -- Apprenticeship --


def _apprenticeship_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    budget = magus.xp_budget(character, saga)
    spent = cx.spent(character, "apprenticeship")
    learned = magus.levels_spent(character, magus.SPELLS_STEP)
    model = magus.standard_model(saga, character)
    if model is not None:
        left = model.points - spent - learned
        return "\n".join(
            [
                f"Standard apprenticeship (Apprentices p. 14): {model.years} of "
                f"{childhood.MODEL_YEARS} years, {model.xp} xp for Arts and "
                f"Abilities and {model.levels} spell levels; either may buy the "
                "other, 1 for 1",
                f"[b]{spent} xp and {learned} levels spent, {left} left[/]",
            ]
        )
    return (
        f"Apprenticeship: {budget} xp for Arts and Abilities, "
        f"[b]{spent} spent, {budget - spent} left[/]"
    )


def apprenticeship_spell_budget(saga: Saga, character: Character) -> str:
    levels = magus.level_budget(character, saga)
    learned = magus.levels_spent(character, magus.SPELLS_STEP)
    return (
        f"Spells: {levels} levels, {learned} learned "
        "(each at most its Lab Total with aura 3)"
    )


PANELS[("character", "apprenticeship")] = Panel(
    _apprenticeship_budget,
    list=xp_list("apprenticeship", lambda saga, c: magus.targets(c)),
)


# -- Years past Gauntlet and pre-play aging --


AGING_GROUP = "Pre-play Aging"


def _aging_actions(saga: Saga, character: Character) -> list[Action]:
    """The Pre-play Aging section's buttons: the Longevity Ritual, Roll
    pre-play aging (while due), for a grog while Grogs is in play the
    Grogs Aging Chart, and past the first aging age the Aging form."""

    def action(label: str, begin: Start) -> Action:
        return Action(label, begin, group=AGING_GROUP)

    actions = [
        action("Longevity Ritual…", lambda: wf.longevity_ritual(saga, character))
    ]
    if magus.aging_due(saga, character):
        actions.append(
            action(
                "Roll pre-play aging", lambda: wf.roll_pre_play_aging(saga, character)
            )
        )
    if aging_chart.offered(saga, character):
        actions.append(
            action(
                "Use the Grogs Aging Chart",
                lambda: wf.grog_aging_chart(saga, character),
            )
        )
    if (cc.age(saga, character) or 0) > cc.aging_age(character):
        actions.append(
            action("Edit Aging", _description_edit(saga, character, "Aging"))
        )
    return actions


def _aging_hint(saga: Saga, record: Record) -> str:
    """The rolls still to make and the Longevity Ritual in force."""
    character = _character(record)
    due = magus.aging_due(saga, character)
    rolls = f"{plural(due, 'roll')} to make" if due else "No rolls to make"
    bonus = character.aging.longevity_modifier
    if not bonus:
        return f"{rolls} · no Longevity Ritual yet"
    made = aging_rules.ritual_age(character)
    when = "" if made is None else f", made at {made}"
    return f"{rolls} · Longevity Ritual +{bonus}{when}"


def _gauntlet_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    conditions = character.creation_conditions
    years = magus.years_past_gauntlet(saga, character)
    points = magus.gauntlet_points(saga, character)
    spent = magus.gauntlet_spent(character)
    lines = [
        f"Gauntlet at {magus.gauntlet_age(character)}: {years} years past it, "
        f"{magus.POINTS_A_YEAR} points a year",
        f"Lab seasons: {conditions.lab_seasons} (cost "
        f"{magus.lab_season_cost(conditions.lab_seasons)} points)",
        f"Points: {points}, [b]{spent} spent, {points - spent} left[/] (1 xp or 1 "
        "spell level each)",
        f"Working conditions: aura {conditions.aura:+d}, lab quality "
        f"{conditions.lab_quality:+d}, Living Conditions "
        f"{conditions.living_conditions:+d}",
    ]
    return "\n".join(lines)


def _gauntlet_actions(saga: Saga, record: Record) -> list[Action]:
    character = _character(record)
    return [
        Action("Years and conditions", lambda: wf.gauntlet_conditions(character)),
        *_aging_actions(saga, character),
    ]


PANELS[("character", "gauntlet")] = Panel(
    _gauntlet_budget,
    _gauntlet_actions,
    xp_list(
        "gauntlet",
        lambda saga, c: magus.gauntlet_targets(c),
        add_label="Spend points on xp",
    ),
    group_hint=_aging_hint,
    table_title="Experience From These Years",
)


# -- Finishing Touches and the review --


def _finish_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    b = character.background
    rows: list[tuple[str, object]] = [
        (
            "Confidence",
            f"{b.confidence_score}, {plural(b.confidence_points, 'point')}",
        ),
    ]
    if chart := aging_chart.worksheet_text(character):
        rows.append(("Pre-play aging", chart))
    return "\n".join([aligned(rows), "Review:", *review_lines(saga, record)])


def _add_trait(traits: list[Any], section: str) -> Start:
    def start() -> Command:
        add = tf.trait_ops(traits, section).add
        assert add is not None
        return add()

    return start


@dataclass(frozen=True)
class _TraitList:
    """One of Finishing Touches' trait lists: its heading, the character's
    list, and the sheet section whose Add, Edit and Delete it uses."""

    heading: str
    traits: Callable[[Character], list[ScoredTrait]]
    section: str


_PERSONALITY = _TraitList(
    "Personality Traits", lambda c: c.personality_traits, "section-personality-traits"
)
_REPUTATIONS = _TraitList("Reputations", lambda c: c.reputations, "section-reputations")


def _trait_verb(
    traits: list[ScoredTrait],
    section: str,
    trait: ScoredTrait,
    pick: Callable[[SectionOps], Callable[[int], Command] | None],
) -> Start:
    """Edit or Delete (`pick` takes it from the section's ops) on `trait`,
    found again when clicked, since the list may have changed."""

    def start() -> Command:
        act = pick(tf.trait_ops(traits, section))
        assert act is not None
        index = next(i for i, t in enumerate(traits) if t is trait)
        return act(index)

    return start


def _trait_rows(saga: Saga, record: Record) -> list[Row]:
    """The character's Personality Traits, then its Reputations, each under
    a heading (none for an empty list), with the sheet's Edit and Delete."""
    character = _character(record)
    rows: list[Row] = []
    for kind in (_PERSONALITY, _REPUTATIONS):
        traits = kind.traits(character)
        if not traits:
            continue
        rows.append(Row(kind.heading, heading=True, cells=[kind.heading]))
        for index, label in st.trait_rows(traits):
            assert index is not None
            trait = traits[index]
            rows.append(
                Row(
                    label,
                    details=label,
                    edit=_trait_verb(traits, kind.section, trait, lambda o: o.edit),
                    delete=_trait_verb(traits, kind.section, trait, lambda o: o.remove),
                    # The name and score: the label's kind, reach and xp
                    # are the details.
                    cells=[f"{escape(trait.name)}: {trait.score:+d}"],
                )
            )
    return rows


def _add_to(kind: _TraitList, record: Record) -> Start:
    return _add_trait(kind.traits(_character(record)), kind.section)


def _finish_actions(saga: Saga, record: Record) -> list[Action]:
    character = _character(record)
    actions = [
        Action("Add a Reputation", _add_to(_REPUTATIONS, record)),
        Action("Edit Confidence", lambda: cf.character_info_form(saga, character)),
    ]
    if character.type != "magus":
        actions += _aging_actions(saga, character)
    return actions


PANELS[("character", "finish")] = Panel(
    _finish_budget,
    _finish_actions,
    StepList(
        "Name",
        _trait_rows,
        add=lambda saga, record: _add_to(_PERSONALITY, record)(),
        add_label="Add a Personality Trait",
        # Shown only while the list is empty.
        hint="No Personality Traits or Reputations yet: Add a Personality "
        "Trait or Add a Reputation puts the first here.",
        columns=["Name"],
    ),
    group_hint=_aging_hint,
)


# -- Review Interests: the kinds of deed the character takes up --


def _interests_budget(saga: Saga, record: Record) -> str:
    character = _character(record)
    return (
        "In play, the Deeds chapter and A Season's Work offer the actions the "
        "saga's books bring, under the interest each belongs to. An interest "
        "that's off leaves its actions off the sheet. "
        + interests_forms.REMINDER.format("the character")
        + "\nIts Default Interests, the ones that fit it, besides Session & "
        "Reputation:\n"
        + interests_forms.defaults_text(character)
        + "\n"
        + interests_forms.whose_text(character)
        + "\n"
        + interests_forms.interests_text(character)
    )


def _interests_actions(saga: Saga, record: Record) -> list[Action]:
    character = _character(record)
    actions = [
        Action(
            "Edit Interests",
            lambda: interests_forms.interests_form(saga, character, more.LABELS),
        )
    ]
    # Once In Play the interests are the player's: the defaults no longer
    # follow the character.
    if character.in_creation:
        actions.append(
            Action(
                "Restore the defaults",
                lambda: interests_forms.restore_defaults(character),
            )
        )
    return actions


PANELS[("character", "interests")] = Panel(_interests_budget, _interests_actions)


def _covenant_interests_budget(saga: Saga, record: Record) -> str:
    return (
        "A covenant's sheet can leave out what it will never take up: its "
        "Manors chapter, for one that holds no land, or its Ships, for one "
        "that will never put to sea. "
        + interests_forms.REMINDER.format("the covenant")
        + "\n"
        + interests_forms.covenant_interests_text(_covenant(record))
    )


def _covenant_interests_actions(saga: Saga, record: Record) -> list[Action]:
    covenant = _covenant(record)
    return [
        Action(
            "Edit Interests",
            lambda: interests_forms.covenant_interests_form(
                saga, covenant, more.LABELS
            ),
        )
    ]


PANELS[("covenant", "interests")] = Panel(
    _covenant_interests_budget, _covenant_interests_actions
)


# -- Equipment: what the character carries (DE p. 44, step 11) --


def _equipment_budget(saga: Saga, record: Record) -> str:
    return (
        "What the character starts with: weapons, armor and the tools of "
        "their trade. It is kept in their Inventory chapter, where it can "
        "be changed in play."
    )


def _equipment_ops(saga: Saga, record: Record) -> SectionOps:
    return cf.inventory_ops(
        _character(record),
        sourcebooks.content_books(saga),
        bruises=harm.bruising(saga),
    )


def _equipment_verb(saga: Saga, record: Record, index: int, verb: str) -> Start:
    def start() -> Command:
        ops = _equipment_ops(saga, record)
        act = ops.edit if verb == "edit" else ops.remove
        assert act is not None
        return act(index)

    return start


def _equipment_rows(saga: Saga, record: Record) -> list[Row]:
    return [
        Row(
            label,
            cells=[label],
            edit=_equipment_verb(saga, record, i, "edit"),
            delete=_equipment_verb(saga, record, i, "delete"),
        )
        for i, label in enumerate(_equipment_ops(saga, record).rows())
    ]


def _add_equipment(saga: Saga, record: Record) -> Command:
    add = _equipment_ops(saga, record).add
    assert add is not None
    return add()


PANELS[("character", "equipment")] = Panel(
    _equipment_budget,
    list=StepList(
        "Item",
        _equipment_rows,
        add=_add_equipment,
        add_label="Add an item",
        anchor=cf.INVENTORY_ADD,
        hint="Choose an item to edit or delete it.",
        columns=["Item"],
    ),
)


# -- a covenant's Baseline: Power Level, Build Points, season, aura, income --


def _situation_name(covenant: Covenant) -> str:
    """The Covenant Situation its Boons and Hooks came from, if any."""
    used = cov_rules.situation_in_use(covenant)
    if used is None:
        return "(none)"
    found = next(
        (s for s in catalog.load_covenant_situation_catalog() if s.id == used[0]),
        None,
    )
    return escape(found.name) if found is not None else escape(used[0])


def _power_budget(saga: Saga, record: Record) -> str:
    covenant = _covenant(record)
    power = cov.POWER_BY_NAME.get(covenant.power_level)
    founded = covenant.year_founded
    boons = catalog.load_covenant_boon_hook_catalog_by_id()
    aura = realms.covenant_effective_aura(covenant, boons)
    rows: list[tuple[str, object]] = [
        ("Power Level", covenant.power_level or "(not chosen)"),
        (
            "Year Founded",
            f"{founded} ({saga.current_year - founded} years ago)"
            if founded is not None
            else "(not set)",
        ),
        ("Season", covenant.covenant_season),
        ("Situation", _situation_name(covenant)),
        (
            "Base covenant",
            base.name
            if (base := base_covenants.BASE_BY_KEY.get(covenant.base_covenant))
            else "(none)",
        ),
        ("Aura", f"{escape(covenant.aura_realm)} {aura}"),
    ]
    if power is not None:
        top = f"{power.most}" if power.most is not None else "no top"
        cap = power.max_level if power.max_level is not None else "none"
        budget = covenant.build_points_budget
        rows += [
            ("Range", f"{power.least} to {top} Build Points"),
            (
                "Build Points (storyguide)",
                budget if budget is not None else "(not set)",
            ),
            ("Highest text or effect level", cap),
            ("Magi without a laboratory", covenant.magi_without_lab),
        ]
    baseline = (
        "Free for every covenant: aura 3, one Typical source of income (or "
        "two Lesser), a standard laboratory per magus, about a grog and two "
        "covenfolk per magus."
    )
    return f"{aligned(rows)}\n{baseline}"


#: The income list's columns.
INCOME_NAME = 40
INCOME_HEADER = f"  {'Source of income':<{INCOME_NAME}}{'Type':<11}{'Pounds':>7}"
INCOME_COLUMNS = ["Source of income", "Type", "Pounds", "Hooks"]


def _income_pounds(source: IncomeSource) -> int:
    return (
        source.income
        if source.income is not None
        else INCOME_TYPE_DEFAULTS[source.type]
    )


def _remove_income(covenant: Covenant, source: IncomeSource) -> Start:
    sources = covenant.economics.income_sources

    def start() -> Command:
        return Confirm(
            f"Delete {escape(source.name or 'this source of income')}?",
            lambda: sources.remove(source),
        )

    return start


def _income_rows(saga: Saga, record: Record) -> list[Row]:
    """The covenant's sources of income: Edit changes one, Delete deletes
    it."""
    covenant = _covenant(record)
    rows = []
    for source in covenant.economics.income_sources:
        flags = [
            name
            for name, on in (
                ("Contested", source.contested),
                ("Dwindling", source.dwindling),
            )
            if on
        ]
        details = [
            f"[b]{escape(source.name or '(unnamed)')}[/]",
            f"[b]Type:[/] {source.type}    [b]Pounds a year:[/] {_income_pounds(source)}",
        ]
        if flags:
            details.append(f"[b]Hooks:[/] {', '.join(flags)}")
        if source.description:
            details += ["", escape(source.description)]
        rows.append(
            Row(
                f"{pad(source.name or '(unnamed)', INCOME_NAME)}{source.type:<11}"
                f"{_income_pounds(source):>7}"
                + (f"  [dim]{', '.join(flags)}[/]" if flags else ""),
                "\n".join(details),
                edit=lambda s=source: covf.income_form(covenant, s),
                delete=_remove_income(covenant, source),
                cells=[
                    escape(source.name or "(unnamed)"),
                    source.type,
                    str(_income_pounds(source)),
                    f"[dim]{', '.join(flags)}[/]" if flags else "",
                ],
            )
        )
    return rows


def _power_actions(saga: Saga, record: Record) -> list[Action]:
    covenant = _covenant(record)
    return [
        Action("Choose Power Level", lambda: wf.power_level(covenant)),
        Action(
            "Edit covenant (season, aura)", lambda: covf.covenant_form(saga, covenant)
        ),
        Action(
            "Set starting income",
            lambda: wf.starting_income(saga, covenant),
            wf.STARTING_INCOME,
        ),
        Action(
            "Use a Covenant Situation", lambda: wf.covenant_situation(saga, covenant)
        ),
        Action(
            "Use a base covenant",
            lambda: wf.base_covenant(saga, covenant),
            wf.BASE_COVENANT,
        ),
    ]


PANELS[("covenant", "power")] = Panel(
    _power_budget,
    _power_actions,
    StepList(
        INCOME_HEADER,
        _income_rows,
        add=lambda saga, record: covf.income_form(_covenant(record), None),
        add_label="Add a source of income",
        delete_label="Delete",
        hint="Its sources of income: Set starting income makes them by the rules.",
        columns=INCOME_COLUMNS,
    ),
)


# -- a covenant's Resources: what the Build Points bought --


#: The Resources list's columns.
BP_NAME = 56
BP_HEADER = f"  {'What':<{BP_NAME}}{'Points':>7}"
BP_COLUMNS = ["What", "Points", "Note"]


def _bp_label(text: str, points: object, note: str = "") -> str:
    tail = f"  [dim]{escape(note)}[/]" if note else ""
    return f"{pad(text, BP_NAME)}{points!s:>7}{tail}"


def _bp_row(text: str, points: object, note: str = "", **verbs: Any) -> Row:
    """A Resources row: what was bought, its Build Points and a note."""
    return Row(
        _bp_label(text, points, note),
        cells=[escape(text), str(points), f"[dim]{escape(note)}[/]" if note else ""],
        **verbs,
    )


def tally(saga: Saga, covenant: Covenant) -> str:
    """Build Points by category, with how many things each bought."""
    found = cov.costs(saga, covenant)
    totals = cov.category_totals(found)
    rows = []
    for category in cov.CATEGORIES:
        lines = [c for c in found if c.category == category]
        if not lines:
            continue
        count = len({id(c.item) for c in lines if c.item is not None}) or len(lines)
        rows.append(f"  {category:<20}{totals.get(category, 0):>7}{count:>6}")
    if not rows:
        return (
            "  (nothing bought yet: Buy something adds a book, vis, an enchanted "
            "item or a specialist)"
        )
    return "\n".join([f"  {'Category':<20}{'Points':>7}{'Items':>6}", *rows])


def _build_points_budget(saga: Saga, record: Record) -> str:
    covenant = _covenant(record)
    spent = cov.spent(saga, covenant)
    budget = covenant.build_points_budget
    if budget is None:
        head = f"Build Points spent: {spent} (set the budget on the Baseline step)"
    else:
        head = f"Build Points: {budget}, [b]{spent} spent, {budget - spent} left[/]"
    lines = [head]
    base = base_covenants.BASE_BY_KEY.get(covenant.base_covenant)
    if base is not None:
        lines.append(f"From the {base.name}:")
        lines += [
            f"  {a.what}: {a.chosen} of {a.levels} levels chosen"
            for a in base_covenants.allowances(saga, covenant)
        ]
        books, vis = base_covenants.placeholders(saga, covenant)
        if books or vis:
            lines.append(
                f"  Placeholders to fill in: {len(books)} book(s), {len(vis)} vis "
                "(Edit on the row)"
            )
    return "\n".join(lines) + f"\n\n{tally(saga, covenant)}"


def _possession_entry(
    saga: Saga, covenant: Covenant, possession: Possession
) -> pos.PossessionEntry | None:
    return next(
        (
            e
            for e in pos.entries_for_kind(
                saga,
                covenant,
                possession.kind,
                catalog.load_lab_virtue_flaw_catalog_by_id(),
            )
            if e.record is possession
        ),
        None,
    )


def _inhabitant_entry(
    saga: Saga, covenant: Covenant, person: Inhabitant
) -> covenfolk.InhabitantEntry | None:
    return next(
        (
            e
            for e in covenfolk.entries_for_kind(saga, covenant, person.kind)
            if e.record is person
        ),
        None,
    )


def _book_ops(saga: Saga, covenant: Covenant, book: Book) -> tuple[Start, Start]:
    owner = bk.owner_value("covenant", covenant.id)
    return (
        lambda: library_forms.book_form(saga, book, owner),
        lambda: library_forms.delete_book(saga, book),
    )


def _device_ops(saga: Saga, device: EnchantedDevice) -> tuple[Start, Start]:
    def replaced(edited: EnchantedDevice) -> None:
        devices = saga.enchanted_devices
        devices[devices.index(device)] = edited

    return (
        lambda: device_forms.device_form(saga, device, replaced),
        lambda: Confirm(
            device_forms.remove_question(device, None),
            lambda: device_forms.remove_target(saga, device, None),
        ),
    )


def _resource_ops(
    saga: Saga, covenant: Covenant, item: Any
) -> tuple[Start | None, Start | None]:
    """What Edit and Delete do to a priced record, by its type: the sheet's
    own form and delete for it. A laboratory is set up on its own
    worksheet."""
    if isinstance(item, Book):
        return _book_ops(saga, covenant, item)
    if isinstance(item, Possession):
        entry = _possession_entry(saga, covenant, item)
        if entry is None:
            return None, None
        return (
            lambda: posf.covenant_possession_form(saga, covenant, item.kind, entry),
            lambda: posf.remove_possession(saga, covenant, item.kind, entry),
        )
    if isinstance(item, EnchantedDevice):
        return _device_ops(saga, item)
    if isinstance(item, Inhabitant):
        person = _inhabitant_entry(saga, covenant, item)
        if person is None:
            return None, None
        return (
            lambda: inhf.inhabitant_form(covenant, item.kind, person),
            lambda: inhf.remove_inhabitant(covenant, item.kind, person),
        )
    return None, None


def _cost_details(saga: Saga, cost: cov.Cost) -> str:
    item = cost.item
    if isinstance(item, Book):
        return bk.detail_text(saga, item)
    tail = (
        "Set it up on the laboratory's own worksheet."
        if isinstance(item, Laboratory)
        else "Edit changes it, Delete deletes it."
        if item is not None
        else "Bought as a pool of levels: each text is listed below it, where "
        "Edit changes it and Delete deletes it."
        if cost.category in cov.POOL_CATEGORIES
        else "Worked out from what the covenant has."
    )
    category = f" ({escape(cost.category)})" if cost.category else ""
    return (
        f"[b]{escape(cost.label)}[/]\n{cost.points} Build Points{category}\n\n"
        f"[dim]{tail}[/]"
    )


def _book_label(book: Book) -> str:
    name = book.name or "(untitled)"
    return name if name.startswith(book.type) else f"{book.type}: {name}"


def _pooled_text_row(saga: Saga, covenant: Covenant, book: Book) -> Row:
    """A Lab Text or Casting Tablet, under its pool's row: it has no Build
    Points of its own (the pool has them), but Edit and Delete act on
    it."""
    level = book_rules.level_of(book, saga)
    note = f"level {level}" if level else "set its level"
    edit, delete = _book_ops(saga, covenant, book)
    return _bp_row(
        f"  {_book_label(book)}",
        "",
        note,
        details=bk.detail_text(saga, book),
        edit=edit,
        delete=delete,
    )


def _build_points_rows(saga: Saga, record: Record) -> list[Row]:
    """Everything the Build Points bought, under its category, each with
    its points; a book with no level or Quality yet shows 0. Edit and
    Delete act on the record a row prices. Lab Texts and Casting Tablets
    are priced as a pool, so each text gets its own row under the pool's."""
    covenant = _covenant(record)
    found = cov.costs(saga, covenant)
    priced = {id(c.item) for c in found if c.item is not None}
    library = book_rules.books_owned_by(saga, "covenant", covenant.id)
    unpriced = [b for b in library if id(b) not in priced and not bk.pooled(b.type)]
    rows: list[Row] = []
    for category in (*cov.CATEGORIES, ""):
        lines = [c for c in found if c.category == category]
        texts = [b for b in library if cov.POOL_CATEGORIES.get(b.type) == category]
        if not lines and not texts:
            continue
        rows.append(Row(category or "Other", heading=True, cells=[category or "Other"]))
        for cost in lines:
            edit, delete = _resource_ops(saga, covenant, cost.item)
            rows.append(
                _bp_row(
                    cost.label,
                    cost.points,
                    details=_cost_details(saga, cost),
                    edit=edit,
                    delete=delete,
                )
            )
        rows += [_pooled_text_row(saga, covenant, book) for book in texts]
    if unpriced:
        rows.append(Row("Not priced yet", heading=True, cells=["Not priced yet"]))
        for book in unpriced:
            edit, delete = _book_ops(saga, covenant, book)
            rows.append(
                _bp_row(
                    _book_label(book),
                    0,
                    "set its level or Quality",
                    details=bk.detail_text(saga, book),
                    edit=edit,
                    delete=delete,
                )
            )
    return rows


SAGA_BOOK = "A book from the saga's books"


def resource_adds(saga: Saga, covenant: Covenant) -> list[tuple[str, Start]]:
    """What Build Points buy on the Resources step: (label, its first
    step); the saga's own books only while there are any."""
    owner = bk.owner_value("covenant", covenant.id)
    adds: list[tuple[str, Start]] = []
    if bk.unassigned_books(saga):
        adds.append((SAGA_BOOK, lambda: wf.saga_book(saga, covenant)))
    adds += [
        ("A new book", lambda: library_forms.book_form(saga, None, owner)),
        (
            "A vis source",
            lambda: posf.covenant_possession_form(saga, covenant, "vis_source", None),
        ),
        (
            "A vis stock",
            lambda: posf.covenant_possession_form(saga, covenant, "vis_store", None),
        ),
        (
            "An enchanted item",
            lambda: device_forms.device_form(
                saga,
                None,
                saga.enchanted_devices.append,
                holder=f"covenant:{covenant.id}",
            ),
        ),
        (
            "A specialist, craftsperson, teacher or guard",
            lambda: wf.buy_specialist(saga, covenant),
        ),
    ]
    return adds


#: The anchor of Resources' Buy something and of the menu it asks.
BUY_SOMETHING = "buy_something"


def _buy_something(saga: Saga, record: Record) -> Choose:
    """Add on Resources: what to buy, then its form."""
    covenant = _covenant(record)
    return Choose(
        "Buy with Build Points",
        lambda: [
            Choice(escape(label), start)
            for label, start in resource_adds(saga, covenant)
        ],
        lambda start: start(),
        kind=PickerKind.MENU,
        anchor=BUY_SOMETHING,
    )


PANELS[("covenant", "build_points")] = Panel(
    _build_points_budget,
    list=StepList(
        BP_HEADER,
        _build_points_rows,
        add=_buy_something,
        add_label="Buy something",
        delete_label="Delete",
        hint="Choose a row to see what it is and what it costs.",
        columns=BP_COLUMNS,
        anchor=BUY_SOMETHING,
    ),
)


# -- a covenant's Boons & Hooks --


def _boons_hooks_budget(saga: Saga, record: Record) -> str:
    covenant = _covenant(record)
    boons_catalog = catalog.load_covenant_boon_hook_catalog_by_id()
    boons = covenant_boon_points(covenant, boons_catalog)
    hooks = covenant_hook_points(covenant, boons_catalog)
    return aligned([("Boon points", f"{boons:g}"), ("Hook points", f"{hooks:g}")])


#: The Boons and Hooks list's columns.
BH_NAME = 56
BH_HEADER = f"  {'Boon or Hook':<{BH_NAME}}{'Points':>7}"
BH_COLUMNS = ["Boon or Hook", "Points", "Note"]


def _boons_hooks_rows(saga: Saga, record: Record) -> list[Row]:
    """The covenant's Boons, then its Hooks, each with its points and
    rules; a Resource Hook not yet tied to its source says so. Edit
    changes one (a Resource Hook also names its source), Delete removes
    it."""
    covenant = _covenant(record)
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    rows: list[Row] = []
    for kind, heading in (("Boon", "Boons"), ("Hook", "Hooks")):
        found = [
            (index, bh, by_id[bh.vf_id])
            for index, bh in enumerate(covenant.boons_hooks)
            if bh.vf_id in by_id and by_id[bh.vf_id].type == kind
        ]
        if not found:
            continue
        rows.append(Row(heading, heading=True, cells=[heading]))
        for index, bh, definition in found:
            points = boon_hook_points(bh, definition)
            name = catalog.describe_boon_hook(bh, by_id)
            label = f"{pad(name, BH_NAME)}{points:>7g}"
            note = ""
            # The worksheet offers no Read in full: the whole text.
            details = boon_hook_info_text(covenant, index, None)
            if bh.vf_id in cov_rules.RESOURCE_HOOKS:
                source = cov_rules.linked_source(covenant, bh)
                if source is None:
                    note = "[$text-warning]needs its source[/]"
                    label += f"  {note}"
                    about = (
                        "(not yet: Edit names it, once the vis or income source exists)"
                    )
                else:
                    about = escape(source.name or "unnamed")
                details = f"[b]About:[/] {about}\n{details}"
            rows.append(
                Row(
                    label,
                    details,
                    edit=lambda i=index: covf.edit_boon_hook(covenant, i),
                    delete=lambda i=index: covf.remove_boon_hook(covenant, i),
                    cells=[escape(name), f"{points:g}", note],
                )
            )
    return rows


PANELS[("covenant", "boons_hooks")] = Panel(
    _boons_hooks_budget,
    lambda saga, record: [
        Action(
            "Add a Hook", lambda: covf.add_boon_hook(saga, _covenant(record), "Hook")
        )
    ],
    StepList(
        BH_HEADER,
        _boons_hooks_rows,
        add=lambda saga, record: covf.add_boon_hook(saga, _covenant(record), "Boon"),
        add_label="Add a Boon",
        delete_label="Remove",
        hint="Choose a Boon or Hook to read its rules.",
        columns=BH_COLUMNS,
    ),
)


def _review_budget(saga: Saga, record: Record) -> str:
    lines = ["Review:", *review_lines(saga, record)]
    if isinstance(record, Covenant):
        lines += ["", "Build Points:", tally(saga, record)]
        lines += ["", f"[dim]{escape(cov.baseline_covenfolk_note(saga, record))}[/]"]
    return "\n".join(lines)


#: The rows Add the baseline's people adds to the Covenfolk chapter.
BASELINE_GROGS = "Grogs (the baseline's)"
BASELINE_COVENFOLK = "Servants and craftsmen (the baseline's)"


def _add_baseline_people(saga: Saga, record: Record) -> Command:
    covenant = _covenant(record)
    magi = cov.magi_count(saga, covenant)
    if not magi:
        return Refuse(
            "Add the baseline's people",
            "The baseline gives about one grog and two covenfolk per magus: "
            "put the magi in the covenant first.",
        )
    names = {i.name for i in covenant.inhabitants}
    if BASELINE_GROGS in names or BASELINE_COVENFOLK in names:
        return Refuse(
            "Add the baseline's people",
            "They are already in the Covenfolk chapter; change their numbers there.",
        )

    def apply() -> list[str]:
        ids = [i.id for i in covenant.inhabitants]
        baseline: tuple[tuple[InhabitantKind, str, int], ...] = (
            ("turb", BASELINE_GROGS, magi),
            ("inhabitant", BASELINE_COVENFOLK, 2 * magi),
        )
        for kind, name, count in baseline:
            new_id = storage.generate_unique_id(name, ids)
            ids.append(new_id)
            covenant.inhabitants.append(
                Inhabitant(id=new_id, kind=kind, name=name, quantity=count)
            )
        return [
            f"{magi} grog(s) and {2 * magi} other covenfolk added to the "
            "Covenfolk chapter, free of Build Points (DE p. 179)."
        ]

    return Confirm(
        f"Add {magi} grog(s) and {2 * magi} other covenfolk, the baseline's, "
        "to the Covenfolk chapter?",
        apply,
        yes_label="Add",
        title="Add the baseline's people",
    )


PANELS[("covenant", "finish")] = Panel(
    _review_budget,
    lambda saga, record: [
        Action("Add the baseline's people", lambda: _add_baseline_people(saga, record))
    ],
)


# -- a New Laboratory --


def _setup_budget(saga: Saga, record: Record) -> str:
    lab = _laboratory(record)
    owner = saga.character(lab.owner_id)
    c = lab.characteristics
    rows: list[tuple[str, object]] = [
        ("Owner (builder)", escape(owner.name) if owner else "(none)"),
        ("Size", f"{c.size:+d}"),
        ("Refinement", f"{c.refinement:+d}"),
        ("Starting laboratory", "yes" if lab.starting else "no"),
    ]
    if lab.starting:
        rows.append(("Build Points", cov.lab_points(lab)))
    if lab.item_benefits:
        rows.append(
            (
                "Magic items",
                "; ".join(
                    escape(
                        f"{lab_rules.item_name(saga, b)} ({lab_rules.item_gives(lab, b)})"
                    )
                    for b in lab.item_benefits
                ),
            )
        )
    return aligned(rows)


def toggle_starting(lab: Laboratory) -> Act:
    """Whether the lab is one of its covenant's starting labs (paid for
    from the covenant's Build Points)."""

    def apply() -> None:
        lab.starting = not lab.starting

    return Act(apply)


def _setup_actions(saga: Saga, record: Record) -> list[Action]:
    lab = _laboratory(record)
    return [
        Action("Edit identity (owner)", lambda: labf.identity_form(saga, lab)),
        Action("Edit Characteristics", lambda: labf.characteristics_form(lab)),
        Action("Starting lab: yes/no", lambda: toggle_starting(lab)),
        Action(
            "Install a magic item",
            lambda: item_forms.install(saga, lab),
            item_forms.INSTALL,
        ),
    ]


def _lab_virtue_rows(saga: Saga, record: Record) -> list[Row]:
    """The laboratory's Virtues, then its Flaws, each with its rules;
    Delete removes one."""
    lab = _laboratory(record)
    by_id = catalog.load_lab_virtue_flaw_catalog_by_id()
    rows: list[Row] = []
    for side, heading in (("Virtue", "Virtues"), ("Flaw", "Flaws")):
        taken = [
            (index, instance, definition)
            for index, instance in enumerate(lab.virtues_flaws)
            if (definition := by_id.get(instance.vf_id)) is not None
            and definition.type == side
        ]
        if not taken:
            continue
        rows.append(Row(heading, heading=True, cells=[heading]))
        for index, instance, definition in taken:
            name = catalog.describe_virtue_flaw(instance, by_id)
            rows.append(
                Row(
                    f"{pad(name, VF_NAME)}"
                    f"{definition.tier:<{VF_TIER}}{escape(definition.category)}",
                    lab_rules.vf_info_text(lab, index, saga),
                    delete=_remove_virtue_flaw(saga, lab, instance),
                    cells=[escape(name), definition.tier, escape(definition.category)],
                )
            )
    return rows


PANELS[("laboratory", "setup")] = Panel(
    _setup_budget,
    _setup_actions,
    StepList(
        VF_HEADER,
        _lab_virtue_rows,
        columns=VF_COLUMNS,
        add=lambda saga, record: _add_virtue_flaw(saga, record, None),
        add_label="Add a Virtue or Flaw",
        edit_label=None,
        delete_label="Remove",
        hint="Choose a Virtue or Flaw to read its rules.",
    ),
)
PANELS[("laboratory", "finish")] = Panel(_review_budget)
