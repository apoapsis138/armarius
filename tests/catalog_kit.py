"""Shared catalog entry builders for catalog gate and target tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from armarius.catalog import DE_BOOK

FLAW: dict[str, Any] = {"key": "flaw", "name": "Flaw", "size": "major"}


def valid_entry(**overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "vf_sample",
        "kind": "virtue",
        "name": "Sample",
        "size": "minor",
        "category": "general",
        "book": DE_BOOK,
        "page": 113,
        "verified": True,
        "modifiers": [{"total": "soak", "amount": 1}],
    }
    entry.update(overrides)
    return entry


def says(name: str, target: str) -> dict[str, Any]:
    return {"facts": [{"name": name, "target": target}]}


def raises(target: str, amount: int = 1) -> dict[str, Any]:
    return {"total": "characteristic", "target": target, "amount": amount}


def write_entries(path: Path, entries: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps({"entries": entries}), encoding="utf-8")


def kind_entry(**fields: Any) -> dict[str, Any]:
    """What makes the sample entry a kind of Mythic Companion."""
    gone = dict.fromkeys(("size", "category", "modifiers"))
    given = {"type_virtue": "vf_a", "free": {"entries": [{"id": "vf_a"}]}}
    kind = {"id": "kind_sample", "kind": "mythic_companion_kind"}
    return {**gone, **kind, **given, **fields}
