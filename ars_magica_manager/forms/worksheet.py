"""The Creation Worksheet's own steps, independent of how they are drawn:
spending a creation step's xp, the Native Language, sample childhoods and
training packages, spells learned at creation, the years past Gauntlet,
a new covenant's Power Level, starting income, Situation, base covenant
and what its Build Points buy, and moving a record to In Play. Each is a
command (commands.py) the worksheet's buttons and rows start; the
worksheet's panels (worksheet.py) say which."""

from __future__ import annotations

import copy
import dataclasses
import random
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from .. import aging_chart, catalog, creation, sourcebooks, table_rolls, traditions
from .. import books as bk
from .. import covenant_templates as templates
from .. import covenants as cov_rules
from .. import inhabitants as inh
from .. import sheet_text as st
from ..arts import ART_DESCRIPTIONS, ARTS
from ..catalog_filters import KIND, WITHIN_LAB
from ..commands import (
    SPELL_SEARCH_HINT,
    Act,
    Choice,
    Choose,
    Command,
    Confirm,
    Form,
    Picked,
    PickerKind,
    Refuse,
    Then,
    not_offered,
    notes,
)
from ..form_spec import DialogField, pairs
from ..markup import BULLET, PROBLEM_GLYPH, TODO_GLYPH, escape, plural, todo
from ..models import (
    BOOK_TYPE_PLURALS,
    CRAFT_FIELDS,
    INCOME_TYPE_DEFAULTS,
    Ability,
    AbilityDef,
    Book,
    Character,
    Covenant,
    CovenantSituationDef,
    CreationConditions,
    CreationXp,
    IncomeSource,
    InhabitantKind,
    Laboratory,
    Saga,
    TraditionDef,
    VirtueFlawDef,
    VirtueFlawInstance,
    new_instance_id,
)
from ..rules import aging as aging_rules
from ..rules import base_covenants, grog_aging, lab, lab_seasons, library
from ..rules import creation as rules
from ..rules import creation_access as access
from ..rules import creation_character as cc
from ..rules import creation_characteristics as cch
from ..rules import creation_covenant as cov
from ..rules import creation_equipment as equipment
from ..rules import creation_later as later
from ..rules import creation_magus as magus
from ..rules import creation_packages as packages
from ..rules import creation_tradition as ct
from ..rules import creation_virtues as cv
from ..rules import creation_xp as cx
from ..rules import xp as xp_rules
from ..rules.grog_aging import Kind
from . import creation as creation_forms
from . import leave_tradition, season_dice
from . import spell as spell_forms
from . import virtue as virtue_forms
from .character import drop_old_ritual
from .familiar import ability_choices, parameter_fields

Record = Character | Covenant | Laboratory

#: How each creation check stands: its glyph and the palette colour it is
#: drawn in, which the desktop's rail draws as a step's one marker.
MARK_GLYPHS: dict[rules.StepStatus, tuple[str, str]] = {
    "pass": ("✔", "text-success"),
    "warn": (PROBLEM_GLYPH, "text-error"),
    "advice": (TODO_GLYPH, "text-warning"),
    # A must with nothing entered for it yet: as plain as a step with no
    # checks, since nothing is wrong there yet.
    "todo": ("○", "dim"),
    "none": ("○", "dim"),
}

#: How each creation check stands, as a mark (markup: "dim" is a style of
#: its own, the rest palette colours).
MARKS: dict[rules.StepStatus, str] = {
    status: f"[{colour if colour == 'dim' else '$' + colour}]{glyph}[/]"
    for status, (glyph, colour) in MARK_GLYPHS.items()
}


# -- spending a step's xp --


def family_prefix(name: str) -> str:
    """ "Area Lore: " for "Area Lore: {region}"; "" for a plain name."""
    return name.split("{", 1)[0] if "{" in name else ""


#: How much of an Ability's or Art's description the spend form shows.
_SPEND_DESCRIPTION_CHARS = 240


def spend_live(
    saga: Saga,
    character: Character,
    name: str,
    xp: int | None,
    replacing: CreationXp | None,
) -> str:
    """The spend form's live lines for `xp` pool xp on `name`: what it
    gains (half again with an Affinity), the score that buys and the pool
    xp the next score needs, a cap warning, and what the Ability or Art
    is."""
    if not name:
        return "[dim]Choose an Ability or Art.[/]"
    lines = []
    if xp is not None and xp >= 0:
        gained, total = creation.spend_preview(character, name, xp, replacing)
        multiplier = access.xp_multiplier(character, name)
        affinity = " (Affinity x1.5)" if multiplier > 1 else ""
        lines.append(f"{escape(name)}: gains {gained} xp{affinity}")
        is_art = name in ARTS
        factor = xp_rules.ART_FACTOR if is_art else access.ability_factor(name)
        progress = xp_rules.progress(total, factor)
        more = access.xp_giving(progress.next_total - total, multiplier)
        lines.append(f"{st.live_score(total, factor)} ({more} more pool xp)")
        cap = (
            None
            if is_art
            else access.ability_cap_for(character, cc.age(saga, character), name)
        )
        if cap is not None and progress.score > cap:
            lines.append(f"[$text-error]Over the creation cap of {cap}[/]")
    if name in ARTS:
        description = ART_DESCRIPTIONS.get(name, "")
    else:
        definition = st.ability_definition(name)
        description = definition.description if definition else ""
    if description:
        if len(description) > _SPEND_DESCRIPTION_CHARS:
            description = description[: _SPEND_DESCRIPTION_CHARS - 1].rstrip() + "…"
        lines.append(f"[dim]{escape(description)}[/]")
    return "\n".join(lines)


def creation_xp_fields(
    targets: Sequence[str],
    existing: tuple[str, int] | None = None,
    *,
    xp_label: str = "Pool xp",
    character: Character | None = None,
) -> list[DialogField]:
    """xp spent at a creation step: an Ability or Art from `targets` (a
    family, "Area Lore: {region}", asks for its detail), how much pool xp,
    and an Ability's Specialty."""
    families = [t for t in targets if "{" in t]
    target, detail = None, ""
    if existing is not None:
        name = existing[0]
        family = next((f for f in families if name.startswith(family_prefix(f))), None)
        if name in targets:
            target = name
        elif family is not None:
            target, detail = family, name.removeprefix(family_prefix(family))
        else:
            target = name
    options = [(t.replace("{", "(").replace("}", ")"), t) for t in targets]
    if existing is not None and target not in targets:
        options.append((existing[0], existing[0]))
    return [
        DialogField(
            "target",
            "Ability or Art",
            "select",
            target,
            options=options,
            required=True,
            allow_blank=True,
            placeholder="(choose one)",
        ),
        DialogField(
            "detail",
            "Which one",
            "text",
            detail,
            placeholder="e.g. the region, language or craft",
            show_if=lambda values: bool(family_prefix(values["target"] or "")),
        ),
        DialogField("xp", xp_label, "int", existing[1] if existing else 5),
        specialty_field(
            character,
            existing[0] if existing else "",
            show_if=lambda values: (
                character is not None
                and bool(values["target"])
                and values["target"] not in ARTS
            ),
        ),
    ]


def specialty_field(
    character: Character | None,
    ability: str,
    *,
    placeholder: str = "(optional) e.g. Swords",
    show_if: Callable[[dict[str, Any]], bool] | None = None,
) -> DialogField:
    """The Specialty box of a creation xp form, filled from `ability`'s
    Specialty on `character`."""
    found = (
        next((a for a in character.abilities if a.name == ability), None)
        if character is not None and ability
        else None
    )
    return DialogField(
        "specialty",
        "Specialty",
        "text",
        (found.specialty or "") if found is not None else "",
        placeholder=placeholder,
        show_if=show_if,
    )


def typed_specialty(values: dict[str, Any]) -> str:
    """What specialty_field's box holds ("" when empty or hidden)."""
    return (values.get("specialty") or "").strip()


