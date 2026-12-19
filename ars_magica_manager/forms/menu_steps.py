"""The first step of each More action and of Delete, as commands.py
steps: what forms.menu's command() runs. Each mutates the saga only in its
last step's apply, so cancelling any step changes nothing.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from copy import deepcopy
from functools import cache
from pathlib import Path
from typing import Any

from .. import (
    arms,
    creation,
    creatures,
    cult_transfer,
    deletion,
    entered_dice,
    neighbours,
    packs,
    places,
    record_links,
    ruins,
    seasons,
    sessions,
    storage,
    stories,
    story_chapters,
    traditions,
    transfer,
    tribunals,
    viewing,
    world,
)
from .. import economics as eco
from .. import inhabitants as inh
from .. import lab_texts as lt
from ..actions import (
    NodeKind,
)
from ..catalog_filters import KIND
from ..commands import (
    Choice,
    Choose,
    Command,
    Confirm,
    Form,
    PickerKind,
    Refuse,
    confirm_delete,
    notes,
)
from ..files import names_a_folder, typed_file, typed_name
from ..form_spec import DialogField, pairs
from ..markup import escape, todo
from ..models import (
    FULL,
    INCOME_EFFECTS,
    LINE,
    SEASONS,
    SKETCH,
    TEXT_LONGEVITY,
    Book,
    Character,
    Covenant,
    Creature,
    Familiar,
    IncomeSource,
    Laboratory,
    LabTextAccess,
    MysteryCult,
    Neighbour,
    Saga,
    Season,
    Session,
    Tribunal,
)
from ..models.common import value_of
from ..models.definitions import ROLL_CHARACTERISTICS
from ..models.world import DetailLevel
from ..rules import covenfolk, creation_tradition, lab_seasons, longevity_payment
from ..rules import hedge_casting as hc
from ..seasons import chance
from ..sections import AGENTS_SECTION, SESSIONS_SECTION
from . import creation as creation_forms
from . import importing as import_forms
from . import interests as interests_forms
from . import leave_tradition, longevity_fields, season_dice
from . import library as library_forms
from . import markdown as markdown_forms
from . import sheet_roll as sheet_roll_forms
from . import worksheet as worksheet_forms
from .page import (
    Page,
    Record,
)

#: Delete's action: the record on show, after a confirmation that says
#: what happens to what it owns.


def familiar_binder(page: Page) -> Character | None:
    """The magus a familiar would be bound to from the page: the magus on
    show, or the laboratory's owner, while they have none."""
    if page.kind == NodeKind.CHARACTER:
        magus = page.character
    elif page.kind == NodeKind.LABORATORY and page.laboratory is not None:
        magus = page.saga.character(page.laboratory.owner_id)
    else:
        return None
    if (
        magus is None
        or magus.type != "magus"
        or page.saga.familiar_of(magus.id) is not None
    ):
        return None
    return magus


def delete_record(saga: Saga, record: Record) -> Confirm:
    """ "Delete <name>?", saying what happens to what it owns, then what
    else changes (record_links.warning)."""
    consequences, delete = _deletion_of(saga, record)
    return confirm_delete(
        saga, record, delete, f"Delete {escape(record.name)}?", consequences
    )


def _deletion_of(saga: Saga, record: Record) -> tuple[list[str], record_links.Delete]:
    if isinstance(record, Creature):
        return [], creatures.delete
    if isinstance(record, Tribunal):
        return [], tribunals.delete
    if isinstance(record, Neighbour):
        return [], neighbours.delete
    if isinstance(record, Covenant):
        return deletion.covenant_consequences(saga, record), deletion.delete_covenant
    if isinstance(record, Character):
        return deletion.character_consequences(saga, record), deletion.delete_character
    if isinstance(record, Familiar):
        return deletion.familiar_consequences(saga, record), deletion.delete_familiar
    return deletion.laboratory_consequences(saga, record), deletion.delete_laboratory


def toggle_mode(saga: Saga, record: Character | Covenant | Laboratory) -> Command:
    """In Creation / In Play: asks first either way. Moving to In Play asks
    the worksheet's own question (with strict creation rules on, a record
    with a must not met stays In Creation)."""
    if record.in_creation:
        return worksheet_forms.move_to_play(saga, record)
    message = (
        f"Move {escape(record.name)} back to In Creation? The creation checks "
        "come back until it moves to In Play again."
    )
    return Confirm(
        message, lambda: creation.set_in_creation(saga, record, True), yes_label="Yes"
    )


#: What moving to each detail level does, said before it is done.
_DETAIL_WORDS: dict[str, str] = {
    LINE: "a line: a name and who they are, nothing more",
    SKETCH: "a sketch: the statblock play needs, left out of seasons, "
    "ageing and creation budgets",
    FULL: "a full character, In Creation, with the Creation Worksheet "
    "open on what the sketch already has",
}

