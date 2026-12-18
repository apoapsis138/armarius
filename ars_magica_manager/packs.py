"""Content packs: a part of a saga's world (its Tribunals, covenants,
characters, places, neighbours and calendar) written to a file, to
populate another saga or start a new one.

A pack is an export (transfer.py) of the kind "pack": the same small
saga, so reading one runs the save's migrations and importing one uses
the same plan. Importing a pack differs from importing a record in one
way: a covenant, character, laboratory, neighbour or Tribunal the saga
already has one of the same name is matched rather than added beside it,
so a pack can be imported again, or over a saga that already holds part
of it, without doubling anything.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from dataclasses import fields as record_fields
from pathlib import Path
from typing import Any

from . import (
    DATA_DIR,
    handout_access,
    places,
    shapes,
    sourcebooks,
    storage,
    stories,
    transfer,
    tribunals,
)
from .commands import Form, Refuse, notes
from .files import names_a_folder, typed_name, write_atomic
from .form_spec import DialogField
from .markup import escape, todo
from .models import (
    Character,
    Covenant,
    Creature,
    Handout,
    Neighbour,
    Saga,
    Tribunal,
)
from .neighbours import kind_of
from .rules import sites
from .story_kinds import OLD_THREAT, STORY, moved_threat

PACK = transfer.PACK


def _places_round(saga: Saga, ids: set[str]) -> set[str]:
    """`ids` with every place they sit in, however far out, and every
    place inside them, however deep."""
    found = set(ids)
    for place_id in ids:
        record = sites.place(saga, place_id)
        if record is None:
            continue
        found |= {p.id for p in places.inside_of(saga, record)}
        found |= places.within(saga, record)
    return found


def _travels_by(covenant: Covenant) -> set[str]:
    """The Places on a covenant's stops, its route and its ships' stops."""
    return {
        *(s.place_id for s in covenant.stops),
        *(s.place_id for s in covenant.route),
        *(
            s.place_id
            for record in covenant.possessions
            if record.ship is not None
            for s in record.ship.stops
        ),
    }


def contents(
    saga: Saga, tribunals: list[Tribunal], covenants: list[Covenant]
) -> tuple[list[Covenant], list[Neighbour]]:
    """What the chosen Tribunals and covenants take with them: every
    covenant of each Tribunal, then the places their covenants sit in
    (and the places round them), whoever sits in those places, and every
    neighbour that holds an attitude toward or a link to one of the
    covenants."""
    chosen_ids = {t.id for t in tribunals}
    members = [c for c in saga.covenants if c.tribunal_id in chosen_ids]
    taken = members + [c for c in covenants if c not in members]
    covenant_ids = {c.id for c in taken}
    place_ids = _places_round(
        saga,
        {
            *(c.place_id for c in taken if c.place_id),
            *(place_id for c in taken for place_id in _travels_by(c)),
            *(p.id for c in taken for p in sites.travelling_places(saga, c)),
        },
    )
    found: list[Neighbour] = []
    for neighbour in saga.neighbours:
        if (
            neighbour.id in place_ids
            or neighbour.place_id in place_ids
            or any(a.covenant_id in covenant_ids for a in neighbour.attitudes)
            or any(
                link.kind == "covenants" and link.target_id in covenant_ids
                for link in neighbour.links
            )
        ):
            found.append(neighbour)
    return taken, found


def pack_data(
    saga: Saga,
    name: str,
    tribunals: list[Tribunal],
    covenants: list[Covenant],
    neighbours: list[Neighbour],
    *,
    with_characters: bool = True,
    with_calendar: bool = True,
    with_handouts: bool = True,
    characters_besides: list[Character] | None = None,
    creatures_besides: list[Creature] | None = None,
) -> dict[str, Any]:
    """The pack of the chosen records as JSON-ready data: the Tribunals,
    each with its covenants, and the covenants, each with the places and
    neighbours round it (contents()); then the neighbours chosen besides,
    with the places they sit in. `with_characters` adds the covenants'
    characters and laboratories and each Tribunal's officers;
    `with_calendar` the calendar entries of the covenants and the saga's
    own; `with_handouts` the written Handouts of what it takes (handouts_of);
    `characters_besides` adds characters who belong to no covenant
    taken (a wandering magus), and `creatures_besides` creatures found
    nowhere it takes (a book's bestiary)."""
    taken, round_them = contents(saga, tribunals, covenants)
    own_places = _places_round(saga, {n.place_id for n in neighbours if n.place_id})
    wanted = {n.id for n in [*round_them, *neighbours]} | own_places
    covenant_ids = {c.id for c in taken}
    characters, labs = [], []
    if with_characters:
        officers = {
            officer for t in tribunals for officer in (t.praeco_id, t.quaesitor_id)
        }
        characters = [
            c
            for c in saga.characters
            if c.covenant_id in covenant_ids or c.id in officers
        ]
        labs = [lab for lab in saga.laboratories if lab.covenant_id in covenant_ids]
        characters += [c for c in characters_besides or [] if c not in characters]
    calendar = (
        [
            entry
            for entry in saga.calendar
            if entry.covenant_id is None or entry.covenant_id in covenant_ids
        ]
        if with_calendar
        else []
    )
    tribunal_ids = {t.id for t in tribunals} | {
        c.tribunal_id for c in taken if c.tribunal_id
    }
    held = [n for n in saga.neighbours if n.id in wanted]
    written = handouts_of(saga, taken, characters, held) if with_handouts else []
    return transfer.bundle_data(
        saga,
        PACK,
        name,
        covenants=taken,
        characters=characters,
        laboratories=labs,
        tribunals=[t for t in saga.tribunals if t.id in tribunal_ids],
        neighbours=held,
        calendar=calendar,
        creatures=[
            *(found := creatures_round(saga, taken, held)),
            *(c for c in creatures_besides or [] if c not in found),
        ],
        handouts=written,
    )


def handouts_of(
    saga: Saga,
    covenants: list[Covenant],
    characters: list[Character],
    neighbours: list[Neighbour],
) -> list[Handout]:
    """The written Handouts a pack takes: those found by a character it
    takes, found at a place it takes, or of a story it takes (or one
    told before stories were records, in a covenant it takes). Only the
    storyguide's written ones (handout_access.exported): a pack carries no
    Player's page, and no Player (ADR 0038)."""
    people = {c.id for c in characters}
    places_taken = {n.id for n in neighbours}
    told = places_taken | {e.id for c in covenants for e in c.diary if e.id}
    return [
        h
        for h in handout_access.exported(saga.handouts)
        if (
            (h.found_by_id and h.found_by_id in people)
            or (h.place_id and h.place_id in places_taken)
            or (h.story_id and h.story_id in told)
        )
    ]


def creatures_round(
    saga: Saga, covenants: list[Covenant], neighbours: list[Neighbour]
) -> list[Creature]:
    """The creatures a pack takes: those found at its places, those that
    link to its covenants, places or neighbours, those they link to, and
    the members of its factions."""
    ids = {c.id for c in covenants} | {n.id for n in neighbours}
    linked = {
        link.target_id
        for record in neighbours
        for link in record.links
        if link.kind == "creatures"
    } | {
        str(member.get("who"))[len("creatures:") :]
        for record in neighbours
        for member in record.details.get("roster") or []
        if str(member.get("who")).startswith("creatures:")
    }
    return [
        c
        for c in saga.creatures
        if c.place_id in ids
        or c.id in linked
        or any(link.target_id in ids for link in c.links)
    ]


def write(path: Path, data: dict[str, Any]) -> Path:
    write_atomic(path, json.dumps(data, indent=2))
    return path


def summary(data: dict[str, Any], tribunals: bool = True) -> str:
    """ "2 Tribunals, 5 covenants, 12 characters, 9 places and neighbours":
    what a pack holds; without the Tribunals' count when not
    `tribunals`."""
    held = data.get("saga") or {}
    counts = (
        (len(held.get("tribunals") or []) if tribunals else 0, "Tribunal", "Tribunals"),
        (len(held.get("covenants") or []), "covenant", "covenants"),
        (len(held.get("characters") or []), "character", "characters"),
        (
            len(held.get("neighbours") or []),
            "place or neighbour",
            "places and neighbours",
        ),
        (len(held.get("creatures") or []), "creature", "creatures"),
        (len(held.get("calendar") or []), "calendar entry", "calendar entries"),
        (len(held.get("handouts") or []), "written Handout", "written Handouts"),
    )
    return ", ".join(f"{n} {one if n == 1 else many}" for n, one, many in counts if n)


# -- the export form --


def _label(neighbour: Neighbour) -> str:
    return f"{kind_of(neighbour).name}: {neighbour.name}"


def tick(kind: str, index: int) -> str:
    """The export form's key for the tick of the `index`th record of a
    kind ("tribunal", "covenant" or "neighbour") in the saga's lists."""
    return f"{kind}_{index}"


def chosen(
    saga: Saga, values: dict[str, Any]
) -> tuple[list[Tribunal], list[Covenant], list[Neighbour]]:
    """The records ticked on the export form."""
    tribunals = [
        t for i, t in enumerate(saga.tribunals) if values.get(tick("tribunal", i))
    ]
    ticked = {t.id for t in tribunals}
    covenants = [
        c
        for i, c in enumerate(saga.covenants)
        if values.get(tick("covenant", i)) and c.tribunal_id not in ticked
    ]
    neighbours = [
        n for i, n in enumerate(saga.neighbours) if values.get(tick("neighbour", i))
    ]
    return tribunals, covenants, neighbours


def file_name(name: str) -> str:
    return f"{storage.slugify(name) or PACK}{transfer.SUFFIX}"


def pack_fields(saga: Saga, folder: Path) -> list[DialogField]:
    """Export Pack: its name and file, then a tick for each Tribunal (with
    everything in it), each covenant not in a ticked Tribunal, and each
    place and neighbour."""
    fields = [
        DialogField("name", "Pack name", "text", f"{saga.name} pack", required=True),
        DialogField(
            "introduction",
            "Introduction",
            "area",
            "",
            hint="Optional: a few paragraphs on what the pack sets up, shown "
            "under it in Start from a pack. A blank line starts a paragraph.",
        ),
        DialogField(
            "file",
            "File",
            "text",
            str(folder / file_name(f"{saga.name} pack")),
            hint="Import it into another saga with Import, A Content Pack, or "
            "start a new saga from it.",
        ),
        DialogField(
            "characters",
            "With their characters",
            "check",
            True,
            hint="The covenants' characters and laboratories, and each "
            "Tribunal's Praeco and Presiding Quaesitor.",
        ),
        DialogField(
            "calendar",
            "With the calendar",
            "check",
            True,
            hint="The covenants' calendar entries, and the saga's own.",
        ),
        DialogField(
            "handouts",
            "With the written Handouts",
            "check",
            True,
            hint="Those found by its characters or at its places, and those of "
            "its covenants' stories.",
        ),
    ]
    for index, tribunal in enumerate(saga.tribunals):
        count = sum(1 for c in saga.covenants if c.tribunal_id == tribunal.id)
        fields.append(
            DialogField(
                tick("tribunal", index),
                f"Tribunal: {tribunal.name}",
                "check",
                False,
                hint=(
                    f"With its {count} covenant{'' if count == 1 else 's'}, "
                    "their places and neighbours."
                    if count
                    else "It has no covenants yet."
                ),
            )
        )

    def outside(tribunal_id: str | None) -> Callable[[dict[str, Any]], bool]:
        index = next(
            (i for i, t in enumerate(saga.tribunals) if t.id == tribunal_id), None
        )
        if index is None:
            return lambda _values: True
        return lambda values: not values.get(tick("tribunal", index))

    for index, covenant in enumerate(saga.covenants):
        fields.append(
            DialogField(
                tick("covenant", index),
                f"Covenant: {covenant.name}",
                "check",
                False,
                show_if=outside(covenant.tribunal_id),
            )
        )
    for index, neighbour in enumerate(saga.neighbours):
        fields.append(
            DialogField(tick("neighbour", index), _label(neighbour), "check", False)
        )
    return fields


def _path(values: dict[str, Any], folder: Path) -> Path:
    """The form's file, in `folder` if it names none, with the export
    suffix if it has none."""
    return transfer.export_file(values.get("file") or "", folder)


def _typed(values: dict[str, Any]) -> str:
    return typed_name(values.get("file"))


def problem(saga: Saga, values: dict[str, Any], folder: Path) -> str | None:
    if not any(chosen(saga, values)):
        return "Tick what the pack holds: a Tribunal, a covenant or a neighbour."
    if not _typed(values):
        return "Give the file to write."
    if names_a_folder(_typed(values), folder, _path(values, folder)):
        return "That is a folder: add a file name."
    return None


def live(saga: Saga, values: dict[str, Any], folder: Path) -> str:
    if not any(chosen(saga, values)):
        return ""
    data = _data(saga, values)
    # The zip it writes when its Tribunals have maps (write_export).
    path = transfer.export_target(
        _path(values, folder), transfer.carries_pictures(data)
    )
    line = f"Holds {escape(summary(data))}."
    if _typed(values) and path.is_file():
        return f"{line} {todo(f'{escape(path.name)} exists: it will be replaced.')}"
    return line


def _data(saga: Saga, values: dict[str, Any]) -> dict[str, Any]:
    tribunals, covenants, neighbours = chosen(saga, values)
    data = pack_data(
        saga,
        (values.get("name") or "").strip() or f"{saga.name} pack",
        tribunals,
        covenants,
        neighbours,
        with_characters=bool(values.get("characters")),
        with_calendar=bool(values.get("calendar")),
        with_handouts=bool(values.get("handouts")),
    )
    introduction = (values.get("introduction") or "").strip()
    return {**data, transfer.INTRODUCTION: introduction} if introduction else data


def export_pack(
    saga: Saga,
    folder: Path,
) -> Form:
    """Export Pack: write the ticked records, and what goes with them, to
    a pack."""

    def apply(values: dict[str, Any]) -> Any:
        data = _data(saga, values)
        path = _path(values, folder)
        try:
            # A zip with its maps when its Tribunals have pictures.
            written = transfer.write_export(path, data)
        except OSError as problem_:
            target = transfer.export_target(path, transfer.carries_pictures(data))
            return Refuse(
                "Export Pack",
                f"Couldn't write {escape(target.name)}: {escape(str(problem_))}",
            )
        return notes(
            f"Exported {escape(data['name'])} ({escape(summary(data))}) to "
            f"{escape(str(written))}."
        )

    return Form(
        "Export Pack",
        lambda: pack_fields(saga, folder),
        apply,
        validate=lambda values: problem(saga, values, folder),
        live=lambda values: live(saga, values, folder),
        save_label="Export",
        help_id="export-pack",
    )


# -- choosing what a pack imports --


@dataclass(frozen=True)
class Group:
    """A part of a pack the importer can leave out: its tick's key and
    label, what it holds in words, and how many records of it a pack's
    data holds (for the tick's hint)."""

    key: str
    label: str
    hint: str
    count: Callable[[dict[str, Any]], int]


def _held(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return list((data.get("saga") or {}).get(key) or [])


def _is_place(neighbour: dict[str, Any]) -> bool:
    return neighbour.get("kind") == sites.PLACE


#: The pack key holding the sketch of each magus a book describes but
#: prints no stat block for, whose stats the pack generated
#: (book_packs.generated): {character id: the character as a sketch}.
GENERATED = "generated"
#: What a generated magus's Biography says after the book's title.
NO_STAT_BLOCK = " prints no stat block for this magus. "
#: What a generated magus's sheet and the import form say of the stats.
INFERRED = (
    "These stats are not an official write-up: they are inferred from the "
    "book's description by the creation rules."
)


#: What a pack holds beyond its Tribunals and covenants, each a tick on
#: the import form. The Tribunals and covenants always come: they are
#: what the rest hangs on. A dict of predicates, not a class each.
GROUPS: tuple[Group, ...] = (
    Group(
        "people",
        "Their people",
        "The covenants' characters, laboratories and familiars, and each "
        "Tribunal's Praeco and Presiding Quaesitor.",
        lambda data: len(_held(data, "characters")),
    ),
    Group(
        GENERATED,
        "Generated stats for magi",
        f"The magi the book prints no stat block for come with full stats. "
        f"{INFERRED} Untick to bring them in as the book's sketches.",
        lambda data: len(data.get(GENERATED) or {}),
    ),
    Group(
        "places",
        "Places and regiones",
        "The places the covenants sit in, the places round and inside those, "
        "and their regio levels.",
        lambda data: sum(1 for n in _held(data, "neighbours") if _is_place(n)),
    ),
    Group(
        "world",
        "The mundane world",
        "Lords, towns, the Church, universities, factions and threats.",
        lambda data: sum(1 for n in _held(data, "neighbours") if not _is_place(n)),
    ),
    Group(
        "bestiary",
        "The Bestiary",
        "The creatures found in the pack's places and stories, with their stat blocks.",
        lambda data: len(_held(data, "creatures")),
    ),
    Group(
        "code",
        "Code, cases and fines",
        "Each Tribunal's Peripheral Code, docket and fines.",
        lambda data: sum(
            len(t.get("rulings") or []) + len(t.get("cases") or [])
            for t in _held(data, "tribunals")
        ),
    ),
    Group(
        "history",
        "The history",
        "Each Tribunal's and covenant's Diary, and the calendar entries.",
        lambda data: (
            sum(len(t.get("diary") or []) for t in _held(data, "tribunals"))
            + sum(len(c.get("diary") or []) for c in _held(data, "covenants"))
            + len(_held(data, "calendar"))
        ),
    ),
)


#: The pack keys of a book of magi printed at several ages:
#: {character id: [{"label", "age", "character"}]}, {character id: the
#: covenant the book ties them to}, and {character id: the name of the
#: sketch a Tribunal pack holds them as}.
VARIANTS, HOMES, REPLACES = "variants", "homes", "replaces"
#: The import form's key for the year a book of magi's ages count from.
BASE_YEAR = "base_year"
#: The import form's choice that leaves a magus out.
LEAVE_OUT = ""


def is_book_of_magi(data: dict[str, Any]) -> bool:
    """A pack of nothing but magi at their ages, which comes in by that
    choice alone, not a pack where only some people have versions."""
    versions = data.get(VARIANTS)
    return versions is not None and all(
        c["id"] in versions for c in _held(data, "characters")
    )


def variant_key(character_id: str) -> str:
    """The import form's key for which age a magus comes in at."""
    return f"variant_{character_id}"


def variant_fields(data: dict[str, Any], saga: Saga | None) -> list[DialogField]:
    """Who comes in from a book of magi, and at which age: the base year,
    then a choice for each magus, starting on the pack's own age."""
    year = saga.current_year if saga is not None else 1220
    fields = [
        DialogField(
            BASE_YEAR,
            "Base year",
            "int",
            year,
            hint="Each magus's year of birth is this year less the age chosen.",
            required=True,
        )
    ]
    names = {c["id"]: c for c in _held(data, "characters")}
    for key, versions in data[VARIANTS].items():
        held = names[key]
        age = _age(held, data)
        fields.append(
            DialogField(
                variant_key(key),
                escape(str(held.get("name"))),
                "select",
                next((v["label"] for v in versions if v["age"] == age), LEAVE_OUT),
                options=[
                    ("Leave out", LEAVE_OUT),
                    *((f"{v['label']} (age {v['age']})", v["label"]) for v in versions),
                ],
            )
        )
    return fields


def _age(character: dict[str, Any], data: dict[str, Any]) -> int:
    """The age a pack's magus starts on."""
    return int(data.get("year") or 1220) - int(
        character["background"].get("year_born") or 1220
    )


def choose_variants(data: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """`data` with each magus at the version chosen, born that many years
    before the base year, those left out gone, and anyone with only one
    version as they are."""
    year = int(values.get(BASE_YEAR) or 1220)
    magi = is_book_of_magi(data)
    chosen = []
    for held in _held(data, "characters"):
        versions = data[VARIANTS].get(held["id"], [])
        key = variant_key(held["id"])
        if not versions or (key not in values and not magi):
            chosen.append(held)
            continue
        label = values.get(key, LEAVE_OUT)
        version = next((v for v in versions if v["label"] == label), None)
        if version is None:
            continue
        character = deepcopy(version["character"])
        character["background"]["year_born"] = year - int(version["age"])
        chosen.append(character)
    return {**data, "saga": {**data["saga"], "characters": chosen}}


def _replace_sketches(saga: Saga, data: dict[str, Any]) -> list[str]:
    """Each magus who comes in as printed takes over the record a Tribunal
    pack brought for them, generated stats and all, keeping its place in
    the saga."""
    found = []
    for character_id, name in (data.get(REPLACES) or {}).items():
        held = next(
            (c for c in _held(data, "characters") if c["id"] == character_id), None
        )
        sketch = next((c for c in saga.characters if c.name == name), None)
        if held is None or sketch is None:
            continue
        printed = Character.from_dict(
            {
                **deepcopy(held),
                "id": sketch.id,
                "covenant_id": sketch.covenant_id,
                "links": asdict(sketch)["links"],
            }
        )
        saga.characters[saga.characters.index(sketch)] = printed
        found += notes(escape(f"{name} now has the book's printed statistics."))
    return found


def _settle_homes(saga: Saga) -> None:
    """Each magus a book of magi ties to a covenant joins it, once both are
    in the saga, whichever came first."""
    if not saga.overlays:
        return
    covenants = {c.name: c.id for c in saga.covenants}
    for path in sorted(SHIPPED_DIR.glob(f"*{transfer.SUFFIX}")):
        if path.name.removesuffix(transfer.SUFFIX) not in saga.overlays:
            continue
        data = transfer.read(path)
        names = {c["id"]: c["name"] for c in _held(data, "characters")}
        for character_id, home in (data.get(HOMES) or {}).items():
            for character in saga.characters:
                if character.name == names[character_id] and home in covenants:
                    character.covenant_id = character.covenant_id or covenants[home]


def story_key(neighbour_id: str, prefix: str = "") -> str:
    """The import form's key for beginning one of the pack's stories."""
    return f"{prefix}story_{neighbour_id}"


def _is_story(record: dict[str, Any]) -> bool:
    """Whether a pack's neighbour is a story (or a threat, as packs built
    before stories call one)."""
    return moved_threat(record).get("kind") == STORY


def pack_stories(
    data: dict[str, Any], saga: Saga | None = None
) -> list[dict[str, Any]]:
    """The pack's stories that the saga doesn't already have one of the
    same name."""
    had = {n.name.casefold() for n in saga.neighbours} if saga is not None else set()
    return [
        n
        for n in _held(data, "neighbours")
        if _is_story(n) and str(n.get("name") or "").casefold() not in had
    ]


#: The pack key listing the stories whose version in the pack replaces
#: the saga's own (take_story_fields).
TAKE_STORIES = "take_stories"


def take_key(neighbour_id: str) -> str:
    """The import form's key for taking the pack's version of a story."""
    return f"take_{neighbour_id}"


def _stages(record: dict[str, Any]) -> list[Any]:
    return without_random_ids((record.get("details") or {}).get("stages") or [])


def differing_stories(data: dict[str, Any], saga: Saga) -> list[dict[str, Any]]:
    """The pack's stories the saga already has one of the same name of,
    told differently."""
    held = {n.name.casefold(): n for n in saga.neighbours if stories.is_story(n)}
    found = []
    for story in _held(data, "neighbours"):
        own = held.get(str(story.get("name") or "").casefold())
        if (
            _is_story(story)
            and own is not None
            and _stages(story) != _stages(asdict(own))
        ):
            found.append(story)
    return found


def take_story_fields(data: dict[str, Any], saga: Saga) -> list[DialogField]:
    """A choice for each story the saga and the pack tell differently: left
    unticked, the saga keeps its own."""
    return [
        DialogField(
            take_key(story["id"]),
            f"Use this book's {escape(str(story.get('name')))}",
            "check",
            False,
            hint="The saga already has this story, told differently. Ticked, "
            f"this book's {len(_stages(story))} stages replace its own.",
        )
        for story in differing_stories(data, saga)
    ]


def _take_stories(saga: Saga, data: dict[str, Any]) -> None:
    """Replace the saga's telling of each story the importer chose."""
    chosen = set(data.get(TAKE_STORIES) or [])
    for held in _held(data, "neighbours"):
        if held["id"] not in chosen:
            continue
        story = moved_threat(held)
        for neighbour in saga.neighbours:
            if neighbour.name == story.get("name") and neighbour.kind == story.get(
                "kind"
            ):
                neighbour.summary = str(story.get("summary") or "")
                neighbour.details = {
                    **neighbour.details,
                    **deepcopy(story.get("details") or {}),
                    **_lead_by_name(data, story),
                }
                stories.link_typed_lead(saga, neighbour)


def _lead_by_name(data: dict[str, Any], story: dict[str, Any]) -> dict[str, Any]:
    """A pack story's lead as a name to type, where the pack gives it as
    one of its own records ("kind:id"), whose id the saga may not share:
    {} when it names no record of the pack."""
    lead = str((story.get("details") or {}).get(stories.LEAD) or "")
    kind, _, record_id = lead.partition(":")
    named = next((r for r in _held(data, kind) if r.get("id") == record_id), None)
    return {stories.LEAD: str(named.get("name") or "")} if named else {}


def story_fields(
    data: dict[str, Any],
    saga: Saga | None = None,
    *,
    prefix: str = "",
    show_if: Callable[[dict[str, Any]], bool] | None = None,
) -> list[DialogField]:
    """A tick for each of the pack's stories to begin, ticked unless the
    pack has it dormant: one left unticked comes in dormant, to begin
    later, and a tick begins one the pack has dormant."""
    return [
        DialogField(
            story_key(n["id"], prefix),
            f"Begin: {escape(str(n.get('name') or ''))}",
            "check",
            not (n.get("details") or {}).get(stories.DORMANT),
            hint="Unticked, it comes in dormant: Begin This Story, on its "
            "page, starts it later.",
            show_if=show_if,
        )
        for n in pack_stories(data, saga)
    ]


def _with_world(values: dict[str, Any]) -> bool:
    return bool(values.get("world", True))


def import_fields(data: dict[str, Any], saga: Saga | None = None) -> list[DialogField]:
    """Import a Content Pack: a tick for each group the pack holds any
    of, all ticked, then one for each of its stories the saga doesn't
    have, to begin. A group the pack has nothing of isn't asked about."""
    if is_book_of_magi(data):
        return variant_fields(data, saga)
    fields = []
    for group in GROUPS:
        number = group.count(data)
        if not number:
            continue
        fields.append(
            DialogField(
                group.key,
                f"{group.label} ({number})",
                "check",
                True,
                hint=group.hint,
                show_if=_with_people if group.key == GENERATED else None,
            )
        )
    if any(f.key == "world" for f in fields):
        fields += story_fields(data, saga, show_if=_with_world)
        if saga is not None:
            fields += take_story_fields(data, saga)
    if VARIANTS in data:
        fields += variant_fields(data, saga)
    return fields


def _with_people(values: dict[str, Any]) -> bool:
    return bool(values.get("people", True))


#: The pack key listing the stories ticked to begin that the pack has
#: dormant.
BEGIN_STORIES = "begin_stories"


def _begin_stories(saga: Saga, data: dict[str, Any]) -> None:
    """Begin each story ticked to begin, now it is in the saga: its dated
    stages move on from the saga's date as Begin This Story moves them."""
    chosen = set(data.get(BEGIN_STORIES) or [])
    for story in _held(data, "neighbours"):
        if story["id"] not in chosen:
            continue
        for neighbour in saga.neighbours:
            if neighbour.name == story.get("name") and stories.is_dormant(neighbour):
                stories.begin(saga, neighbour)


def _dormant(data: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """`data` with each story left unticked in `values` marked dormant, and
    each one the pack has dormant but ticked there listed to begin once it
    is in the saga (after_import)."""
    answered = [
        n
        for n in _held(data, "neighbours")
        if _is_story(n) and story_key(n["id"]) in values
    ]
    asleep = {n["id"] for n in answered if not values[story_key(n["id"])]}
    woken = [
        n["id"]
        for n in answered
        if n["id"] not in asleep and (n.get("details") or {}).get(stories.DORMANT)
    ]
    if woken:
        data = {**data, BEGIN_STORIES: woken}
    if not asleep:
        return data
    neighbours = [
        {**n, "details": {**(n.get("details") or {}), stories.DORMANT: True}}
        if n["id"] in asleep
        else n
        for n in _held(data, "neighbours")
    ]
    return {**data, "saga": {**data["saga"], "neighbours": neighbours}}


def narrow(data: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """`data` (a pack, from transfer.read) without the groups unticked in
    `values`, as a new dict. A record left out is named in the pack's
    links instead, so the import plan matches what the pack points at
    to the saga's own of that name, or says the link is dropped. With
    the generated stats unticked, each magus the pack stats by inference
    comes in as the book's sketch instead. A story left unticked comes
    in dormant."""
    if VARIANTS in data:
        data = choose_variants(data, values)
        if is_book_of_magi(data):
            return data
    data = _dormant(data, values)
    taken = [
        n["id"] for n in _held(data, "neighbours") if values.get(take_key(n["id"]))
    ]
    if taken:
        data = {**data, TAKE_STORIES: taken}
    out = ("people", GENERATED, "places", "world", "bestiary", "code", "history")
    left = {key for key in out if key in values and not values.get(key)}
    if not left:
        return data
    held = {k: list(v) if isinstance(v, list) else v for k, v in data["saga"].items()}
    links = {k: dict(v) for k, v in (data.get("links") or {}).items()}

    def name_links(kind: str, records: list[dict[str, Any]]) -> None:
        links.setdefault(kind, {})
        for record in records:
            links[kind][record["id"]] = record.get("name", "")

    if "people" in left:
        name_links(transfer.CHARACTER, held.get("characters") or [])
        name_links(transfer.LABORATORY, held.get("laboratories") or [])
        held["characters"], held["laboratories"], held["familiars"] = [], [], []
    elif GENERATED in left:
        sketches = data.get(GENERATED) or {}
        held["characters"] = [
            sketches.get(c["id"], c) for c in held.get("characters") or []
        ]
    neighbours = held.get("neighbours") or []
    gone = [
        n
        for n in neighbours
        if ("places" in left and _is_place(n)) or ("world" in left and not _is_place(n))
    ]
    if gone:
        name_links(transfer.NEIGHBOUR, gone)
        held["neighbours"] = [n for n in neighbours if n not in gone]
    if "bestiary" in left:
        name_links(transfer.CREATURE, held.get("creatures") or [])
        held["creatures"] = []
    if "code" in left or "history" in left:
        blank = ("rulings", "cases", "treasury") if "code" in left else ()
        blank += ("diary",) if "history" in left else ()
        held["tribunals"] = [
            {**t, **{key: [] for key in blank}} for t in held.get("tribunals") or []
        ]
    if "history" in left:
        # A pack with no Tribunal keeps its history in a covenant's Diary.
        held["calendar"] = []
        held["covenants"] = [{**c, "diary": []} for c in held.get("covenants") or []]
    return {**data, "links": links, "saga": held}


# -- starting a saga from a pack --

#: The packs shipped with the app, built from the Tribunal books
#: (book_packs).
SHIPPED_DIR = DATA_DIR / "packs"
#: Saga starters shipped with the app: ready-made covenants and sagas,
#: each a pack exported from a saga. Start from a pack lists them after
#: the book packs.
STARTERS_DIR = DATA_DIR / "saga_starters"


# -- overlays: a supplement on top of the Tribunal packs --

#: The pack key holding an overlay's sections, one for each Tribunal pack
#: it touches: {"tribunal": name, "pack": a pack of the records it adds,
#: "changes": [the fields it overwrites]}.
OVERLAY = "overlay"
#: The saga's lists an overlay can overwrite a record of, and each list's
#: record class.
OVERLAY_KINDS: dict[str, Any] = {
    "tribunals": Tribunal,
    "covenants": Covenant,
    "characters": Character,
    "neighbours": Neighbour,
    "creatures": Creature,
}
#: The ids a sub-record is given, new at every build.
RANDOM_ID = re.compile(r"\b[0-9a-f]{12}\b")


def without_random_ids(value: Any) -> Any:
    """`value` with each build's random sub-record ids blanked, so two
    builds of one pack compare equal."""
    if isinstance(value, dict):
        return {
            RANDOM_ID.sub("", key): without_random_ids(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [without_random_ids(item) for item in value]
    return RANDOM_ID.sub("", value) if isinstance(value, str) else value


def is_overlay(data: dict[str, Any]) -> bool:
    return isinstance(data.get(OVERLAY), list)


def check_overlay(data: dict[str, Any]) -> None:
    """Refuse (ValueError, naming it) an overlay that isn't of the shape
    one is: each section's pack shape-checked as an export is, and each
    change to a list in OVERLAY_KINDS, to a field of that list's record
    (never its id), with a value of that field's shape (ADR 0012, 0028).

    Pattern: whitelist registry. OVERLAY_KINDS says what an overlay may
    touch; anything else is refused before any of it is applied."""
    for index, section in enumerate(data[OVERLAY]):
        where = f"overlay[{index}]"
        if not isinstance(section, dict) or not isinstance(
            section.get("tribunal"), str
        ):
            raise ValueError(f"{where}: expected a section naming its Tribunal")
        pack = section.get("pack")
        if not isinstance(pack, dict) or not isinstance(pack.get("saga"), dict):
            raise ValueError(f"{where}.pack: expected an export")
        try:
            shapes.check_raw(pack["saga"], Saga, plain_ids=False)
        except ValueError as problem:
            raise ValueError(f"{where}.pack.saga.{problem}") from None
        changes = section.get("changes")
        if not isinstance(changes, list):
            raise ValueError(f"{where}.changes: expected a list")
        for number, change in enumerate(changes):
            _check_change(change, f"{where}.changes[{number}]")


def _check_change(change: object, where: str) -> None:
    if not isinstance(change, dict):
        raise ValueError(f"{where}: expected a record")
    for key in ("name", "kind"):
        if not isinstance(change.get(key), str):
            raise ValueError(f"{where}.{key}: expected text")
    cls = OVERLAY_KINDS.get(str(change.get("list")))
    if cls is None:
        raise ValueError(f"{where}.list: not a list an overlay can change")
    name = change.get("field")
    if not isinstance(name, str) or name not in {f.name for f in record_fields(cls)}:
        raise ValueError(f"{where}.field: not a field of {cls.__name__}")
    if name == "id":
        raise ValueError(f"{where}.field: not a field an overlay can change")
    try:
        shapes.check_field(cls, name, change.get("value"))
    except ValueError as problem:
        raise ValueError(f"{where}.value: {problem}") from None


def _sections(saga: Saga, data: dict[str, Any]) -> list[dict[str, Any]]:
    """The overlay's sections for the Tribunals `saga` has."""
    held = {t.name.strip().casefold() for t in saga.tribunals}
    return [s for s in data[OVERLAY] if s["tribunal"].strip().casefold() in held]


def _moved(change: dict[str, Any]) -> dict[str, Any]:
    """A change written when stories were threats, as it is to the story
    now: kind "story", and a details value (and what it was) moved as a
    threat's details are on load. Any other change comes back as it is."""
    if change.get("list") != "neighbours" or change.get("kind") != OLD_THREAT:
        return change
    moved = {**change, "kind": STORY}
    if change.get("field") == "details":
        for key in ("value", "was"):
            if isinstance(change.get(key), dict):
                old = {"kind": OLD_THREAT, "details": change[key]}
                moved[key] = moved_threat(old)["details"]
    return moved


def _changes(section: dict[str, Any]) -> list[dict[str, Any]]:
    """A section's changes, each as it is to the saga's records now."""
    return [_moved(change) for change in section["changes"]]


def _record(saga: Saga, change: dict[str, Any]) -> Any:
    """The saga's record a change is to, or None."""
    return next(
        (
            r
            for r in getattr(saga, change["list"])
            if r.name == change["name"] and getattr(r, "kind", "") == change["kind"]
        ),
        None,
    )


def _untouched(record: Any, change: dict[str, Any]) -> bool:
    """Whether the saga still has the pack's value there, so overwriting
    it loses nothing the user wrote."""
    return without_random_ids(asdict(record)[change["field"]]) == without_random_ids(
        change["was"]
    )


def change_key(section: dict[str, Any], index: int) -> str:
    """The import form's key for one overwrite."""
    return f"change_{storage.slugify(section['tribunal'])}_{index}"


def overlay_fields(data: dict[str, Any], saga: Saga) -> list[DialogField]:
    """A tick for each overwrite this saga could take: ticked if the
    saga still has the pack's value, unticked if it has been edited.
    ValueError for an overlay of the wrong shape (check_overlay)."""
    check_overlay(data)
    fields = []
    for section in _sections(saga, data):
        for index, change in enumerate(_changes(section)):
            record = _record(saga, change)
            if record is None:
                continue
            fields.append(
                DialogField(
                    change_key(section, index),
                    f"Overwrite {escape(change['name'])}: "
                    f"{escape(change['field'].replace('_', ' '))}",
                    "check",
                    _untouched(record, change),
                    hint="Unticked: you have changed this since it was imported."
                    if not _untouched(record, change)
                    else "",
                )
            )
    return fields


def _apply_section(
    saga: Saga, section: dict[str, Any], values: dict[str, Any] | None
) -> list[str]:
    """Add a section's records and make its overwrites, those ticked in
    `values` (all, with none given). Each value it reset, as a line."""
    plan = transfer.plan_import(saga, section["pack"])
    transfer.apply(saga, plan)
    reset = list(plan.reset)
    for index, change in enumerate(_changes(section)):
        if values is not None and not values.get(change_key(section, index)):
            continue
        record = _record(saga, change)
        if record is None:
            continue
        records = getattr(saga, change["list"])
        rebuilt, resets = _rebuilt(record, change)
        records[records.index(record)] = rebuilt
        reset += map(str, resets)
    return reset


def _rebuilt(record: Any, change: dict[str, Any]) -> tuple[Any, list[shapes.Reset]]:
    """`record` with the change made, checked as a record coming in is
    (ValueError naming it), and each value that was reset."""
    rebuilt = OVERLAY_KINDS[change["list"]].from_dict(
        {**asdict(record), change["field"]: change["value"]}
    )
    try:
        resets = shapes.check_built(rebuilt, strict=False)
    except ValueError as problem:
        raise ValueError(f"{change['name']}: {problem}") from None
    return rebuilt, resets


def _check_section(saga: Saga, section: dict[str, Any], index: int) -> None:
    """Plan the section's pack and build each of its overwrites, changing
    nothing, so that an overlay that would fail part-way is refused before
    any of it is applied (ValueError naming it)."""
    try:
        plan = transfer.plan_import(saga, section["pack"])
    except (KeyError, ValueError) as problem:
        raise ValueError(f"overlay[{index}].pack: {problem}") from None
    for change in _changes(section):
        record = _record(saga, change) or next(
            (
                r
                # The plan names its lists as the saga does.
                for r in getattr(plan, change["list"])
                if r.name == change["name"] and getattr(r, "kind", "") == change["kind"]
            ),
            None,
        )
        if record is not None:
            _rebuilt(record, change)


def _lock_book(saga: Saga, book: str, pack: str) -> None:
    """Keep a supplement a pack brings In play while the pack is in the
    saga (Saga.pack_books): neither out of play nor Content only."""
    if book not in sourcebooks.SUPPLEMENTS:
        return
    saga.pack_books.setdefault(book, pack)
    saga.content_only = [b for b in saga.content_only if b != book]


def apply_overlay(
    saga: Saga, data: dict[str, Any], values: dict[str, Any] | None = None
) -> list[str]:
    """Turn a supplement on: its book in play, remembered on the saga so a
    Tribunal pack added later takes its part too, and its sections applied
    to the Tribunals the saga has. The notes to show. ValueError, naming
    it, for an overlay of the wrong shape: then nothing is changed."""
    check_overlay(data)
    found = _sections(saga, data)
    for section in found:
        _check_section(saga, section, data[OVERLAY].index(section))
    book = str(data.get("book") or "")
    if book not in saga.overlays:
        saga.overlays.append(book)
    _lock_book(saga, book, str(data.get("name") or sourcebooks.title_of(book)))
    sourcebooks.put_in_play(saga, book)
    reset: list[str] = []
    for section in found:
        reset += _apply_section(saga, section, values)
    names = ", ".join(s["tribunal"] for s in found) or "no Tribunal yet"
    return notes(
        escape(
            f"{data.get('name')} is on, for {names}. A Tribunal pack added "
            "later takes its part too."
        ),
        *(escape(text) for text in reset),
    )


def shipped_overlays() -> list[dict[str, Any]]:
    """The overlays shipped with the app."""
    found = []
    for path in sorted(SHIPPED_DIR.glob(f"*{transfer.SUFFIX}")):
        try:
            data = transfer.read(path)
        except OSError, ValueError:
            continue
        if is_overlay(data):
            found.append(data)
    return found


def _follow_overlays(saga: Saga) -> list[str]:
    """After a Tribunal pack comes in, each overlay the saga has on takes
    effect on it."""
    if not saga.overlays:
        return []
    found: list[str] = []
    for data in shipped_overlays():
        if data.get("book") in saga.overlays:
            found += apply_overlay(saga, data)
    return found


def overlay_key(data: dict[str, Any]) -> str:
    """Start from a pack's key for turning a supplement on."""
    return f"overlay_{storage.slugify(str(data.get('book')))}"


def start_overlay_fields(
    found: list[PackChoice], overlays: list[dict[str, Any]]
) -> list[DialogField]:
    """Start from a pack's tick for each supplement that adds to the
    chosen pack."""
    fields = []
    for overlay in overlays:
        tribunals = {s["tribunal"] for s in overlay[OVERLAY]}
        paths = {
            path
            for _label, path, data in found
            if {t.get("name") for t in _held(data, "tribunals")} & tribunals
        }
        fields.append(
            DialogField(
                overlay_key(overlay),
                f"With {escape(str(overlay.get('name')))}",
                "check",
                False,
                hint="Adds its covenants to this Tribunal and takes its version "
                "wherever it differs from the Tribunal's book.",
                show_if=lambda values, paths=paths: values.get("pack") in paths,
            )
        )
    return fields


#: A pack offered by Start from a pack: (label, path, its data). The data
#: is read once, when the packs are listed, and reused for their stories.
PackChoice = tuple[str, str, dict[str, Any]]


def read_packs(*folders: Path) -> list[tuple[Path, dict[str, Any]]]:
    """Every pack file in `folders`, read once, folder by folder in the
    order given: books of magi and overlays too (choices() leaves them
    out of Start from a pack; overlays() finds the shipped supplements)."""
    found = []
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob(f"*{transfer.SUFFIX}")):
            try:
                data = transfer.read(path)
            except OSError, ValueError:
                continue
            if data.get("kind") == PACK:
                found.append((path, data))
    return found


def overlays(read: list[tuple[Path, dict[str, Any]]]) -> list[dict[str, Any]]:
    """The shipped supplements among packs already read."""
    return [
        data for path, data in read if path.parent == SHIPPED_DIR and is_overlay(data)
    ]


def available(*folders: Path) -> list[PackChoice]:
    """The packs in `folders`, as (label, path, data) choices, folder by
    folder in the order given (Start from a pack gives SHIPPED_DIR, then
    STARTERS_DIR, then the exports folder)."""
    return choices(read_packs(*folders))


def choices(read: list[tuple[Path, dict[str, Any]]]) -> list[PackChoice]:
    """Start from a pack's choices among packs already read."""
    found = [
        (choice_label(data, path.stem), str(path), data)
        for path, data in read
        if not is_overlay(data) and not is_book_of_magi(data)
    ]
    listed = {path for _label, path, _data in found}
    # A pack built on a book pack is offered only beside that pack, which
    # is listed first; it is read here once, not again.
    return [
        choice
        for choice in found
        if _base_name(choice[2]) is None or _base_file(choice[2]) in listed
    ]


def _base_name(data: dict[str, Any]) -> str | None:
    base = data.get(transfer.BASE)
    return base.strip() if isinstance(base, str) and base.strip() else None


def _base_file(data: dict[str, Any]) -> str:
    return str(SHIPPED_DIR / f"{_base_name(data)}{transfer.SUFFIX}")


def base_path(data: dict[str, Any]) -> Path | None:
    """The shipped book pack `data` is built on, or None for a pack built
    on none. Raises ValueError, naming the pack, when it names a pack the
    app doesn't ship."""
    name = _base_name(data)
    if name is None:
        return None
    path = Path(_base_file(data))
    if not path.is_file():
        raise ValueError(
            f"{data.get('name') or 'the pack'} is built on the book pack "
            f"{name!r}, which this copy of the app doesn't have"
        )
    return path


def base_tribunals(base: dict[str, Any]) -> list[str]:
    """The Tribunals a base pack brings, as the app titles them."""
    return [tribunals.title_text(str(t.get("name"))) for t in _held(base, "tribunals")]


def lacks_base(saga: Saga, base: dict[str, Any]) -> bool:
    """Whether `saga` lacks any of the base pack's Tribunals, by name."""
    held = {t.name.strip().casefold() for t in saga.tribunals}
    return any(
        str(t.get("name") or "").strip().casefold() not in held
        for t in _held(base, "tribunals")
    )


#: The key prefix of the base pack's choices in a form that imports a
#: pack built on it.
BASE_PREFIX = "base_"
#: Import Data's key for bringing in the base pack first.
BASE_KEY = "base"


def base_values(values: dict[str, Any]) -> dict[str, Any]:
    """The base pack's choices in `values`, keyed as its own form keys
    them."""
    return {
        key.removeprefix(BASE_PREFIX): value
        for key, value in values.items()
        if key.startswith(BASE_PREFIX)
    }


def base_import_fields(base: dict[str, Any], saga: Saga) -> list[DialogField]:
    """Import Data's tick for bringing in the base pack first, ticked,
    with the base's own choices under it while it is ticked."""
    names = " and ".join(base_tribunals(base)) or str(base.get("name"))

    def ticked(values: dict[str, Any]) -> bool:
        return bool(values.get(BASE_KEY, True))

    def under(field: DialogField) -> DialogField:
        inner = field.show_if

        def show(values: dict[str, Any]) -> bool:
            return ticked(values) and (inner is None or inner(base_values(values)))

        return replace(field, key=BASE_PREFIX + field.key, show_if=show)

    return [
        DialogField(
            BASE_KEY,
            f"First bring in the {escape(names)}",
            "check",
            True,
            hint=f"{escape(str(base.get('name')))}: {escape(summary(base))}. "
            "This pack is built on it; without it, its tables for the "
            "Tribunal's records come in on records of their own.",
        ),
        *(under(f) for f in import_fields(base, saga)),
    ]


def choice_label(data: dict[str, Any], fallback: str) -> str:
    """How Start from a pack lists a pack: its Tribunals and what else it
    holds ("Rhine Tribunal: 10 covenants, 74 characters"), or, holding
    no Tribunal, its name (else `fallback`) and what it holds. A pack whose
    name doesn't name its Tribunals, such as one covenant exported from a
    saga, leads with its name ("Dammerstein (Rhine Tribunal): 1 covenant"),
    so it isn't mistaken for the Tribunal's book. Kept short so the choice
    fits the form."""
    names = [
        tribunals.title_text(t["name"])
        for t in (data.get("saga") or {}).get("tribunals") or []
        if isinstance(t, dict) and t.get("name")
    ]
    if not names:
        return f"{data.get('name') or fallback}: {summary(data)}"
    head = ", ".join(names)
    name = str(data.get("name") or "").strip()
    if name and not any(n.casefold() in name.casefold() for n in names):
        head = f"{name} ({head})"
    rest = summary(data, tribunals=False)
    return f"{head}: {rest}" if rest else head


#: The pack key naming the help topic that lists what a book pack
#: inferred from its book or chose where the book is silent.
ASSUMPTIONS = "assumptions"


def after_import(saga: Saga, data: dict[str, Any]) -> list[str]:
    """What importing a pack does besides its records: a pack built from
    a sourcebook (its "book") puts that book in play, and one that names
    its assumptions page says where to read them. The notes to show."""
    _begin_stories(saga, data)
    book = data.get("book")
    if not isinstance(book, str):
        return []
    title = sourcebooks.title_of(book)
    _take_stories(saga, data)
    found = _follow_overlays(saga)
    if is_book_of_magi(data):
        stem = str(data.get("key") or "")
        if stem and stem not in saga.overlays:
            saga.overlays.append(stem)
        found += _replace_sketches(saga, data)
    _settle_homes(saga)
    _lock_book(saga, book, str(data.get("name") or title))
    if sourcebooks.put_in_play(saga, book):
        found += notes(escape(f"{title} is now in play."))
    if data.get(ASSUMPTIONS):
        found += notes(escape(assumptions_note(title)))
    return found


def assumptions_note(title: str) -> str:
    """What importing a book's pack says of the values it had to supply."""
    return (
        "Some values in this pack are inferred from the book or chosen where "
        f"it is silent: Help's page Assumptions made for {title} lists them."
    )


def start_prefix(index: int) -> str:
    """The key prefix of Start from a pack's story ticks for the
    `index`th pack offered."""
    return f"pack{index}_"


def start_intro_fields(found: list[PackChoice]) -> list[DialogField]:
    """Start from a pack's introduction of each pack that has one, shown
    while it is the one chosen. The form scrolls, so it is shown whole."""
    return [
        DialogField(
            f"{start_prefix(index)}introduction",
            "",
            "info",
            introduction.strip(),
            show_if=lambda values, path=path: values.get("pack") == path,
        )
        for index, (_label, path, data) in enumerate(found)
        if (introduction := data.get(transfer.INTRODUCTION))
    ]


def start_base_fields(found: list[PackChoice]) -> list[DialogField]:
    """Start from a pack's line naming the book pack a pack is built on,
    shown while it is the one chosen."""
    by_path = {path: data for _label, path, data in found}
    fields = []
    for index, (_label, path, data) in enumerate(found):
        base = by_path.get(_base_file(data)) if _base_name(data) else None
        if base is None:
            continue
        fields.append(
            DialogField(
                f"{start_prefix(index)}base",
                "",
                "info",
                f"Starts from {escape(str(base.get('name')))} first, then "
                f"brings {escape(str(data.get('name')))} in over it.",
                show_if=lambda values, path=path: values.get("pack") == path,
            )
        )
    return fields


def start_story_fields(found: list[PackChoice]) -> list[DialogField]:
    """Start from a pack's ticks for the stories to begin, each pack's
    shown while it is the one chosen."""
    fields = []
    by_path = {path: data for _label, path, data in found}
    for index, (_label, path, data) in enumerate(found):

        def chosen(values: dict[str, Any], path: str = path) -> bool:
            return values.get("pack") == path

        if _base_name(data) is not None and _base_file(data) in by_path:
            fields += story_fields(
                by_path[_base_file(data)],
                prefix=start_prefix(index) + BASE_PREFIX,
                show_if=chosen,
            )
        fields += story_fields(data, prefix=start_prefix(index), show_if=chosen)
    return fields


def start_choices(values: dict[str, Any]) -> dict[str, Any]:
    """The story ticks of the chosen pack in Start from a pack's
    `values`, keyed as the import form keys them (only the chosen
    pack's are shown, so only theirs are in `values`)."""
    found = {}
    for key, value in values.items():
        if key.startswith("overlay_"):
            found[key] = value
        head, _, rest = key.partition("_")
        if (
            head.startswith("pack")
            and head[4:].isdigit()
            and (rest.startswith(("story_", BASE_PREFIX + "story_")))
        ):
            found[rest] = value
    return found


def start_from(
    saga: Saga, path: Path, values: dict[str, Any] | None = None
) -> list[str]:
    """Add the pack at `path` to `saga` (a new one): what it added, as
    notes. `values` holds the stories to begin (start_choices); the
    rest come in dormant. A pack built on a book pack starts from that
    pack, then comes in over it. The caller saves the saga."""
    data = transfer.read(path)
    if data["kind"] != PACK:
        raise ValueError("it is not a content pack")
    values = values or {}
    found: list[str] = []
    base = base_path(data)
    if base is not None:
        overlays = {k: v for k, v in values.items() if k.startswith("overlay_")}
        found += start_from(saga, base, {**base_values(values), **overlays})
        values = {
            k: v
            for k, v in values.items()
            if not k.startswith((BASE_PREFIX, "overlay_"))
        }
    data = _dormant(data, values)
    plan = transfer.plan_import(saga, data, pictures=transfer.Pictures(path))
    transfer.apply(saga, plan)
    found += notes(escape(f"Started from {plan.name}: {summary(data)}."))
    found += notes(*(escape(text) for text in plan.reset))
    for overlay in shipped_overlays():
        if values.get(overlay_key(overlay)):
            found += apply_overlay(saga, overlay)
    return found + after_import(saga, data)