def move_specialty(character: Character, old: str, new: str, specialty: str) -> None:
    """Give `new` the Specialty the form shows, once xp moved there from
    `old`; `old`, if no xp is left in it, goes (its Specialty with it)."""
    creation.set_specialty(character, new, specialty)
    if new != old:
        creation.drop_if_unlearned(character, old)


def creation_xp_target(values: dict[str, Any]) -> str:
    """The Ability or Art the form names, a family's detail filled in."""
    chosen = values["target"] or ""
    prefix = family_prefix(chosen)
    return prefix + (values.get("detail") or "").strip() if prefix else chosen


def creation_xp_problem(values: dict[str, Any]) -> str | None:
    prefix = family_prefix(values["target"] or "")
    if prefix and not (values.get("detail") or "").strip():
        return f"Say which {prefix.rstrip(': ')}."
    if values["xp"] < 1:
        return "xp must be at least 1."
    return None


def creation_xp_form(
    saga: Saga,
    character: Character,
    title: str,
    targets: Sequence[str],
    apply: Callable[[str, int, str], Any],
    *,
    existing: CreationXp | None = None,
) -> Form:
    """Spend (or, given `existing`, change) a step's pool xp; `apply` gets
    (the Ability or Art, the xp, the Specialty or "")."""
    current = (existing.target, existing.xp) if existing is not None else None
    return Form(
        title,
        lambda: creation_xp_fields(targets, current, character=character),
        lambda values: apply(
            creation_xp_target(values), values["xp"], typed_specialty(values)
        ),
        validate=creation_xp_problem,
        live=lambda values: spend_live(
            saga, character, creation_xp_target(values), values["xp"], existing
        ),
        save_label="Spend" if existing is None else "Save",
    )


def spend_xp(
    saga: Saga,
    character: Character,
    step: str,
    targets: Sequence[str],
    *,
    note: str = "",
    title: str = "Spend xp",
) -> Form:
    """Spend some of `step`'s pool xp on an Ability or Art (and give an
    Ability its Specialty)."""

    def apply(target: str, xp: int, specialty: str) -> None:
        creation.spend_creation_xp(character, CreationXp(step, target, xp, note))
        creation.set_specialty(character, target, specialty)

    return creation_xp_form(saga, character, title, targets, apply)


def change_xp(
    saga: Saga, character: Character, entry: CreationXp, targets: Sequence[str]
) -> Form:
    """Change what `entry` spent its pool xp on, or how much (the xp it
    gained comes off first, so an Affinity's half again is undone
    exactly)."""

    def apply(target: str, xp: int, specialty: str) -> None:
        old = entry.target
        creation.change_creation_xp(character, entry, target, xp)
        move_specialty(character, old, target, specialty)

    return creation_xp_form(
        saga, character, "Change xp", targets, apply, existing=entry
    )


def refund_xp(character: Character, entry: CreationXp) -> Confirm:
    """Take `entry`'s pool xp back: the xp it gained comes off its Ability
    or Art."""
    gained = creation.gained_xp(entry)
    also = f" ({gained} xp comes off it)" if gained != entry.xp else ""
    return Confirm(
        f"Take back the {entry.xp} xp spent on {escape(entry.target)}?{also}",
        lambda: creation.refund_creation_xp(character, entry),
        yes_label="Take back",
    )


# -- Early Childhood and training packages --


def native_entry(character: Character) -> CreationXp | None:
    return next(
        (x for x in cx.entries(character, "childhood") if x.note == cx.NATIVE), None
    )


def native_language(character: Character) -> Form:
    """Choose the Native Language (its 75 childhood xp, fixed) and its
    Specialty; a renamed language keeps the Specialty the form shows."""
    native = native_entry(character)
    current = native.target if native else ""

    def validate(values: dict[str, Any]) -> str | None:
        if cx.is_latin(values["language"]):
            return "Latin cannot be the Native Language."
        return None

    def apply(values: dict[str, Any]) -> None:
        language = "Living Language: " + values["language"]
        if native is None:
            creation.spend_creation_xp(
                character, CreationXp("childhood", language, cx.NATIVE_XP, cx.NATIVE)
            )
        else:
            creation.change_creation_xp(character, native, language, cx.NATIVE_XP)
        move_specialty(character, current, language, typed_specialty(values))

    return Form(
        "Native Language",
        lambda: [
            DialogField(
                "language",
                "Language",
                "text",
                current.removeprefix("Living Language: "),
                required=True,
                placeholder="e.g. German",
            ),
            specialty_field(character, current, placeholder="(optional) e.g. Swabian"),
        ],
        apply,
        validate=validate,
    )


def with_blanks(
    title: str, rows: cx.XpRows, then: Callable[[list[tuple[str, int]]], Any]
) -> Command:
    """Ask for the names `rows` leave blank ("Area Lore: {area}"), then
    call `then` with the filled-in (Ability, xp)."""
    blanks = cx.template_blanks(rows)
    if not blanks:
        return Act(lambda: then(list(rows)))
    return Form(
        title,
        lambda: creation_forms.blanks_fields(blanks),
        lambda values: then(cx.fill_template(rows, values)),
        save_label="Use",
    )


def use_childhood(character: Character, childhood: cx.Childhood) -> Command:
    """Spend the childhood xp as `childhood` (asking for the names it
    leaves blank), replacing what was spent there (the Native Language
    stays, except for a feral child, who has none)."""

    def apply(filled: list[tuple[str, int]]) -> None:
        for entry in cx.entries(character, "childhood"):
            if entry.note != cx.NATIVE:
                creation.refund_creation_xp(character, entry)
            elif cx.feral(character):
                creation.refund_creation_xp(character, entry)
                creation.drop_if_unlearned(character, entry.target)
        for target, xp in filled:
            creation.spend_creation_xp(character, CreationXp("childhood", target, xp))

    return with_blanks(f"{childhood.name} childhood", childhood.xp, apply)


def sample_childhood(saga: Saga, character: Character) -> Choose:
    """Choose one of the sample childhoods the character may take, to
    spend the childhood xp as (use_childhood)."""
    return Choose(
        "Use a sample childhood (replaces the childhood xp)",
        lambda: [
            Choice(cx.childhood_label(c), c)
            for c in cx.childhoods_in_play(saga, character)
        ],
        lambda childhood: use_childhood(character, childhood),
        empty="No sample childhoods are in play.",
        kind=PickerKind.CATALOG,
        picker="sample_childhood",
        catalog="childhoods",
    )


def training_package(character: Character) -> Choose:
    """Pick a Grogs training package and its length, fill its blanks, and
    spend its xp (a Later Life quick build)."""

    def offered() -> list[Choice]:
        return [
            Choice(packages.package_label(package, years), (package, years))
            for package in packages.PACKAGES
            for years, rows in ((5, package.five), (3, package.three))
            if rows
        ]

    def chosen(choice: tuple[packages.Package, int]) -> Command:
        package, years = choice
        note = packages.Taken(
            package.name, years, packages.next_time(character, package.name)
        ).note

        def apply(filled: list[tuple[str, int]]) -> None:
            for target, xp in filled:
                creation.spend_creation_xp(
                    character, CreationXp("package", target, xp, note)
                )

        rows = tuple(packages.package_xp(package, years))
        return with_blanks(f"{package.name} ({years} years)", rows, apply)

    return Choose(
        "Take a training package",
        offered,
        chosen,
        kind=PickerKind.CATALOG,
        picker="training_package",
        catalog="training_packages",
    )


def drop_package(character: Character, note: str) -> Command:
    """Take back every xp of the package taken as `note`, after asking."""
    taken = next((t for t in packages.taken(character) if t.note == note), None)
    if taken is None:
        return Refuse("Drop a package", "That package isn't taken.")

    def apply() -> None:
        for entry in [x for x in cx.entries(character, "package") if x.note == note]:
            creation.refund_creation_xp(character, entry)

    return Confirm(
        f"Drop the {escape(taken.name)} package ({taken.years} years) and take "
        "back all its xp?",
        apply,
        yes_label="Drop",
    )