#: The same for a covenant.
_COVENANT_DETAIL_WORDS: dict[str, str] = {
    LINE: "a line: a name, its Tribunal and who they are",
    SKETCH: "a sketch: its magi, what matters to it and its attitudes, "
    "left out of upkeep, income and Loyalty",
    FULL: "a full covenant, In Creation, with the Creation Worksheet "
    "open on what the sketch already has",
}


def change_detail(
    saga: Saga, record: Character | Covenant, detail: DetailLevel
) -> Command:
    """Promote or Demote `record` to `detail`, asking first. Nothing is
    copied or deleted: a promoted sketch keeps every score it had, and a
    demoted record keeps what its hidden chapters hold. Promoted to
    Full, it is In Creation so its budget checks apply from there."""
    name = escape(record.name)

    def apply() -> None:
        record.detail = detail
        if detail == FULL:
            creation.set_in_creation(saga, record, True)
        elif isinstance(record, Character):
            creation.set_in_creation(saga, record, False)
        else:
            record.in_creation = False

    verb = (
        "Promote"
        if world.DETAIL_LEVELS.index(detail) > world.DETAIL_LEVELS.index(record.detail)
        else "Demote"
    )
    words = _COVENANT_DETAIL_WORDS if isinstance(record, Covenant) else _DETAIL_WORDS
    return Confirm(f"{verb} {name} to {words[detail]}?", apply, yes_label=verb)


def detail_command(action: str) -> Callable[[Page], Command]:
    step = world.promoted if action == "promote" else world.demoted

    def command(page: Page) -> Command:
        record = page.creation_record()
        if not isinstance(record, (Character, Covenant)):
            return Refuse(action.title(), "That isn't available here.")
        detail = step(record.detail)
        if detail is None:
            return Refuse(action.title(), "That isn't available here.")
        return change_detail(page.saga, record, detail)

    return command


def export_fields(record: transfer.Record, folder: Path) -> list[DialogField]:
    kind = transfer.kind_of(record)
    fields = [
        DialogField(
            "_what", "Exporting", "info", f"{transfer.KIND_LABELS[kind]}: {record.name}"
        ),
        DialogField(
            "file",
            "File",
            "text",
            str(folder / transfer.default_file_name(record)),
            hint="Its contents travel with it: a character's familiar, devices, books "
            "and Diary; a lab's books and devices. Import it with Import.",
        ),
    ]
    if kind == transfer.COVENANT:
        fields.append(
            DialogField(
                "with_members",
                "With its laboratories and characters",
                "check",
                False,
            )
        )
    return fields


def export_path(values: dict[str, Any], folder: Path) -> Path:
    """The export form's file, in `folder` if it names none, with the
    export suffix if it has none."""
    return transfer.export_file(values.get("file") or "", folder)


def folder_problem(values: dict[str, Any], folder: Path, path: Path) -> str | None:
    """The refusal when the form's File names a folder, not the file
    `path` it would write."""
    if names_a_folder(typed_name(values.get("file")), folder, path):
        return "That is a folder: add a file name."
    return None


def writes_line(path: Path) -> str:
    """The line above Export: where it writes, or that it replaces a file."""
    if path.is_file():
        return todo(f"{escape(path.name)} exists: it will be replaced.")
    return f"[dim]Writes {escape(str(path))}[/]"


def export_problem(values: dict[str, Any], folder: Path) -> str | None:
    if not typed_name(values.get("file")):
        return "Give the file to write."
    return folder_problem(values, folder, export_path(values, folder))


def export_live(values: dict[str, Any], folder: Path, carries: bool) -> str:
    """The line above Export: the file it writes, the zip when the export
    carries pictures (transfer.carries_pictures)."""
    if export_problem(values, folder):
        return ""
    return writes_line(transfer.export_target(export_path(values, folder), carries))


def export_record(
    saga: Saga,
    record: transfer.Record,
    folder: Path,
) -> Form:
    """Export a covenant, laboratory or character to a file another saga
    can import."""

    # Worked out once a form, not on each change of the File typed.
    @cache
    def carries(with_members: bool) -> bool:
        return transfer.carries_pictures(
            transfer.record_export(saga, record, with_members=with_members)
        )

    def apply(values: dict[str, Any]) -> Command | list[str]:
        path = export_path(values, folder)
        with_members = bool(values.get("with_members"))
        try:
            written = transfer.export_to(path, saga, record, with_members=with_members)
        except OSError as problem:
            target = transfer.export_target(path, carries(with_members))
            return Refuse(
                f"Export {escape(record.name)}",
                f"Couldn't write {escape(target.name)}: {escape(str(problem))}",
            )
        return notes(f"Exported {escape(record.name)} to {escape(str(written))}.")

    return Form(
        f"Export {escape(record.name)}",
        lambda: export_fields(record, folder),
        apply,
        validate=lambda values: export_problem(values, folder),
        live=lambda values: export_live(
            values, folder, carries(bool(values.get("with_members")))
        ),
        save_label="Export",
    )


