"""A made-up Content pack for the tests of a saga's own sources."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from conftest import watching, write_content_pack, writer_on

from armarius.catalog import (
    Catalog,
    NeededSource,
    entries_in_saga,
    pack_file_text,
    read_pack,
    source_entries,
)
from armarius.catalog.pack_file import shared_pack
from armarius.commands import (
    AbilityDraft,
    AddSource,
    Applied,
    Command,
    Desk,
    Result,
    SingleWriter,
    UndoAdvance,
)
from armarius.records import (
    AbilityXp,
    Character,
    SagaSource,
    SourceEntry,
    TakenEntry,
)
from armarius.store import SagaReader, SagaStore

CITED = {"book": "Practice Pack", "page": 1, "verified": False}
MARSH_BORN = {
    "id": "practice:marsh_born",
    "kind": "virtue",
    "name": "Marsh-Born",
    "size": "minor",
    "category": "general",
    "text": "You grew up on the fen.",
    "modifiers": [{"total": "soak", "amount": 1}],
    **CITED,
}
FEN_LORE = {
    "id": "practice:fen_lore",
    "kind": "ability",
    "name": "Fen Lore",
    "type": "general",
    "needs_experience": False,
    "specialties": ["reeds"],
    "text": "Knowledge of the fen.",
    **CITED,
}
#: One written by hand, with no more than a form must ask.
NIGHT_LORE = AbilityDraft(name="Night Lore", type="general", needs_experience=False)
PACK_TRADITION: dict[str, Any] = {
    **CITED,
    "id": "practice:pack_wardens",
    "kind": "magical_tradition",
    "name": "Pack Wardens",
    "text": "Wilderness binders from a Content pack.",
    "founder": "Aldous",
    "history": "Old pact.",
    "house_gifts": [
        {"slot": "minor_virtue", "entry": {"id": "vf_subtle_magic"}},
        {"slot": "major_virtue", "entry": {"id": "vf_summon_animals"}},
        {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
    ],
    "required": {
        "entries": [{"id": "vf_animal_ken"}],
        "slots": [
            {
                "key": "focus",
                "name": "Minor Magical Focus",
                "kind": "virtue",
                "size": "minor",
                "category": "hermetic",
                "entry": "vf_minor_magical_focus",
                "about": "hounds",
            }
        ],
        "abilities": [{"id": "ab_animal_handling"}],
    },
    "suggested": [{"id": "vf_second_sight"}],
}


def pack(folder: Path, *entries: Mapping[str, Any], name: str = "practice") -> Path:
    return write_content_pack(folder / name, {"entries.json": entries}, name=name)


def damage(path: Path, entry_id: str, entry: Mapping[str, Any]) -> None:
    """Leave the entry as an app that checks otherwise would find it."""
    raw = sqlite3.connect(path)
    try:
        with raw:
            raw.execute(
                "UPDATE source_entry SET entry = ? WHERE entry_id = ?",
                (json.dumps(entry), entry_id),
            )
    finally:
        raw.close()


def with_sources(path: Path, folder: Path, *packs: tuple[str, str, Path]) -> None:
    """Have `packs` in the saga at `path`, each with its abbreviation and title."""
    with writer_on(path) as writer:
        for abbreviation, title, where in packs:
            read = read_pack(where)
            command = AddSource(
                actor=Desk(),
                prefix=read.info.name,
                abbreviation=abbreviation,
                title=title,
                entries=source_entries(read),
            )
            assert isinstance(writer.submit(command).result(5), Applied)


def practice(path: Path, folder: Path, *entries: Mapping[str, Any]) -> None:
    """Have the Practice Pack in the saga."""
    chosen = entries or (MARSH_BORN, FEN_LORE)
    with_sources(path, folder, ("PP", "Practice Pack", pack(folder, *chosen)))


def bring_in(
    writer: SingleWriter,
    folder: Path,
    abbreviation: str = "PP",
    title: str = "Practice Pack",
) -> str:
    """The new source's id."""
    read = read_pack(folder)
    done = answer(
        writer,
        AddSource(
            actor=Desk(),
            prefix=read.info.name,
            abbreviation=abbreviation,
            title=title,
            entries=source_entries(read),
        ),
    )
    assert isinstance(done, Applied), done
    with SagaReader.open(folder.parent / "Durenmar.armarius") as saga:
        return saga.saga_sources()[-1].id


def answer(writer: SingleWriter, command: Command | UndoAdvance) -> Result:
    return writer.submit(command).result(timeout=10)


def played(writer: SingleWriter, path: Path) -> Catalog:
    """What the saga is played by now."""
    with SagaReader.open(path) as saga:
        return writer.catalog_for(saga)


def put_magi(path: Path) -> None:
    """Seed Ana (In Creation), Ben (In Play), and a hidden magus run by another
    storyguide into the saga at `path`."""
    magi = (
        Character(
            id="ch-ana",
            name="Ana",
            owner="ana",
            type="magus",
            play_state="In Creation",
            known=True,
            year_of_birth=1195,
        ),
        Character(
            id="ch-ben",
            name="Ben",
            owner="ben",
            type="magus",
            play_state="In Play",
            known=True,
            year_of_birth=1195,
        ),
        Character(
            id="ch-hidden",
            name="Secret Magus",
            type="magus",
            play_state="In Creation",
            known=False,
            storyguide_id="other_sg",
            year_of_birth=1195,
        ),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        for record in (*magi, watching("ch-ben")):
            tx.put(record)


def set_tradition(path: Path, tradition_id: str | None, *cids: str) -> None:
    """Assign (or clear) `tradition_id` on the named characters in `path`."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        for cid in cids:
            ch = saga.get(Character, cid).record
            tx.put(
                replace(
                    ch,
                    house="house_ex_miscellanea" if tradition_id else ch.house,
                    tradition_id=tradition_id,
                )
            )


def holding(path: Path, *held: TakenEntry) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Character(id="alys", name="Alys", virtues_and_flaws=held))
        wrote = AbilityXp(id="awareness", xp=5, specialty=held[0].id)
        tx.put(Character(id="gunnar", name="Gunnar", abilities=(wrote,)))


def pack_source(prefix: str, entries: list[dict[str, Any]]) -> SagaSource:
    kept = tuple(
        SourceEntry(id=item["id"], entry=text, delivered=text)
        for item in entries
        for text in (json.dumps(item),)
    )
    return SagaSource(
        id=f"src-{prefix}",
        prefix=prefix,
        title=f"Pack {prefix}",
        abbreviation=prefix.upper()[:4],
        in_play=True,
        entries=kept,
    )


def renamed(entry: dict[str, Any], needed: SagaSource) -> dict[str, Any]:
    """`entry` of a source `use`, as `brought_in` is to give it."""
    said = json.dumps(entry).replace(f'"{needed.prefix}:', '"theirs:')
    return json.loads(said.replace('"use:', '"ours:'))


def brought_in(
    source: SagaSource, needed: SagaSource, books: Catalog
) -> dict[str, Any]:
    """The one entry of `source`, sent as a file to a saga where the prefixes of
    it and of `needed` differ."""
    needs = [NeededSource(id=needed.id, name=needed.prefix, title=needed.title)]
    shared = shared_pack(pack_file_text(source, needs), "a")
    held = [
        SourceEntry(id=said["id"], entry=json.dumps(said), delivered=None)
        for said in (renamed(json.loads(k.entry), needed) for k in needed.entries)
    ]
    theirs = replace(needed, prefix="theirs", entries=tuple(held))
    [now] = entries_in_saga(shared, "ours", [theirs], books)
    return json.loads(now.entry)
