"""Immutable catalog value types (ADR 0002, ADR 0049).

These are frozen dataclasses with no pydantic import; `loader.py` validates
authored JSON at the boundary and hands these types to the core.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final, Literal

from ..records import check_int, check_plain_id

DE_BOOK: Final[str] = "Ars Magica Fifth Edition: Definitive Edition"

TotalKind = Literal["soak", "attack", "defense"]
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


def _check_non_blank(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must not be empty.")
    return value


def _check_bool(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} must be a bool.")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class Citation:
    """Where a rule or catalog entry is printed, and whether it is verified."""

    book: str
    page: int
    verified: bool

    def __post_init__(self) -> None:
        _check_non_blank(self.book, "Citation book")
        check_int(self.page, "Citation page", minimum=1)
        _check_bool(self.verified, "Citation verified")


@dataclass(frozen=True, slots=True, kw_only=True)
class HasState:
    """True while the character holds `state` (a plain id)."""

    state: str

    def __post_init__(self) -> None:
        check_plain_id(self.state, "state")


Condition = HasState


@dataclass(frozen=True, slots=True, kw_only=True)
class Modifier:
    """One data-driven numeric effect carried by a catalog entry (ADR 0002)."""

    total: TotalKind
    amount: int
    when: Condition | None = None

    def __post_init__(self) -> None:
        check_int(self.amount, "Modifier amount")


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogEntry:
    """One authored catalog entry with its book citation and modifiers."""

    id: str
    kind: EntryKind
    name: str
    size: VirtueSize
    category: VirtueCategory
    citation: Citation
    #: DE p. 63: most Virtues and Flaws may be taken only once.
    repeatable: bool = False
    modifiers: tuple[Modifier, ...] = ()

    @property
    def verified(self) -> bool:
        return self.citation.verified


@dataclass(frozen=True, slots=True)
class Catalog:
    """Read-only lookup over loaded catalog entries, keyed by plain id."""

    entries: Mapping[str, CatalogEntry]
    _hash: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(self.entries))
        object.__setattr__(self, "entries", frozen)
        object.__setattr__(self, "_hash", hash(tuple(sorted(frozen.items()))))

    def __hash__(self) -> int:
        return self._hash

    def get(self, entry_id: str) -> CatalogEntry | None:
        return self.entries.get(entry_id)

    def __contains__(self, entry_id: object) -> bool:
        return entry_id in self.entries

    def __len__(self) -> int:
        return len(self.entries)