# ---------------------------------------------------------------- the saga


def date_fields(season: Season, year: int) -> list[DialogField]:
    """Set the saga's date."""
    return [
        DialogField("season", "Season", "select", season, options=pairs(SEASONS)),
        DialogField("year", "Year", "int", year),
    ]


def set_date(saga: Saga) -> Form:
    def apply(values: dict[str, Any]) -> list[str] | None:
        season, year = values["season"], values["year"]
        if (season, year) == (saga.current_season, saga.current_year):
            return None
        saga.current_season, saga.current_year = season, year
        saga.season_day = 0
        places.sync(saga)
        return notes(f"Season set to {season} {year}.")

    return Form(
        "Set Season",
        lambda: date_fields(saga.current_season, saga.current_year),
        apply,
        save_label="Set",
        help_id="set-season",
    )


def pass_days(saga: Saga) -> Form | Refuse:
    if not viewing.offers("pass_days"):
        return Refuse("Pass Days", "Only a storyguide can pass days.")
    remaining = seasons.days_remaining(saga)
    if remaining == 0:
        return Refuse("Pass Days", "All days have passed. Choose Advance Season.")

    season, year, passed = saga.current_season, saga.current_year, saga.season_day

    def fields() -> list[DialogField]:
        duration = passed + remaining
        return [
            DialogField(
                "passed",
                "Days passed",
                "info",
                f"{passed} of {duration} ({season} {year})",
            ),
            DialogField(
                "remaining",
                "Days remaining",
                "info",
                f"{remaining} days left in this season",
            ),
            DialogField(
                "days",
                "Days to pass",
                "int",
                min(7, remaining),
                hint=f"1 to {remaining}. Rolls due recovery checks, rests Long-Term Fatigue "
                "one level a night, and ends expired Conditions across the saga.",
            ),
        ]

    def validate(values: dict[str, Any]) -> str | None:
        if not viewing.offers("pass_days"):
            return "Only a storyguide can pass days."
        if (saga.current_season, saga.current_year, saga.season_day) != (
            season,
            year,
            passed,
        ):
            return "The date has changed. Reopen Pass Days."
        if type(values.get("days")) is not int or not 1 <= values["days"] <= remaining:
            return f"Enter a number of days from 1 to {remaining}."
        return None

    def apply(values: dict[str, Any]) -> object:
        if problem := validate(values):
            return Refuse("Pass Days", problem)
        days = values["days"]

        def play(source: Callable[[], random.Random]) -> Refuse | None:
            if problem := validate(values):
                return Refuse("Pass Days", problem)
            seasons.pass_days(saga, days, source())
            return None

        if not entered_dice.offered(saga, seat_sends=False):
            return play(chance.source)

        def trial(rng: random.Random) -> None:
            seasons.pass_days(deepcopy(saga), days, rng)

        if entered_dice.every(saga, seat_sends=False):
            return season_dice.every_die(trial, play, chance.source)
        return season_dice.ask(trial, play, chance.source)

    return Form(
        "Pass Days",
        fields,
        apply,
        validate=validate,
        save_label="Pass Days",
        help_id="pass-days",
    )


# ---------------------------------------------------------------- choosing


def _one_of[T](
    title: str,
    entries: list[T],
    label: Callable[[T], str],
    then: Callable[[T], Command],
    *,
    picker: str,
) -> Command:
    """`then` the only entry, or the one chosen from a list (`picker` its
    id, Choose.picker)."""
    if len(entries) == 1:
        return then(entries[0])
    return Choose(
        title,
        lambda: [Choice(label(e), i) for i, e in enumerate(entries)],
        lambda index: then(entries[index]),
        kind=PickerKind.RECORD,
        picker=picker,
    )


# ------------------------------------------------------------- the covenant


def restore(saga: Saga, covenant: Covenant) -> Command:
    """Bring back a departed Magus or Companion: still on their sheet,
    they start counting as an inhabitant again."""
    kinds = [
        kind
        for kind in covenfolk.AUTO_KINDS
        if inh.departed_entries_for_kind(saga, covenant, kind)
    ]
    entries = [
        (kind, entry)
        for kind in kinds
        for entry in inh.departed_entries_for_kind(saga, covenant, kind)
    ]
    if not entries:
        return Refuse("Restore", "No departed Magi or Companions to restore.")
    who = (
        value_of(inh.KIND_SINGULAR, kinds[0])
        if len(kinds) == 1
        else "Magus or Companion"
    )

    def label(pair: tuple[str, covenfolk.InhabitantEntry]) -> str:
        kind, entry = pair
        name = escape(entry.name) or "(unnamed)"
        return (
            name if len(kinds) == 1 else f"{name} ({value_of(inh.KIND_SINGULAR, kind)})"
        )

    def choose(pair: tuple[str, covenfolk.InhabitantEntry]) -> None:
        _, entry = pair
        if entry.record is not None:
            entry.record.departed = False

    return Choose(
        f"Restore which {who}?",
        lambda: [
            Choice(label(pair), i, facets=((KIND, value_of(inh.KIND_TITLES, pair[0])),))
            for i, pair in enumerate(entries)
        ],
        lambda index: choose(entries[index]),
        kind=PickerKind.RECORD,
        picker="restore_departed",
    )