def record_free_scores(character: Character) -> Act:
    """The free first 5 xp in each Supernatural Ability a Virtue grants."""

    def apply() -> None:
        for name in later.free_scores_missing(character):
            creation.spend_creation_xp(
                character, CreationXp("free", name, later.FREE_SUPERNATURAL_XP)
            )

    return Act(apply)


# -- Concept and Characteristics --


def add_type_virtues(character: Character) -> Act:
    def apply() -> None:
        for vf_id in cc.missing_type_virtues(character):
            character.virtues_flaws.append(VirtueFlawInstance(vf_id))

    return Act(apply)


def mythic_status(saga: Saga, character: Character) -> Choose:
    """Pick the character's one Mythic Companion status Virtue (from the
    books in play, not hidden), replacing any other; Show everything lists
    the rest, each with why."""
    ids = cc.mythic_status_ids()
    statuses = sorted(
        (entry for entry in catalog.load_virtue_flaw_catalog() if entry.id in ids),
        key=lambda entry: entry.name,
    )

    def choice(e: VirtueFlawDef) -> Choice:
        return Choice(
            escape(e.name),
            e.id,
            escape(e.description or e.summary),
            facets=virtue_forms.virtue_flaw_facets(e),
        )

    def chosen(vf_id: str) -> None:
        statuses = cc.mythic_status_ids()
        character.virtues_flaws = [
            vf for vf in character.virtues_flaws if vf.vf_id not in statuses
        ]
        character.virtues_flaws.append(VirtueFlawInstance(vf_id))

    return _virtue_catalog_picker(
        saga,
        "Choose the Mythic Companion status Virtue",
        "mythic_companion_virtue",
        statuses,
        lambda e: e,
        choice,
        chosen,
    )


def _virtue_catalog_picker[T](
    saga: Saga,
    title: str,
    picker: str,
    items: Sequence[T],
    entry: Callable[[T], VirtueFlawDef | None],
    choice: Callable[[T], Choice],
    chosen: Callable[[Any], None],
) -> Choose:
    """A picker over `items` of the Virtue catalog (each its catalog
    `entry`, shown as its `choice`) with its filters: those from books in
    play and not hidden, and Show everything the rest, each with why."""
    books = sourcebooks.content_books(saga)

    def why(item: T) -> str:
        found = entry(item)
        return catalog.why_not_offered(found, books) if found else ""

    def offered() -> list[Choice]:
        return [choice(each) for each in items if not why(each)]

    def others() -> list[Choice]:
        return [not_offered(choice(each), w) for each in items if (w := why(each))]

    return Choose(
        title,
        offered,
        chosen,
        others=others,
        kind=PickerKind.CATALOG,
        picker=picker,
        catalog="virtues_flaws",
    )


#: Choose a tradition's first entry for a member: leave every tradition.
NO_TRADITION = "(no tradition)"


def choose_tradition(saga: Saga, character: Character) -> Choose | Refuse:
    """Make the character a member of one of the traditions the saga
    offers (replacing any other), and add the Virtues it requires; a
    member may choose "(no tradition)" instead. Leaving a tradition asks
    what it gave to take back (leave_tradition). A magus chooses among the
    Hermetic societies and, in House Ex Miscellanea, the House's
    traditions."""
    offered = traditions.joinable(saga, character)
    if not offered and not character.traditions:
        return Refuse(
            "Choose a tradition",
            "The saga offers no tradition this character can join: turn one "
            "on under Traditions Offered on Saga Content's Books tab.",
        )

    def chosen(tradition_id: str) -> Form | list[str]:
        # The same tradition again leaves nothing, so it only puts back
        # what membership requires.
        new = [tradition_id] if tradition_id else []

        def change() -> list[str]:
            character.traditions = new
            add_tradition_virtues(character).apply()
            return []

        return leave_tradition.leave_then(character, new, change)

    def choices() -> list[Choice]:
        leave = [Choice(NO_TRADITION, "", action=True)]
        return [
            *(leave if character.traditions else []),
            *(
                Choice(escape(t.name), t.id, tradition_details(character, t))
                for t in offered
            ),
        ]

    return Choose(
        "Choose the character's tradition",
        choices,
        chosen,
        kind=PickerKind.CATALOG,
        picker="tradition",
        catalog="traditions",
    )


def tradition_details(character: Character, t: TraditionDef) -> str:
    """The tradition picker's details (markup): the description, what
    joining would add, what membership requires the player to choose, and
    what the book only suggests: neither of the last two is added."""
    names = catalog.load_virtue_flaw_catalog_by_id()

    def listed(vfs: Sequence[VirtueFlawInstance]) -> str:
        return "".join(f"\n{BULLET} {escape(_listed_name(vf, names))}" for vf in vfs)

    adds = ct.joining_adds(character, t)
    parts = [
        escape(t.description),
        f"[b]Joining adds[/b]{listed([VirtueFlawInstance(v) for v in adds])}"
        if adds
        else "[b]Joining adds nothing[/b]",
    ]
    for group in t.required_choices:
        parts.append(f"[b]{_required_heading(group, names)}[/b]{listed(group)}")
    if t.required_choices:
        parts.append("[dim]Add your choice manually in the Virtues and Flaws step.[/]")
    for group in t.suggested_virtues:
        heading = "Suggested, choose one" if len(group) > 1 else "Suggested"
        parts.append(f"[b]{heading}[/b]{listed(group)}")
    if t.suggested_virtues:
        parts.append("[dim]Add any you want manually in the Virtues and Flaws step.[/]")
    return "\n\n".join(p for p in parts if p)


def _required_heading(
    group: Sequence[VirtueFlawInstance], names: Mapping[str, VirtueFlawDef]
) -> str:
    kinds = {names[vf.vf_id].type if vf.vf_id in names else "" for vf in group}
    if kinds == {"Flaw"}:
        return "Joining requires one of these Flaws"
    if kinds == {"Virtue"}:
        return "Joining grants one of these Virtues as a free choice"
    return "Joining requires one of these"


def _listed_name(vf: VirtueFlawInstance, names: Mapping[str, VirtueFlawDef]) -> str:
    if vf.vf_id not in names:
        return vf.vf_id
    if vf.params:
        return catalog.describe_virtue_flaw(vf, names)
    return catalog.blank_name(names[vf.vf_id].name)


def add_tradition_virtues(character: Character) -> Act:
    """Add the Virtues the character's tradition requires (and a Gifted
    member's Opening gives)."""

    def apply() -> None:
        for vf_id in ct.missing_virtues(character):
            character.virtues_flaws.append(VirtueFlawInstance(vf_id))

    return Act(apply)


def open_tradition(character: Character) -> Act:
    """A Gifted member's Opening: the tradition's Arts and Abilities at 0,
    and the Virtues it gives."""

    def apply() -> None:
        ct.open_tradition(character)
        add_tradition_virtues(character).apply()

    return Act(apply)


def house_virtue_name(option: dict) -> str:
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    return catalog.describe_virtue_flaw(
        VirtueFlawInstance(option["vf_id"], dict(option.get("params") or {})), by_id
    )


