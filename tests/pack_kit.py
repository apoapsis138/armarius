"""Shared Content pack fixtures and folder builders for pack tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from conftest import write_content_pack

from armarius.catalog import PACK_FORMAT_VERSION


def pack_entry(**overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "mypack:vf_iron_hide",
        "kind": "virtue",
        "name": "Iron Hide",
        "size": "minor",
        "category": "general",
        "book": "My House Rules",
        "page": 4,
        "verified": False,
        "modifiers": [{"total": "soak", "amount": 2}],
    }
    entry.update(overrides)
    return entry


def write_sample_pack(
    folder: Path,
    *,
    name: str = "mypack",
    format_version: int = PACK_FORMAT_VERSION,
    files: dict[str, list[dict[str, Any]]] | None = None,
) -> Path:
    entries_by_file = {"entries.json": [pack_entry()]} if files is None else files
    return write_content_pack(
        folder, entries_by_file, name=name, format_version=format_version
    )


def write_raw_pack(folder: Path, rel: str, content: str | bytes) -> Path:
    target = folder / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        target.write_bytes(content)
    else:
        target.write_text(content, encoding="utf-8")
    return folder