def improve_fields(source: IncomeSource) -> list[DialogField]:
    return [
        DialogField("name", "Name", "info", source.name or "(unnamed)"),
        DialogField("current", "Current Income", "info", str(source.current_income)),
        DialogField(
            "effect",
            "Annual Improvement Effect",
            "select",
            "Status Quo",
            options=pairs(INCOME_EFFECTS),
            required=True,
        ),
        # A Note is a sentence or two: shown under its label, wrapped.
        DialogField(
            "note",
            "Note",
            "info",
            "" if source.note.strip() else "(none)",
            hint=escape(source.note.strip()),
        ),
        *magic_fields(),
    ]


def magic_fields() -> list[DialogField]:
    """Whether the year's change is the magi's doing, and the wealth the
    magic makes a year (Covenants pp. 57-58)."""
    return [
        DialogField(
            "magic",
            "Improved by magic",
            "check",
            False,
            hint="The storyguide picks the Effect the magic merits (Covenants "
            "pp. 57-58; City & Guild p. 130 has ways magic makes a profit).",
        ),
        DialogField(
            "made",
            "Pounds the magic makes yearly",
            "optint",
            None,
            placeholder="(the gain: Projected less Current)",
            show_if=lambda v: bool(v.get("magic")),
        ),
    ]


def magic_made(current: int, values: dict[str, Any]) -> int:
    """The wealth an improvement by magic makes a year: as typed, else the
    income it adds."""
    effect = values.get("effect") or "Status Quo"
    typed = values.get("made")
    if typed is not None:
        return max(0, int(typed))
    return max(0, eco.projected_income(current, effect) - current)


def improve_live(
    source: IncomeSource, magic_limit: tuple[int, int] | None = None
) -> Callable[[dict[str, Any]], str]:
    """The Multiplier and Projected Income; with magic ticked, the wealth it
    makes against `magic_limit` (the covenant's limit and its magi)."""

    def live(values: dict[str, Any]) -> str:
        effect = values.get("effect") or "Status Quo"
        text = (
            f"Income Multiplier {eco.income_multiplier_text(effect)}. "
            f"Projected Income {eco.projected_income(source.current_income, effect)}"
        )
        if values.get("magic") and magic_limit is not None:
            made = magic_made(source.current_income, values)
            text += ". " + eco.magic_wealth_text(made, *magic_limit)
        return text

    return live


def improve_form(
    saga: Saga, source: IncomeSource, covenant: Covenant | None = None
) -> Form:
    """Manually simulate a year's Income Modification: choosing an Effect
    shows the Multiplier and Projected Income (and, improved by magic, the
    Tribunals' limit on wealth made by magic); Commit asks to confirm."""
    name = escape(source.name or "this source of income")
    limit = (
        (eco.magic_limit(saga, covenant), eco.magi_count(saga, covenant))
        if covenant is not None
        else None
    )

    def apply(values: dict[str, Any]) -> Confirm:
        current = source.current_income
        effect = values["effect"]
        projected = eco.projected_income(current, effect)

        def update() -> None:
            source.income = projected
            source.note = eco.improvement_note(
                saga.current_year,
                source.name,
                effect,
                current,
                projected,
                magic=bool(values.get("magic")),
            )

        return Confirm(
            f"Update {name}'s income from {current} to {projected}?",
            update,
            yes_label="Update",
        )

    return Form(
        f"Improve {name}",
        lambda: improve_fields(source),
        apply,
        live=improve_live(source, limit),
        save_label="Commit",
    )


def improve(saga: Saga, covenant: Covenant, row: int | None = None) -> Command:
    """Improve a source of income: the one chosen in the Income list
    (`row`), or asked for."""
    sources = covenant.economics.income_sources
    if not sources:
        return Refuse("Improve Income", "No sources of income to improve.")
    if row is not None and 0 <= row < len(sources):
        return improve_form(saga, sources[row], covenant)
    return _one_of(
        "Improve which source of income?",
        list(sources),
        lambda s: escape(s.name) or "(unnamed)",
        lambda s: improve_form(saga, s, covenant),
        picker="improve_income",
    )


def research_bonuses(saga: Saga, covenant: Covenant) -> Command:
    """Set up the covenant library's research bonuses, a subject at a
    time."""
    return library_forms.research_walkthrough(saga, covenant)


# ------------------------------------------------------------- the character


#: A traditions form's check for a tradition is keyed by this and its id.
TRADITION_KEY = "tradition-"


