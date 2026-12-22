"""Immutable catalog value types (ADR 0002, ADR 0049).

These are frozen dataclasses with no pydantic import; `loader.py` validates
authored JSON at the boundary and hands these types to the core.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal, get_args

Book = Literal["Ars Magica Fifth Edition: Definitive Edition"]
DE_BOOK: Final[Book] = "Ars Magica Fifth Edition: Definitive Edition"
BOOKS: tuple[Book, ...] = get_args(Book)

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

    book: Book
    page: int

    def __post_init__(self) -> None:
        if self.book not in BOOKS:
            raise ValueError(f"{self.book!r} is not a known sourcebook.")
        if isinstance(self.page, bool) or self.page < 1:
            raise ValueError("Citation page must be a positive integer.")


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
    verified: Literal[True]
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
