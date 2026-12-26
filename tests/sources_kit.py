"""A made-up Content pack for the tests of a saga's own sources."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from conftest import write_content_pack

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