def character_traditions_fields(saga: Saga, character: Character) -> list[DialogField]:
    """A tick for each tradition the character could belong to: those the
    character can join, and those already held."""
    choices = {t.id: t for t in traditions.joinable(saga, character, on_sheet=True)}
    choices.update(
        (t.id, t) for t in traditions.of(character) if t.id in character.traditions
    )
    return [
        *_sihr_realm_field(character),
        *(
            DialogField(
                TRADITION_KEY + t.id,
                f"{t.name} ({t.source})",
                "check",
                t.id in character.traditions,
            )
            for t in choices.values()
        ),
    ]


def _sihr_realm_field(character: Character) -> list[DialogField]:
    """The realm of a sahir's Sihr, for one who has the Ability: Magic is
    its most common form (The Cradle and the Crescent p. 47)."""
    if not any(a.name == hc.SIHR for a in character.abilities):
        return []
    return [
        DialogField(
            "sihr_realm",
            "Realm of Sihr",
            "select",
            character.sihr_realm or "Magic",
            options=pairs(("Magic", *hc.SIHR_VERSIONS)),
            hint="Reads the aura for summoning; the Solomonic arts stay Magic.",
        )
    ]


def apply_character_traditions(
    character: Character, values: dict[str, Any]
) -> Form | list[str]:
    """Join or leave each tradition listed; an Ability of a tradition left
    stays, in the Abilities chapter. A tradition left asks first which of
    the Virtues and Flaws it gave come off the sheet (leave_tradition),
    changing nothing until answered. A tradition joined brings what its
    membership requires and a Gifted member's Opening (creation_tradition.join)."""
    after = _traditions_after(character, values)
    return leave_tradition.leave_then(
        character, after, lambda: _change_traditions(character, values, after)
    )


def _traditions_after(character: Character, values: dict[str, Any]) -> list[str]:
    """The traditions the form leaves the character in: those it didn't
    list, then those ticked."""
    listed = {
        k.removeprefix(TRADITION_KEY) for k in values if k.startswith(TRADITION_KEY)
    }
    ticked = [
        k.removeprefix(TRADITION_KEY)
        for k, on in values.items()
        if k.startswith(TRADITION_KEY) and on
    ]
    kept = [i for i in character.traditions if i not in listed]
    return kept + [i for i in ticked if i not in kept]


def _change_traditions(
    character: Character, values: dict[str, Any], after: list[str]
) -> list[str]:
    if "sihr_realm" in values:
        realm = values["sihr_realm"]
        character.sihr_realm = "" if realm == "Magic" else realm
    joined = [i for i in after if i not in character.traditions]
    character.traditions = after
    told: list[str] = []
    for tradition_id in joined:
        added = creation_tradition.join(character, tradition_id)
        if added:
            told.append(f"Joining brings {', '.join(escape(a) for a in added)}.")
        if creation_tradition.gifted(character):
            told.append(
                "A Gifted member's Gift is Opened by a Gifted master of the tradition: "
                "plan Open a student's Gift to a tradition for them (Hedge Magic "
                "Revised p. 7)."
            )
    return notes(*told)


def character_traditions(saga: Saga, character: Character) -> Form:
    """Choose the non-Hermetic traditions the character belongs to: each
    one's Arts and Abilities get a chapter of their own."""
    return Form(
        "Traditions",
        lambda: character_traditions_fields(saga, character),
        lambda values: apply_character_traditions(character, values),
    )


def lab_text_access_fields(saga: Saga, character: Character) -> list[DialogField]:
    """Whose raw Lab Texts a magus reads: an author -- a magus of the saga,
    or a name typed for one outside it --, the level he reads them to (0
    forgets the author) and how he came to. Choosing an author he already
    reads fills in what is recorded."""
    magi = lt.author_options(saga, character)
    known = dict(lt.access_rows(saga, character))
    outside = [key for key in known if saga.character(key) is None]

    def recorded(values: dict[str, Any]) -> dict[str, Any]:
        access = character.lab_text_access.get(values.get("author") or "")
        if access is None:
            return {}
        return {"level": access.level, "via": access.via or None}

    return [
        DialogField(
            "_known",
            "Reads now",
            "info",
            "; ".join(known.values()) or "(only their own and general texts)",
        ),
        DialogField(
            "author",
            "Author",
            "select",
            None,
            options=magi,
            allow_blank=True,
            placeholder="(a magus of the saga)",
            fills=recorded,
        ),
        DialogField(
            "name",
            "or an author outside it",
            "text",
            outside[0] if len(outside) == 1 and not magi else "",
            show_if=lambda values: not values.get("author"),
        ),
        DialogField(
            "level",
            "Reads to level",
            "int",
            0,
            hint="0 forgets this author. A text above the level needs more decoding.",
        ),
        DialogField(
            "via",
            "How",
            "select",
            None,
            options=[("Decoded", "decoded"), ("Taught", "taught")],
            allow_blank=True,
            placeholder="(not recorded)",
        ),
    ]


