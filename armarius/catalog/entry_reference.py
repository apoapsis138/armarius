"""One entry's naming of another, before it is checked."""

from __future__ import annotations

from dataclasses import dataclass

from ..records import GearItem
from .effects import Answer
from .shapes import CatalogEntry
from .vocabulary import VirtueCategory, VirtueKind


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryReference:
    """One cross-reference declared on a catalog entry, checked after all
    files in a `load_catalog` call have been loaded."""

    #: Where on the entry the reference sits, such as `"modifiers.0.target"`.
    where: str
    target_id: str
    #: Catalog entry type the referenced entry must have, or any of several.
    expected_kind: type[CatalogEntry] | tuple[type[CatalogEntry], ...]
    #: Optional detail that requires the referenced entry to have a `{blank}`.
    detail: str = ""
    #: The field under `where` that gave the detail; empty to name only `where`.
    detail_field: str = ""
    #: Whether an id no file has an entry for yet is allowed.
    may_await: bool = False
    #: Which of the two a Virtue or Flaw must be, if only one will do.
    virtue_kind: VirtueKind | None = None
    #: The type a Virtue or Flaw must be of, or be able to be of.
    category: VirtueCategory | None = None
    #: Whether nothing else can fill the referenced entry's blank.
    needs_detail: bool = False
    #: Whether an Ability must be one that is rolled.
    is_rolled: bool = False
    #: The answer one of its blanks must be able to have.
    answer: Answer | None = None
    #: Whether a creation stage must give its points a year at a time from an
    #: age, so that another can break into its years.
    counts_from_an_age: bool = False
    #: Whether a creation stage must take a fixed number of years, so that
    #: another can share or run during its years.
    takes_years: bool = False
    #: Whether a creation stage must give no `yearly_xp` (a shared opener
    #: prorates a fixed budget and does not count yearly points).
    no_yearly_xp: bool = False
    #: The piece of gear that a weapon or armor must be one of.
    piece: GearItem | None = None

    @property
    def expected(self) -> str:
        kinds = self.expected_kind
        kinds = kinds if isinstance(kinds, tuple) else (kinds,)
        return " or ".join(
            "entry" if kind is CatalogEntry else kind.__name__ for kind in kinds
        )