def add_house_virtue(saga: Saga, character: Character) -> Command:
    """Add the House's free Virtue; a House with a choice asks which,
    offering those from books in play and not hidden, and Show everything
    the rest, each with why."""
    house = catalog.load_house_catalog_by_id().get(character.hermetic.house or "")
    if house is None or not house.virtues:
        return Refuse("Add the House Virtue", "The House gives no Virtue.")

    def add(option: dict) -> None:
        character.virtues_flaws.append(
            VirtueFlawInstance(option["vf_id"], dict(option.get("params") or {}))
        )

    if len(house.virtues) == 1:
        return Act(lambda: add(house.virtues[0]))
    by_id = catalog.load_virtue_flaw_catalog_by_id()

    def entry(option: dict) -> VirtueFlawDef | None:
        return by_id.get(option["vf_id"])

    def choice(option: dict) -> Choice:
        found = entry(option)
        if found is None:
            return Choice(escape(house_virtue_name(option)), option)
        # The Virtue's rules beside the list, as Add Virtue shows them,
        # under the House's own name for the option.
        return dataclasses.replace(
            virtue_forms.virtue_flaw_choice(found),
            label=escape(house_virtue_name(option)),
            value=option,
        )

    return _virtue_catalog_picker(
        saga,
        f"House {escape(house.name)}'s free Virtue",
        "house_virtue",
        house.virtues,
        entry,
        choice,
        add,
    )


def _house_virtues_fields(
    saga: Saga, character: Character, indices: dict[cv.HouseSlotKey, int | None]
) -> list[DialogField]:
    books = sourcebooks.rule_books(saga)
    by_id = catalog.load_virtue_flaw_catalog_by_id()

    def display(instance: VirtueFlawInstance) -> str:
        return catalog.describe_virtue_flaw(instance, by_id)

    def without(index: int | None) -> Character:
        if index is None:
            return character
        trial = copy.deepcopy(character)
        cch.unapply_virtue(saga, trial, trial.virtues_flaws[index])
        del trial.virtues_flaws[index]
        return trial

    def field(slot: cv.HouseSlot) -> DialogField:
        index = indices.get(slot.key)
        return DialogField(
            slot.key,
            slot.label,
            "picker",
            character.virtues_flaws[index] if index is not None else None,
            allow_blank=True,
            placeholder=f"(choose the {slot.label}...)",
            choose=lambda _current: dataclasses.replace(
                virtue_forms.choose_virtue_flaw(
                    saga,
                    without(index),
                    slot.side,
                    fits=lambda e: cv.house_slot_fits(e, slot, books),
                ),
                title=f"Choose the {slot.label}",
            ),
            display=display,
            hint=cv.house_slot_hint(slot, books),
        )

    return [field(slot) for slot in cv.HOUSE_SLOTS]


def add_house_virtues(saga: Saga, character: Character) -> Form:
    """Pick Ex Miscellanea's free Minor Hermetic Virtue, Major non-Hermetic
    Virtue and compulsory Major Hermetic Flaw in one form (DE p. 46; HoH:
    Societates p. 103). A changed row swaps the one entry counted in it."""
    books = sourcebooks.rule_books(saga)
    house = catalog.load_house_catalog_by_id().get(character.hermetic.house or "")
    name = house.name if house is not None else "Ex Miscellanea"

    def indices() -> dict[cv.HouseSlotKey, int | None]:
        return cv.house_slot_indices(character, books=books)

    def live(values: dict[str, Any]) -> str:
        picked = sum(1 for slot in cv.HOUSE_SLOTS if values.get(slot.key))
        return escape(
            f"House {name} gives all three free, outside the Virtue and Flaw "
            f"balance. {picked} of 3 picked."
        )

    def apply(values: dict[str, Any]) -> None:
        held = indices()
        cleared: list[int] = []
        for slot in cv.HOUSE_SLOTS:
            index, new = held[slot.key], values.get(slot.key)
            if index is None:
                if new is not None:
                    character.virtues_flaws.append(new)
                    cch.apply_virtue(saga, character, new)
                continue
            if new == character.virtues_flaws[index]:
                continue
            cch.unapply_virtue(saga, character, character.virtues_flaws[index])
            if new is None:
                cleared.append(index)
            else:
                character.virtues_flaws[index] = new
                cch.apply_virtue(saga, character, new)
        for index in sorted(cleared, reverse=True):
            del character.virtues_flaws[index]

    return Form(
        "Add the House Virtues",
        lambda: _house_virtues_fields(saga, character, indices()),
        apply,
        live=live,
        save_label="OK",
    )


#: The anchors of the worksheet's buttons that ask a menu, each shared by
#: the button (worksheet.Action) and the menu it asks.
FILL_FROM_AN_ARRAY = "fill_from_an_array"
STARTING_INCOME = "starting_income"
BASE_COVENANT = "base_covenant"


def characteristic_array(character: Character) -> Choose:
    """Choose one of the pre-bought arrays of 7 points, then place its
    scores on the Characteristics (array_placement)."""
    return Choose(
        "Fill from an array",
        lambda: [
            Choice(
                " ".join(f"{n:+d}" for n in array),
                array,
                "Each array spends the standard 7 points; you place its "
                f"scores next.\n[dim]From {escape(cch.GROGS_SOURCE)}[/]",
            )
            for array in cch.GROG_ARRAYS
        ],
        lambda array: array_placement(character, array),
        kind=PickerKind.MENU,
        anchor=FILL_FROM_AN_ARRAY,
    )


def array_placement_fields(
    character: Character, array: tuple[int, ...]
) -> list[DialogField]:
    """One select per Characteristic offering the array's values, the
    highest prefilled on the currently highest Characteristic."""
    prefill = cch.placed_by_rank(character, array)
    options = [(f"{n:+d}", str(n)) for n in sorted(set(array), reverse=True)]
    return [
        DialogField(key, name, "select", str(prefill[key]), options=options)
        for key, name in cch.CHARACTERISTICS
    ]


def array_placement(character: Character, array: tuple[int, ...]) -> Form:
    """Place an array's scores on the Characteristics, each value used
    once (an animal's Size added after)."""

    def placed(values: dict[str, Any]) -> dict[str, int]:
        return {key: int(values[key]) for key, _ in cch.CHARACTERISTICS}

    def apply(values: dict[str, Any]) -> None:
        for key, score in placed(values).items():
            setattr(
                character.characteristics,
                key,
                score + cch.size_adjustment(character, key),
            )

    return Form(
        "Place the array's scores",
        lambda: array_placement_fields(character, array),
        apply,
        validate=lambda values: cch.placement_problem(array, placed(values)),
        live=lambda _values: (
            "Array: " + " ".join(f"{n:+d}" for n in array) + ", each value once"
        ),
    )


# -- spells learned at creation, the years past Gauntlet and aging --


def learn_spell(
    saga: Saga, character: Character, step: str, *, draft: bool = False
) -> Choose:
    """Pick a spell to learn at `step` ("apprenticeship_spells" or
    "gauntlet_spells"); a General-level spell asks at what level."""

    def offered(in_play: bool = True) -> list[Choice]:
        found = []
        for choice in spell_forms.spell_choices(
            saga, {k.spell_id for k in character.spells_known}, in_play=in_play
        ):
            spell = catalog.find_spell(saga, choice.value)
            if spell is None:
                continue
            status, detail = magus.spell_assessment(saga, character, spell, spell.level)
            mark = {"warn": PROBLEM_GLYPH, "advice": TODO_GLYPH}.get(status, "")
            found.append(
                dataclasses.replace(
                    choice,
                    label=f"{mark} {choice.label}".strip(),
                    facets=(
                        *choice.facets,
                        (WITHIN_LAB, "yes" if status != "warn" else ""),
                    ),
                    detail=choice.detail
                    + f"\n[b]Creation (aura 3):[/] {escape(detail)}",
                )
            )
        return found

    def chosen(spell_id: str) -> Command | Picked | None:
        spell = catalog.find_spell(saga, spell_id)
        if spell is None:
            return None

        def learn(level: int) -> Picked | None:
            if draft:
                return Picked((spell.id, level))
            creation.learn_creation_spell(saga, character, step, spell.id, level)
            return None

        if spell.level is not None:
            return learn(spell.level)
        return spell_forms.general_level_form(saga, character, spell, learn)

    return Choose(
        f"A spell {escape(character.name)} learns",
        offered,
        chosen,
        empty="No more spells to learn.",
        others=lambda: offered(False),
        starts_on={WITHIN_LAB: True},
        things="spells",
        search_hint=SPELL_SEARCH_HINT,
        kind=PickerKind.CATALOG,
        picker="worksheet_spell",
        catalog="creation_spells",
    )