def _access_author(values: dict[str, Any]) -> str:
    return values.get("author") or (values.get("name") or "").strip()


def lab_text_access_problem(values: dict[str, Any]) -> str | None:
    if not _access_author(values):
        return "Choose the author, or type the name of one outside the saga."
    if values["level"] < 0:
        return "Level can't be negative."
    return None


def lab_text_access(saga: Saga, character: Character) -> Form:
    """Set whose raw Lab Texts the magus reads, and to what level: an
    author's entry is added, changed, or -- at level 0 -- removed."""

    def apply(values: dict[str, Any]) -> None:
        author, level = _access_author(values), values["level"]
        if level > 0:
            character.lab_text_access[author] = LabTextAccess(
                level, values.get("via") or ""
            )
        else:
            character.lab_text_access.pop(author, None)

    return Form(
        f"Lab Texts {escape(character.name)} reads",
        lambda: lab_text_access_fields(saga, character),
        apply,
        validate=lab_text_access_problem,
    )


# ------------------------------------------------------------ the laboratory


def ritual_texts(saga: Saga, lab: Laboratory) -> list[Book]:
    """The laboratory's Longevity Ritual Lab Texts."""
    return [
        b
        for b in lt.texts_of(saga, "laboratory", lab.id)
        if lt.kind(b) == TEXT_LONGEVITY
    ]


def ritual_again_fields(saga: Saga, magus: Character, text: Book) -> list[DialogField]:
    """The fields of the form that performs a Longevity Ritual again: the
    text and who performs it, the Arts of the vis and whose it is."""
    return [
        DialogField("_text", "Lab Text", "info", text.name),
        DialogField("_by", "Performed by", "info", magus.name),
        longevity_fields.vis_field(saga, "vis_art", "Creo"),
        longevity_fields.mix_field(saga, {}),
        DialogField(
            "vis_from",
            "Vis from",
            "select",
            "laboratory",
            options=[
                ("The laboratory's raw vis", "laboratory"),
                (f"{magus.name}'s raw vis", "character"),
                ("The covenant's vis stores", "covenant"),
            ],
        ),
    ]


def ritual_again_checks(
    saga: Saga, magus: Character, lab: Laboratory, text: Book
) -> tuple[Callable[[dict[str, Any]], str | None], Callable[[dict[str, Any]], str]]:
    """What the ritual-again form says as it is filled in: the reason it
    can't be done (or None), and the live line with its cost."""

    def check(values: dict[str, Any]):
        return lab_seasons.ritual_again(
            saga,
            magus,
            lab,
            text,
            values.get("vis_art") or "",
            values.get("vis_from") or "laboratory",
            longevity_fields.mix_of(values.get("vis_mix")),
        )

    def problem(values: dict[str, Any]) -> str | None:
        found, _ = check(values)
        return found[0] if found else None

    def live(values: dict[str, Any]) -> str:
        found, again = check(values)
        if again is None:
            return todo(escape(found[0]))
        return (
            f"{longevity_payment.paid_text(again.paid)} vis; "
            f"{escape(again.subject.name)}'s aging rolls -{again.modifier}. "
            "No season is taken."
        )

    return problem, live


def ritual_again_form(
    saga: Saga, magus: Character, lab: Laboratory, text: Book
) -> Form:
    """Perform a Longevity Ritual again from its Lab Text: the vis to pay
    with and whose. It takes no season, so it is done at once."""
    problem, live = ritual_again_checks(saga, magus, lab, text)

    def apply(values: dict[str, Any]) -> Command | list[str]:
        found = seasons.perform_ritual_again(
            saga,
            magus,
            lab,
            text,
            values["vis_art"],
            values["vis_from"],
            longevity_fields.mix_of(values.get("vis_mix")),
        )
        if found:
            return Refuse("Perform the Longevity Ritual again", escape(found[0]))
        return notes(f"{escape(text.ritual_subject)}'s ritual is renewed.")

    return Form(
        "Perform the Longevity Ritual again",
        lambda: ritual_again_fields(saga, magus, text),
        apply,
        validate=problem,
        live=live,
        save_label="Perform",
    )


def perform_ritual(
    saga: Saga, lab: Laboratory, chosen_book: str | None = None
) -> Command:
    texts = ritual_texts(saga, lab)
    if not texts:
        return Refuse("Perform Ritual", "No Longevity Ritual texts here.")
    magus = saga.character(lab.owner_id)
    if magus is None:
        return Refuse(
            "Perform Ritual", "The laboratory has no owner to perform the ritual."
        )
    chosen = next((b for b in texts if b.id == chosen_book), None)
    if chosen is not None:
        return ritual_again_form(saga, magus, lab, chosen)
    return _one_of(
        "Perform which Longevity Ritual again?",
        texts,
        lambda b: escape(b.name),
        lambda b: ritual_again_form(saga, magus, lab, b),
        picker="longevity_ritual_again",
    )


# --------------------------------------------------------------- New


