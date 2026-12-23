"""Immutable catalog value types (ADR 0002, ADR 0049).

These are frozen dataclasses with no pydantic import; `loader.py` validates
authored JSON at the boundary and hands these types to the core.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final, Literal

from ..records import (
    CHARACTERISTICS,
    Art,
    Form,
    Technique,
    check_int,
    check_plain_id,
)

DE_BOOK: Final[str] = "Ars Magica Fifth Edition: Definitive Edition"

NAME_BLANK: Final = re.compile(r"\{([a-z]+(?: [a-z]+)*)\}")

TotalKind = Literal[
    "soak",
    "attack",
    "defense",
    "formulaic_casting",
    "ability",
    "characteristic",
    "size",
    "characteristic_points",
    "confidence_score",
    "confidence_points",
]
#: What a `Modifier` may name as its target, for each kind of total that is
#: worked out once per target. Any other kind takes none.
TARGETS: Final[Mapping[TotalKind, tuple[str, ...]]] = MappingProxyType(
    {"characteristic": CHARACTERISTICS}
)
AbilityType = Literal["general", "academic", "arcane", "martial", "supernatural"]
VirtueKind = Literal["virtue", "flaw"]
#: The structural rules an entry may name; `rules/structural.py` holds each.
HandlerName = Literal["lowest_art_again"]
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


def check_target(total: TotalKind, target: str | None) -> None:
    """Require a target `total` has, or none if it has none, without echoing
    rejected text."""
    allowed = TARGETS.get(total)
    if allowed is None:
        if target is not None:
            raise ValueError("this total takes no target")
    elif target not in allowed:
        raise ValueError(f"target should be one of {', '.join(allowed)}")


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
    #: Which of that kind it changes, such as the Characteristic it raises.
    target: str | None = None
    amount: int
    when: Condition | None = None

    def __post_init__(self) -> None:
        check_target(self.total, self.target)
        check_int(self.amount, "Modifier amount")


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogEntry:
    """What every authored entry has. Its `name` may hold one `{blank}` that
    whoever holds the entry fills in, as `Area Lore: {region}` does."""

    id: str
    name: str
    citation: Citation

    @property
    def verified(self) -> bool:
        return self.citation.verified

    @property
    def has_blank(self) -> bool:
        return NAME_BLANK.search(self.name) is not None

    def label(self, detail: str = "") -> str:
        """The name with its blank filled by `detail`, or by the blank's own
        word while there is none."""
        return NAME_BLANK.sub(lambda blank: detail or blank[1], self.name)


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtueOrFlaw(CatalogEntry):
    kind: VirtueKind
    size: VirtueSize
    category: VirtueCategory
    #: DE p. 63: most Virtues and Flaws may be taken only once.
    repeatable: bool = False
    modifiers: tuple[Modifier, ...] = ()
    #: The structural rule that works out what a `Modifier` can't say.
    handler: HandlerName | None = None
    #: Whether whoever holds it has no Confidence at all.
    removes_confidence: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Ability(CatalogEntry):
    type: AbilityType
    #: Whether a character with no experience in it can't use it at all, as
    #: the book's asterisk says (DE p. 157).
    needs_experience: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class CharacteristicEntry(CatalogEntry):
    """One of the eight Characteristics. Its id is the name a character's
    record keeps it under."""

    description: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Spell(CatalogEntry):
    """An authored spell. The catalog has only Formulaic ones so far: nothing
    here says whether a spell is a Ritual."""

    technique: Technique
    form: Form
    requisites: tuple[Art, ...] = ()
    level: int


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
