"""A made-up Content pack for the tests of a saga's own sources."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from conftest import write_content_pack, writer_on

from armarius.catalog import Catalog, read_pack, source_entries
from armarius.commands import (
    AbilityDraft,
    AddSource,
    Applied,
    Command,
    Desk,
    Result,
    SingleWriter,
    UndoSeason,
)
from armarius.records import AbilityXp, Character, TakenEntry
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


def answer(writer: SingleWriter, command: Command | UndoSeason) -> Result:
    return writer.submit(command).result(timeout=10)


def played(writer: SingleWriter, path: Path) -> Catalog:
    """What the saga is played by now."""
    with SagaReader.open(path) as saga:
        return writer.catalog_for(saga)


def holding(path: Path, *held: TakenEntry) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Character(id="alys", name="Alys", virtues_and_flaws=held))
        wrote = AbilityXp(id="awareness", xp=5, specialty=held[0].id)
        tx.put(Character(id="gunnar", name="Gunnar", abilities=(wrote,)))