def default_magus(page: Page) -> str | None:
    """The magus on show, or the laboratory's owner, if they have no
    Familiar yet: Bind Familiar's first choice."""
    magus = familiar_binder(page)
    return magus.id if magus is not None else None


def covenant_id(page: Page) -> str | None:
    return page.covenant.id if page.covenant is not None else None


def record_command(page: Page) -> Command:
    record = page.creation_record()
    if record is None:
        return Refuse("In Creation / In Play", "Nothing here has a creation mode.")
    return toggle_mode(page.saga, record)


def export_cult(saga: Saga, folder: Path) -> Form | Refuse:
    """Export one of the saga's own Mystery Cults to a file Import reads
    back into another saga (A Mystery Cult)."""
    if not saga.custom_cults:
        return Refuse(
            "Export a Cult",
            "The saga has no Mystery Cult of its own: add one on Saga Content.",
        )

    def chosen(values: dict[str, Any]) -> MysteryCult:
        return next(
            (c for c in saga.custom_cults if c.id == values.get("cult")),
            saga.custom_cults[0],
        )

    def path_of(values: dict[str, Any]) -> Path:
        """The file typed, or with nothing typed one named after the cult."""
        return typed_file(
            typed_name(values.get("file")) or cult_transfer.file_name(chosen(values)),
            folder,
            cult_transfer.SUFFIX,
            keep=(".json",),
        )

    def problem(values: dict[str, Any]) -> str | None:
        return folder_problem(values, folder, path_of(values))

    def apply(values: dict[str, Any]) -> Command | list[str]:
        cult = chosen(values)
        path = path_of(values)
        try:
            cult_transfer.export_to(path, cult)
        except OSError as problem:
            return Refuse(
                "Export a Cult",
                f"Couldn't write {escape(path.name)}: {escape(str(problem))}",
            )
        return notes(f"Exported {escape(cult.name)} to {escape(str(path))}.")

    return Form(
        "Export a Cult",
        lambda: [
            DialogField(
                "cult",
                "Cult",
                "select",
                saga.custom_cults[0].id,
                options=[(escape(c.name), c.id) for c in saga.custom_cults],
            ),
            DialogField(
                "file",
                "File",
                "text",
                "",
                placeholder="(named after the cult)",
                hint="Its Lore, degrees, Scripts and their components. Import it "
                "into another saga with Import, A Mystery Cult.",
            ),
        ],
        apply,
        validate=problem,
        live=lambda values: "" if problem(values) else writes_line(path_of(values)),
        save_label="Export",
        help_id="import-data",
    )


def export_saga(saga: Saga, folder: Path) -> Form:
    """Export the whole saga to a file Import reads back (A Whole Saga)."""

    # Worked out once a form, not on each change of the File typed.
    @cache
    def carries() -> bool:
        return transfer.carries_pictures(transfer.saga_export(saga))

    def apply(values: dict[str, Any]) -> Command | list[str]:
        path = export_path(values, folder)
        try:
            written = transfer.export_saga_to(path, saga)
        except OSError as problem:
            target = transfer.export_target(path, carries())
            return Refuse(
                "Export Saga",
                f"Couldn't write {escape(target.name)}: {escape(str(problem))}",
            )
        return notes(f"Exported {escape(saga.name)} to {escape(str(written))}.")

    return Form(
        f"Export {escape(saga.name)}",
        lambda: [
            DialogField(
                "_what",
                "Exporting",
                "info",
                f"Saga: {saga.name} ({_saga_count(saga)})",
            ),
            DialogField(
                "file",
                "File",
                "text",
                str(folder / transfer.saga_file_name(saga)),
                hint="Every covenant, laboratory, character and familiar, with books, "
                "devices, spells and house rules. Import it with Import, A Whole "
                "Saga.",
            ),
        ],
        apply,
        validate=lambda values: export_problem(values, folder),
        live=lambda values: export_live(values, folder, carries()),
        save_label="Export",
    )


def _saga_count(saga: Saga) -> str:
    """ "1 covenant, 2 laboratories, 5 characters, 12 books"."""
    return ", ".join(
        f"{len(found)} {one if len(found) == 1 else many}"
        for found, one, many in (
            (saga.covenants, "covenant", "covenants"),
            (saga.laboratories, "laboratory", "laboratories"),
            (saga.characters, "character", "characters"),
            (saga.books, "book", "books"),
        )
    )


def export_command(page: Page) -> Command:
    record = page.record_to_export()
    if record is None:
        return Refuse("Export", "Nothing here to export.")
    return export_record(page.saga, record, storage.exports_dir())


def markdown_command(page: Page) -> Command:
    return markdown_forms.export_markdown(
        page.saga, page.record_to_delete(), storage.exports_dir()
    )


def pack_command(page: Page) -> Command:
    return packs.export_pack(page.saga, storage.exports_dir())


def update_command(page: Page) -> Command:
    record = page.record_to_export()
    if record is None:
        return Refuse("Update from a File", "Nothing here to update.")
    return import_forms.update_record(page.saga, record)


