"""Immutable catalog value types (ADR 0002, ADR 0049).

These are frozen dataclasses with no pydantic import; `loader.py` validates
authored JSON at the boundary and hands these types to the core.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

TotalKind = Literal["soak"]
EntryKind = Literal["virtue", "flaw"]
VirtueSize = Literal["free", "minor", "major"]
VirtueCategory = Literal[
    "general",
    "hermetic",
    "supernatural",
    "social_status",
    "personality",
    "story",
    "special",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Citation:
    """Where a rule or catalog entry is printed in the books."""

    book: str
    page: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Modifier:
    """One data-driven numeric effect carried by a catalog entry (ADR 0002)."""

    total: TotalKind
    amount: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogEntry:
    """One authored catalog entry with its book citation and modifiers."""

    id: str
    kind: EntryKind
    name: str
    size: VirtueSize
    category: VirtueCategory
    citation: Citation
    verified: bool
    modifiers: tuple[Modifier, ...] = ()


@dataclass(frozen=True, slots=True)
class Catalog:
    """Read-only lookup over loaded catalog entries, keyed by plain id."""

    entries: Mapping[str, CatalogEntry]

    def __post_init__(self) -> None:
        object.__setattr__(self, "entries", MappingProxyType(dict(self.entries)))

    def get(self, entry_id: str) -> CatalogEntry | None:
        return self.entries.get(entry_id)

    def __contains__(self, entry_id: object) -> bool:
        return entry_id in self.entries

    def __len__(self) -> int:
        return len(self.entries)
