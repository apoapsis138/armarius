"""What the tests of one character, Ann, share: how a Command on them is asked for
and what the saga then holds."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from armarius.commands import (
    Applied,
    Command,
    Desk,
    RecordsRead,
    SingleWriter,
    UndoAdvance,
)
from armarius.records import Character
from armarius.store import SagaReader


def saved(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "ann").record


def words(path: Path) -> list[str]:
    with SagaReader.open(path) as saga:
        return [entry.words for entry in saga.diary()]


def last_words(path: Path) -> str:
    return words(path)[-1]


def asked(path: Path) -> dict[str, Any]:
    with SagaReader.open(path) as saga:
        read = RecordsRead({"ann": saga.get(Character, "ann").version})
    return {"actor": Desk(), "read": read, "character_id": "ann"}


def done(writer: SingleWriter, command: Command | UndoAdvance) -> Applied:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result
    return result