def on_session(page: Page, step: Callable[[Saga, Session], Command]) -> Command:
    """`step` for the Session on show on its own page, or chosen in the
    Sessions list."""
    if page.session is not None:
        return step(page.saga, page.session)
    shown = sessions.in_order(page.saga)
    row = page.chosen_row(SESSIONS_SECTION)
    if row is None or not 0 <= row < len(shown):
        return Refuse("Sessions", "Choose a Session first.")
    return step(page.saga, shown[row])


def needs[T](
    get: Callable[[Page], T | None], build: Callable[[Saga, T], Command]
) -> Callable[[Page], Command]:
    def run(page: Page) -> Command:
        record = get(page)
        if record is None:
            return Refuse("More", "That isn't available here.")
        return build(page.saga, record)

    return run


def import_command(page: Page) -> Command:
    return import_forms.import_data(
        page.saga, page.covenant if page.kind == NodeKind.COVENANT else None
    )


def covenant(page: Page) -> Covenant | None:
    return page.covenant


def neighbour(page: Page) -> Neighbour | None:
    return page.neighbour


def character(page: Page) -> Character | None:
    return page.character


def sheet_roll_step(page: Page) -> Command:
    """Roll from the sheet: the chosen Ability, else the chosen
    Characteristic (the rows the page knows); with neither, the form asks
    for both."""
    character = page.character
    if character is None:
        return Refuse("Roll", "That isn't available here.")
    problem = sheet_roll_forms.why_not_roll_here(page.saga, character)
    if problem:
        return Refuse("Roll", escape(problem))
    ability, characteristic = "", ""
    row = page.chosen_row(sheet_roll_forms.ABILITIES)
    if row is not None and 0 <= row < len(character.abilities):
        ability = character.abilities[row].name
    row = page.chosen_row(sheet_roll_forms.CHARACTERISTICS)
    if not ability and row is not None and 0 <= row < len(ROLL_CHARACTERISTICS):
        characteristic = ROLL_CHARACTERISTICS[row]
    return sheet_roll_forms.roll_form(
        page.saga, character, ability=ability, characteristic=characteristic
    )


def on_agent(
    build: Callable[[Page, Character, int], Command],
) -> Callable[[Page], Command]:
    """A More command on the Agents list's chosen agent."""

    def run(page: Page) -> Command:
        row = page.chosen_row(AGENTS_SECTION)
        if page.character is None or row is None:
            return Refuse("More", "Choose an agent first.")
        return build(page, page.character, row)

    return run


def interests_command(page: Page, names: Mapping[str, str]) -> Command:
    """Edit Interests: `names` the label of each action an interest brings."""
    if page.character is not None:
        return interests_forms.interests_form(page.saga, page.character, names)
    if page.covenant is not None:
        return interests_forms.covenant_interests_form(page.saga, page.covenant, names)
    return Refuse("Interests", "That isn't available here.")


def found_command(page: Page) -> Command:
    record = page.record_to_delete()
    if not isinstance(record, Neighbour) or not places.is_ruin(record):
        return Refuse(
            "Found a Covenant Here", "Only a ruined covenant's site can be refounded."
        )
    return ruins.found_form(page.saga, record)


def begin_command(page: Page) -> Command:
    record = page.record_to_delete()
    if not isinstance(record, Neighbour) or not stories.is_dormant(record):
        return Refuse("Begin This Story", "Only a dormant story can be begun.")
    return stories.begin_command(page.saga, record)


def take_up_command(page: Page) -> Command:
    record = page.record_to_delete()
    if not stories.is_story(record):
        return Refuse(story_chapters.TAKE_UP, "Only a story under way is taken up.")
    return story_chapters.take_up(page.saga, record)


def resolve_command(page: Page) -> Command:
    record = page.record_to_delete()
    if not stories.is_story(record):
        return Refuse(story_chapters.RESOLVE, "Only a story is resolved.")
    return story_chapters.resolve_command(page.saga, record)


def delay_command(page: Page) -> Command:
    record = page.record_to_delete()
    if (
        not stories.is_story(record)
        or not stories.moves_on_its_own(record)
        or stories.is_dormant(record)
    ):
        return Refuse(
            stories.DELAY_TITLE, "Only a story moving on its own can be delayed."
        )
    assert isinstance(record, Neighbour)
    return stories.delay_form(page.saga, record)


def arms_command(page: Page) -> Command:
    record = page.record_to_delete()
    if record is None or not arms.bears_arms(record):
        return Refuse("Arms", "Only a covenant, lord, town or faction bears arms.")
    return arms.arms_form(record)


#: The first steps of the page's actions that aren't More's or New's
#: (registry.STEPS has those).
OTHER_STEPS: dict[str, Callable[[Page], Command]] = {
    "edit_saga": lambda page: creation_forms.saga_details_form(page.saga),
}