def forget_spell(saga: Saga, character: Character, entry: CreationXp) -> Confirm:
    spell = catalog.find_spell(saga, entry.target)
    name = escape(spell.name if spell else entry.target)
    return Confirm(
        f"Forget {name}?",
        lambda: creation.forget_creation_spell(saga, character, entry),
        yes_label="Forget",
    )


def gauntlet_conditions_fields(conditions: CreationConditions) -> list[DialogField]:
    return [
        DialogField(
            "lab_seasons",
            "Seasons of lab work",
            "int",
            conditions.lab_seasons,
            hint="Each costs 10 of that year's 30 points (4 a year: all 30).",
        ),
        DialogField("aura", "Aura", "int", conditions.aura),
        DialogField("lab_quality", "Lab quality", "int", conditions.lab_quality),
        DialogField(
            "living_conditions",
            "Living Conditions",
            "int",
            conditions.living_conditions,
            hint="Used for the aging rolls before play.",
        ),
    ]


def gauntlet_conditions_problem(values: dict[str, Any]) -> str | None:
    if values["lab_seasons"] < 0:
        return "Lab seasons can't be negative."
    return None


def gauntlet_conditions(character: Character) -> Form:
    """A magus's years past Gauntlet: the seasons of lab work, and the
    working conditions the storyguide set."""
    conditions = character.creation_conditions

    def apply(values: dict[str, Any]) -> None:
        for key, value in values.items():
            setattr(conditions, key, value)

    return Form(
        "Years past Gauntlet",
        lambda: gauntlet_conditions_fields(conditions),
        apply,
        validate=gauntlet_conditions_problem,
    )


def _earliest_ritual_age(character: Character, age: int) -> int:
    """A magus makes their own ritual, so from Gauntlet on."""
    if character.type != "magus":
        return 0
    return min(magus.gauntlet_age(character), age)


def longevity_ritual_fields(saga: Saga, character: Character) -> list[DialogField]:
    """A magus's ritual is their own work, from a Lab Total or an agreed
    bonus; anyone else's is a magus's, so only the bonus, the maker and the age."""
    aging = character.aging
    born = character.background.year_born or saga.current_year
    age = cc.age(saga, character) or 0
    earliest = _earliest_ritual_age(character, age)
    made = (
        max(earliest, min(aging_rules.start_age(character), age))
        if aging.longevity_year is None
        else aging.longevity_year - born
    )
    age_field = DialogField("age", "Age when made", "int", made)
    if character.type != "magus":
        return [
            DialogField(
                "bonus",
                "Bonus",
                "int",
                aging.longevity_modifier,
                hint=f"The bonus of the ritual a magus made for {character.name}.",
            ),
            DialogField("by", "Made by", "text", aging.longevity_by),
            age_field,
        ]
    return [
        DialogField(
            "total",
            "Creo Corpus Lab Total",
            "optint",
            lab_seasons.longevity_total_at_creation(saga, character),
            hint="Yours for this work. The bonus is 1 for every 5 points or "
            "fraction (DE p. 261).",
        ),
        DialogField(
            "bonus",
            "Bonus",
            "optint",
            aging.longevity_modifier or None,
            hint="Or type the bonus agreed with the storyguide; blank works it "
            "out from the Lab Total.",
        ),
        age_field,
        DialogField(
            "lab_season",
            "Counts as one of my lab seasons",
            "check",
            not aging.longevity_modifier,
            hint="Costs 10 of your points past Gauntlet. No vis is tracked.",
        ),
    ]


def longevity_ritual(saga: Saga, character: Character) -> Command:
    """Give a Longevity Ritual before play, so the pre-play aging rolls are
    made under it from the age it was made (DE pp. 261, 391)."""
    age = cc.age(saga, character)
    born = character.background.year_born
    if age is None or born is None:
        return Refuse("Longevity Ritual", f"Set {character.name}'s Year Born first.")
    is_magus = character.type == "magus"
    earliest = _earliest_ritual_age(character, age)
    # The Lab Total the form opened on: another one means work the bonus out again.
    opened = lab_seasons.longevity_total_at_creation(saga, character) if is_magus else 0

    def validate(values: dict[str, Any]) -> str | None:
        if (values.get("total") or 0) < 0 or (values["bonus"] or 0) < 0:
            return "The Lab Total and the bonus can't be negative."
        if not earliest <= values["age"] <= age:
            return f"The age it was made must be from {earliest} to {age}."
        return None

    def apply(values: dict[str, Any]) -> None:
        bonus = values["bonus"]
        total = values.get("total")
        kept = bonus == (character.aging.longevity_modifier or None)
        if bonus is None or (kept and total != opened):
            bonus = lab.longevity_modifier(total) if total else 0
        aging = character.aging
        drop_old_ritual(character, {"longevity_modifier": bonus})
        aging.longevity_modifier = bonus
        aging.longevity_year = born + values["age"] if bonus else None
        by = character.name if is_magus else values["by"]
        aging.longevity_by = by if bonus else ""
        if bonus and values.get("lab_season"):
            character.creation_conditions.lab_seasons += 1

    return Form(
        "Longevity Ritual",
        lambda: longevity_ritual_fields(saga, character),
        apply,
        validate=validate,
        help_id="creation-worksheet-longevity",
    )


def parent_vocation_fields(conditions: CreationConditions) -> list[DialogField]:
    return [
        DialogField(
            "vocation",
            "Parent's vocation",
            "text",
            conditions.vocation,
            hint="The Ability the same-sex parent earns a living by, as the "
            "sheet names it (Craft: Smith, Profession: Fisher, Ride); blank "
            "for none.",
        ),
        DialogField(
            "vocation_score",
            "Parent's score",
            "int",
            conditions.vocation_score,
            hint="To age 14 the child's score in it is at most half this "
            "(Apprentices p. 14).",
        ),
    ]


def parent_vocation_problem(values: dict[str, Any]) -> str | None:
    if values["vocation_score"] < 0:
        return "The parent's score can't be negative."
    if values["vocation_score"] and not values["vocation"].strip():
        return "Name the parent's vocation, or leave the score at 0."
    return None


def parent_vocation(character: Character) -> Form:
    """A young character's parent's vocation, which he may learn from 6 to
    14, to half the parent's score (Apprentices p. 14)."""
    conditions = character.creation_conditions

    def apply(values: dict[str, Any]) -> None:
        conditions.vocation = values["vocation"].strip()
        conditions.vocation_score = (
            values["vocation_score"] if conditions.vocation else 0
        )

    return Form(
        "Parent's vocation",
        lambda: parent_vocation_fields(conditions),
        apply,
        validate=parent_vocation_problem,
    )


#: Pre-play aging with no year left to roll.
NO_AGING = "No aging rolls to make."
#: Why typed faces may have gone unused in a run of aging rolls.
AGING_CHANGED = (
    "The aging changed while its dice were entered, so some faces you gave "
    "may have gone unused or to another die"
)
#: What the year-row table of pre-play aging says it is for.
AGING_DICE = season_dice.Words(
    title="Pre-play Aging Dice",
    more="More Pre-play Aging Dice",
    whole="pre-play aging",
    still="in pre-play aging",
    help_id="creation-worksheet-aging-dice",
    changed=AGING_CHANGED,
)
#: What the decade-row table of the Grogs Aging Chart says it is for.
CHART_DICE = season_dice.Words(
    title="The Aging Chart's Dice",
    more="More Dice for the Aging Chart",
    whole="the chart",
    still="on the chart",
    help_id="creation-worksheet-aging-dice",
    changed=AGING_CHANGED,
)


