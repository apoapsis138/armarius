"""A made-up Content pack for the tests of a saga's own sources."""

from __future__ import annotations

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