def pre_play_aging_form(
    saga: Saga, character: Character, source: random.Random
) -> Form:
    """Roll pre-play aging, drawing from `source`: a roll each year still
    to make, each written in the Diary."""
    due = magus.aging_due(saga, character)

    def apply(_values: dict[str, Any]) -> list[str] | Then:
        ritual = character.aging.longevity_modifier
        said = creation.pre_play_aging(saga, character, source)
        if ritual and not character.aging.longevity_modifier:
            offer = _renewal_offer(saga, character, ritual, said)
            if offer is not None:
                return Then(offer, told=tuple(notes("; ".join(said))))
        # The rolls may have been made elsewhere while the dice were typed.
        return notes("; ".join(said) or NO_AGING)

    return Form(
        "Roll pre-play aging",
        lambda: [
            DialogField(
                "_due",
                "",
                "info",
                f"{plural(due, 'aging roll')} for {escape(character.name)}, a "
                "year at a time from the first still to make. Each is written "
                "in the Diary and can't be undone.",
            )
        ],
        apply,
        save_label="Roll",
        help_id="creation-worksheet-aging-dice",
    )


def _renewal_offer(
    saga: Saga, character: Character, ritual: int, said: list[str]
) -> Form | None:
    """After a Crisis ended a ritual of bonus `ritual` in pre-play aging:
    renew it for the years still to roll (DE p. 261, no points or season),
    or carry on without it. None with no year left."""
    years = magus.age(saga, character)
    born = character.background.year_born
    aged_to = character.creation_conditions.aged_to
    if years is None or born is None or aged_to is None:
        return None
    if not magus.aging_due(saga, character):
        return None
    left = years - aged_to - 1
    text = "\n".join(escape(line) for line in said) + (
        f"\n\n{escape(character.name)}'s Longevity Ritual ended in that Crisis. "
        f"{left} {'year is' if left == 1 else 'years are'} still to roll."
        f"\n\nRenew it at the same bonus (+{ritual}) from the next year, at no "
        "cost, or carry on without it. Then click Roll pre-play aging again."
    )

    def renew(_values: dict[str, Any]) -> None:
        character.aging.longevity_modifier = ritual
        character.aging.longevity_year = born + aged_to + 1

    return Form(
        "Longevity Ritual",
        lambda: [DialogField("_crisis", "", "info", text)],
        renew,
        save_label="Renew the ritual",
        cancel_label="Carry on without it",
        help_id="creation-worksheet-longevity",
    )


def roll_pre_play_aging(saga: Saga, character: Character) -> Command:
    """The aging rolls a character older than 35 makes before play (they
    can't be taken back), on the one wrapper away from any scene: rolled
    by the app, or entered in a table, a row a year."""
    if not magus.aging_due(saga, character):
        return Refuse("Roll pre-play aging", NO_AGING)
    return table_rolls.away_for(
        saga,
        character,
        None,
        pre_play_aging_form,
        tabled=season_dice.tabled(AGING_DICE),
    )


AGING_KIND_LABELS: dict[Kind, str] = {
    "mild": "Mild",
    "average": "Average",
    "harsh": "Harsh",
}


def grog_aging_chart_fields(character: Character) -> list[DialogField]:
    """The Grogs Aging Chart's choices: the kind of aging (only the one
    Mild Aging or Poor Living Conditions requires), whether to take its
    crises, and whether harsh aging raises the Ability cap."""
    kinds = grog_aging.kinds_allowed(character)
    required = len(kinds) == 1
    return [
        DialogField(
            "kind",
            "Aging",
            "select",
            kinds[0] if required else "average",
            options=[(AGING_KIND_LABELS[k], k) for k in kinds],
            required=True,
            hint=(
                "Required by the character's Virtue or Flaw."
                if required
                else "Harsh: a life of adventure before play; mild: a sheltered one."
            ),
        ),
        DialogField(
            "crises",
            "Take the chart's crises",
            "check",
            False,
            hint="The storyguide may ignore them for a new character: "
            "Decrepitude can quickly cripple one.",
        ),
        DialogField(
            "move_cap",
            "Raise the Ability cap",
            "check",
            True,
            hint="The storyguide may allow Abilities 1 above the age cap after "
            "harsh aging (Grogs p. 66).",
            show_if=lambda values: values.get("kind") == "harsh",
        ),
        DialogField(
            "_mild",
            "",
            "info",
            todo(
                "After mild aging the troupe might hold Abilities below the age "
                "cap; the book gives no number, so the cap stays (Grogs p. 66)."
            ),
            rich=True,
            show_if=lambda values: values.get("kind") == "mild",
        ),
    ]


def grog_aging_chart(saga: Saga, character: Character) -> Command:
    """A grog's pre-play aging from the Grogs Aging Chart, a decade at a
    time, in place of the yearly rolls (it can't be taken back), on the
    one wrapper away from any scene: each decade's Apparent Age die
    rolled by the app, or entered in a table, a row a decade."""
    if not aging_chart.offered(saga, character):
        return Refuse("Use the Grogs Aging Chart", NO_AGING)
    return table_rolls.away_for(
        saga,
        character,
        None,
        grog_aging_chart_form,
        tabled=season_dice.tabled(CHART_DICE),
    )


def grog_aging_chart_form(
    saga: Saga, character: Character, source: random.Random
) -> Form:
    """Use the Grogs Aging Chart, its Apparent Age dice drawn from
    `source`."""

    def live(values: dict[str, Any]) -> str:
        kind = values.get("kind")
        if kind not in grog_aging.KINDS:
            return ""
        lines = aging_chart.preview(saga, character, kind, bool(values.get("crises")))
        return escape(" ".join(lines)) + " Written in the Diary; can't be undone."

    def apply(values: dict[str, Any]) -> list[str]:
        return notes(
            "; ".join(
                aging_chart.apply(
                    saga,
                    character,
                    values["kind"],
                    bool(values["crises"]),
                    bool(values.get("move_cap")),
                    source,
                )
            )
        )

    return Form(
        "Use the Grogs Aging Chart",
        lambda: grog_aging_chart_fields(character),
        apply,
        live=live,
        save_label="Apply",
        help_id="creation-worksheet-aging-chart",
    )


# -- a new covenant --


def power_label(power: cov.PowerLevel) -> str:
    band = (
        f"{power.least}-{power.most}" if power.most is not None else f"{power.least}+"
    )
    cap = f"level {power.max_level}" if power.max_level is not None else "any level"
    return f"{power.name} ({band} BP, {cap})"


def power_level_fields(covenant: Covenant) -> list[DialogField]:
    return [
        DialogField(
            "power_level",
            "Power Level",
            "select",
            covenant.power_level or None,
            options=[(power_label(p), p.name) for p in cov.POWER_LEVELS],
            required=True,
            allow_blank=True,
            placeholder="(choose one)",
        ),
        DialogField(
            "build_points_budget",
            "Build Points",
            "optint",
            covenant.build_points_budget,
            hint="Set by the storyguide, within the Power Level's range.",
        ),
        DialogField(
            "magi_without_lab",
            "Magi without a laboratory",
            "int",
            covenant.magi_without_lab,
            hint="Each refunds 50 Build Points. Every other magus has a free "
            "standard lab, entered or not.",
        ),
        DialogField(
            "year_founded",
            "Year Founded",
            "optint",
            covenant.year_founded,
            hint="Medium needs 10 years, High 50, Legendary 100.",
        ),
    ]


def power_level_problem(values: dict[str, Any]) -> str | None:
    power = cov.POWER_BY_NAME.get(values.get("power_level") or "")
    points = values.get("build_points_budget")
    if power is not None and points is not None and not cov.in_band(power, points):
        return f"{power.name} gives {cov.band(power)} Build Points."
    if (values.get("magi_without_lab") or 0) < 0:
        return "Magi without a laboratory can't be negative."
    return None


def power_level(covenant: Covenant) -> Form:
    """A new covenant's Power Level and when it was founded."""

    def apply(values: dict[str, Any]) -> None:
        covenant.power_level = values["power_level"]
        covenant.build_points_budget = values["build_points_budget"]
        covenant.magi_without_lab = values["magi_without_lab"]
        covenant.year_founded = values["year_founded"]

    return Form(
        "Power Level",
        lambda: power_level_fields(covenant),
        apply,
        validate=power_level_problem,
    )


def starting_income(saga: Saga, covenant: Covenant) -> Choose:
    """Start the covenant's income one of the ways the rules allow (one
    Typical source, or two Lesser; what its Poverty or Wealth allows),
    replacing any sources it has after asking."""

    def replace(choice: cov.IncomeChoice) -> None:
        sources = []
        for number, (kind, pounds) in enumerate(choice.sources, start=1):
            name = "Source of income" + (
                f" {number}" if len(choice.sources) > 1 else ""
            )
            sources.append(
                IncomeSource(
                    id=new_instance_id(),
                    name=name,
                    type=kind,
                    income=None if pounds == INCOME_TYPE_DEFAULTS[kind] else pounds,
                )
            )
        covenant.economics.income_sources = sources

    def chosen(choice: cov.IncomeChoice) -> Command | None:
        have = len(covenant.economics.income_sources)
        if not have:
            replace(choice)
            return None
        return Confirm(
            f"Replace the covenant's {have} source(s) of income with "
            f"{escape(choice.label)}?",
            lambda: replace(choice),
            yes_label="Replace",
        )

    return Choose(
        "Start the covenant's income",
        lambda: [
            Choice(escape(c.label), c) for c in cov.income_choices(saga, covenant)
        ],
        chosen,
        kind=PickerKind.MENU,
        anchor=STARTING_INCOME,
    )


def covenant_situation(saga: Saga, covenant: Covenant) -> Choose:
    """Add one of the books' Covenant Situations: a ready-made set of Boons
    and Hooks, on top of any the user added. One applied before is
    replaced, after a warning."""
    books = sourcebooks.content_books(saga, listed=False)
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    every = catalog.load_covenant_situation_catalog()

    def label(situation: CovenantSituationDef) -> str:
        hooks, boons = cov_rules.situation_points(situation, by_id)
        book = sourcebooks.SOURCEBOOKS.get(situation.source, situation.source)
        return (
            f"{escape(situation.name)}  [dim]{hooks:g} Hook, {boons:g} Boon "
            f"points; {escape(book)}[/]"
        )

    def chosen(situation: CovenantSituationDef) -> Confirm:
        added = cov_rules.situation_instances(situation)
        earlier = cov_rules.situation_in_use(covenant)
        if earlier is not None:
            old_id, count = earlier
            old = next((s for s in every if s.id == old_id), None)
            old_name = escape(old.name) if old is not None else "A Situation"
            message = (
                f"{old_name} is already applied. Using {escape(situation.name)} "
                f"removes the {count} Boons and Hooks it brought and adds "
                f"{len(added)}. {escape(situation.description)} Boons and Hooks "
                "you added yourself stay."
            )
            yes_label = "Replace"
        else:
            message = (
                f"Add {escape(situation.name)}'s {len(added)} Boons and Hooks to "
                f"{escape(covenant.name)}? {escape(situation.description)}"
            )
            if covenant.boons_hooks:
                message += " The ones it already has stay."
            yes_label = "Add"
        if situation.notes:
            message += f"\n\n[dim]{escape(situation.notes)}[/]"
        return Confirm(
            message,
            lambda: cov_rules.use_situation(covenant, added),
            yes_label=yes_label,
        )

    return Choose(
        "Use a Covenant Situation",
        lambda: [
            Choice(label(s), s, escape(s.description), s.description)
            for s in every
            if books.offers(s.source)
        ],
        chosen,
        empty="No Covenant Situations are in play.",
        kind=PickerKind.CATALOG,
        picker="covenant_situation",
        catalog="covenant_situations",
    )


def base_covenant(saga: Saga, covenant: Covenant) -> Choose:
    """Start from one of the book's base covenants: its Power Level, Build
    Points and placeholders for its books and vis, after asking (and
    warning when another is in use)."""

    def chosen(base: base_covenants.BaseCovenant) -> Confirm:
        earlier = base_covenants.BASE_BY_KEY.get(covenant.base_covenant)
        books, vis = base_covenants.placeholders(saga, covenant)
        message = (
            f"Start {escape(covenant.name)} from the {base.name}: Power Level "
            f"{base.power_level}, {base.build_points} Build Points, and "
            f"{escape(templates.summary(base))}. Books and vis come as "
            "placeholders whose subject or Art you choose; Lab Text and "
            "enchanted item levels are an allowance to spend."
        )
        if earlier is not None and earlier is not base:
            message = (
                f"{earlier.name} is in use. {message} The {len(books) + len(vis)} "
                "placeholder(s) it left unfilled are removed; what you filled in "
                "stays."
            )
        if base.notes:
            message += "\n\n[dim]" + escape(" ".join(base.notes)) + "[/]"
        return Confirm(
            message, lambda: templates.apply(saga, covenant, base), yes_label="Use it"
        )

    return Choose(
        "Use a base covenant",
        lambda: [
            Choice(
                f"{escape(b.name)}  [dim]{b.build_points} Build Points, "
                f"{b.power_level}[/]",
                b,
                escape(templates.summary(b)),
            )
            for b in base_covenants.BASE_COVENANTS
        ],
        chosen,
        kind=PickerKind.MENU,
        anchor=BASE_COVENANT,
    )


def saga_book(saga: Saga, covenant: Covenant) -> Choose:
    """Pick one of the saga's own books a new covenant may buy and copy it
    into the covenant's Library (the saga's copy stays where it is)."""
    power = cov.POWER_BY_NAME.get(covenant.power_level)
    cap = power.max_level if power is not None else None

    def choice(book: Book) -> Choice:
        level = library.level_of(book, saga)
        return Choice(
            f"{escape(book.name)}  [dim]{escape(book.type)}  L"
            f"{level if level is not None else '-'} Q{book.quality or '-'}  "
            f"{library.cost(book, saga)} BP[/]",
            book,
            bk.detail_text(saga, book),
            f"{book.type} {library.subject(book, saga)} {book.author} {book.language}",
            facets=((KIND, BOOK_TYPE_PLURALS.get(book.type, book.type)),),
        )

    def books(over: bool) -> list[Choice]:
        """The saga's books within a new covenant's limits, or (`over`)
        the others, each marked with why."""
        found = []
        for book in sorted(
            bk.unassigned_books(saga), key=lambda b: (b.type, b.name.lower())
        ):
            refusals = bk.creation_refusals(saga, book, cap)
            if bool(refusals) != over:
                continue
            found.append(
                not_offered(choice(book), " ".join(refusals)) if over else choice(book)
            )
        return found

    def chosen(book: Book) -> list[str]:
        bk.copy_to(saga, book, "covenant", covenant.id)
        return notes(
            f"{escape(book.name)} copied into {escape(covenant.name)}'s Library."
        )

    return Choose(
        "Buy one of the saga's books",
        lambda: books(False),
        chosen,
        empty="No books a new covenant may buy are in play.",
        others=lambda: books(True),
        kind=PickerKind.RECORD,
        picker="buy_saga_book",
    )


# -- Buy a Specialist --


def bought_ability(value: Any) -> tuple[str, str]:
    """The (name, category) of a Buy a Specialist form's Ability: an
    Ability chosen from the list, or a name."""
    if isinstance(value, Ability):
        return value.name, value.category
    name = str(value or "")
    definition = st.ability_definition(name)
    return name, definition.category if definition else ""


def choose_ability(saga: Saga, title: str = "Choose an Ability") -> Choose:
    """Choose any Ability from the books in play, naming what a templated
    one ("Craft: {craft}") leaves blank; picked as an Ability."""

    def chosen(entry: AbilityDef) -> Command | Picked:
        if not entry.parameters:
            return Picked(
                Ability(
                    name=entry.name, category=entry.category, xp_table=entry.xp_table
                )
            )
        return Form(
            escape(entry.name),
            lambda: parameter_fields(entry.parameters),
            lambda values: Picked(
                Ability(
                    name=catalog.resolve_ability_name(
                        entry, {p: values[p].lower() for p in entry.parameters}
                    ),
                    category=entry.category,
                    xp_table=entry.xp_table,
                )
            ),
            save_label="Confirm",
        )

    return Choose(
        title,
        lambda: ability_choices(saga, []),
        chosen,
        others=lambda: ability_choices(saga, [], in_play=False),
        kind=PickerKind.CATALOG,
        picker="worksheet_ability",
        catalog="abilities",
    )


def specialist_fields(saga: Saga) -> list[DialogField]:
    """Someone bought with Build Points for a new covenant: an NPC defined
    by the Ability they serve with. A teacher costs Communication +
    Teaching + the highest Ability taught; anyone else their score."""

    def teacher(values: dict[str, Any]) -> bool:
        return bool(values.get("teacher"))

    def craft(values: dict[str, Any]) -> bool:
        return specialist_kind(values) == "craftsperson"

    return [
        DialogField("name", "Name", "text", "", required=True),
        DialogField("teacher", "A teacher", "check", False),
        DialogField(
            "linked_ability",
            "Ability used for the covenant",
            "picker",
            None,
            placeholder="(choose an Ability)",
            choose=lambda _current: choose_ability(saga),
            display=lambda value: bought_ability(value)[0],
            hint="A teacher: the highest Ability taught.",
        ),
        DialogField("specialist_score", "Its score", "int", 1),
        DialogField("rare", "A rare craft", "check", False, show_if=craft),
        DialogField(
            "field_of_work",
            "Saves money on",
            "select",
            "None",
            options=pairs(CRAFT_FIELDS),
            show_if=craft,
        ),
        DialogField(
            "teacher_communication", "Communication", "int", 0, show_if=teacher
        ),
        DialogField("teacher_teaching", "Teaching", "int", 1, show_if=teacher),
        DialogField("year_born", "Year Born", "optint", None),
    ]


def specialist_kind(values: dict[str, Any]) -> InhabitantKind:
    """Which covenfolk the specialist joins, from their Ability."""
    name, category = bought_ability(values.get("linked_ability"))
    return inh.bought_kind(name, category, teacher=bool(values.get("teacher")))


def specialist_cost(values: dict[str, Any]) -> int:
    total = values.get("specialist_score") or 0
    if values.get("teacher"):
        total += (values.get("teacher_communication") or 0) + (
            values.get("teacher_teaching") or 0
        )
    return total


def specialist_live(values: dict[str, Any]) -> str:
    # A bought teacher teaches as the magi direct two seasons a year, has
    # no Gift and so teaches no Hermetic Art (DE p. 180).
    teaches = (
        ". Teaches two seasons a year; no Gift, so no Hermetic Arts"
        if values.get("teacher")
        else ""
    )
    if not values.get("linked_ability"):
        return f"Costs {specialist_cost(values)} Build Points{teaches}"
    return (
        f"Joins the {inh.KIND_TITLES[specialist_kind(values)]}. "
        f"Costs {specialist_cost(values)} Build Points{teaches}"
    )


def specialist_problem(values: dict[str, Any]) -> str | None:
    if not values.get("linked_ability"):
        return "Choose the Ability they serve the covenant with."
    if values["specialist_score"] < 0:
        return "The score can't be negative."
    return None


def specialist_from(
    values: dict[str, Any],
) -> tuple[InhabitantKind, dict[str, Any]]:
    """(the covenfolk kind, an Inhabitant's fields) for the form's values."""
    values = dict(values)
    which = specialist_kind(values)
    name, _ = bought_ability(values["linked_ability"])
    is_teacher = values.pop("teacher")
    rare = values.pop("rare", False)
    field = values.pop("field_of_work", None) or "None"
    values["linked_ability"] = name
    if not is_teacher:
        values["teacher_communication"] = None
        values["teacher_teaching"] = None
    else:
        values["role"] = "Teacher"
    if which == "craftsperson":
        values["rare"] = bool(rare)
        values["field_of_work"] = field
        values["skill_value"] = values["specialist_score"]
    return which, values


def buy_specialist(saga: Saga, covenant: Covenant) -> Form:
    """Buy someone with Build Points: a new line on the Inhabitants, in the
    category their Ability gives them (a craftsperson, the turb or a
    specialist)."""

    def apply(values: dict[str, Any]) -> None:
        kind, fields = specialist_from(values)
        inh.save_entry(covenant, kind, None, fields)

    return Form(
        "Buy a Specialist",
        lambda: specialist_fields(saga),
        apply,
        validate=specialist_problem,
        live=specialist_live,
        save_label="Buy",
    )


# -- Move to In Play --

#: How many lines each of Move to In Play's lists shows before it cuts the
#: rest short.
MOVE_LINES = 10


def move_to_play(saga: Saga, record: Record) -> Command:
    """Show the review of every check, then move the record to In Play
    (with strict creation rules, not while a must is broken)."""
    if not record.in_creation:
        return Refuse("Move to In Play", f"{escape(record.name)} is already In Play.")
    found = rules.checks(saga, record)
    if not rules.can_move_to_play(saga, record):
        return Refuse(
            "Move to In Play",
            f"{escape(record.name)} stays In Creation: "
            f"{len(rules.unmet_musts(found))} creation rule(s) it must follow "
            "are broken or not done yet, and this saga enforces them strictly.",
        )
    name = escape(record.name)
    against = [c for c in found if c.status == "warn"]
    todo = [c for c in found if c.status == "todo"]
    advice = [c for c in found if c.status == "advice"]
    parts = []
    if against:
        parts.append(_move_list("Against the rules", against))
    if todo or advice:
        parts.append(_move_list("Not yet done (fine)", todo + advice))
    if not parts:
        parts.append("Every creation check passes.")
    if isinstance(record, Covenant):
        note = cov.leftover_note(saga, record)
        if note:
            parts.append(escape(note))
    if rules.unmet_musts(found):
        parts.append(
            "This saga doesn't enforce creation rules strictly, so "
            f"{name} can still move."
        )
    return Confirm(
        "\n\n".join(parts),
        lambda: creation.set_in_creation(saga, record, False),
        yes_label="Move to In Play",
        title=f"Move {name} to In Play?",
        # Safe as Enter's answer: Move to In Creation turns it back.
        default="Move to In Play",
        yes_safe=True,
    )


def _move_list(heading: str, found: list[rules.Check]) -> str:
    """One of Move to In Play's headed lists, cut at MOVE_LINES ("...and 5
    more advice" when only advice is cut)."""
    shown, cut = found[:MOVE_LINES], found[MOVE_LINES:]
    lines = [f"[b]{heading} ({len(found)})[/]", *(_move_line(c) for c in shown)]
    if cut:
        advice = " advice" if all(c.status == "advice" for c in cut) else ""
        lines.append(f"...and {len(cut)} more{advice}")
    return "\n".join(lines)


def _move_line(c: rules.Check) -> str:
    """A check as Move to In Play lists it: its mark and rule, and for the
    specialty advice the Abilities that lack one."""
    line = f"{MARKS[c.status]} {escape(c.label)}"
    names = [f"[b]{escape(n)}[/]" for n in equipment.lacking_specialty(c)]
    if names:
        listed = (
            names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
        )
        line += f": {listed} {'has' if len(names) == 1 else 'have'} none"
    return line
