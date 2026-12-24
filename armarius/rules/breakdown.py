"""Computed totals with book-and-page provenance (ADR 0003)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..catalog import CatalogEntry, Citation, TotalKind
from ..records import check_int, check_plain_id

#: What a `Breakdown` can be of: a total a `Modifier` may change, or one that
#: has nothing else added to it.
BreakdownKind = TotalKind | Literal["personality", "reputation"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Line:
    """One term contributing to a `Breakdown`."""

    source_id: str
    label: str
    amount: int
    citation: Citation
    #: The circumstance the roller claimed for it, or "" if it always counts.
    circumstance: str = ""

    def __post_init__(self) -> None:
        check_plain_id(self.source_id, "source id")
        check_int(self.amount, "Line amount")
        if self.circumstance:
            check_plain_id(self.circumstance, "circumstance")
        if not self.label.strip():
            raise ValueError("Line label must not be empty.")


def entry_line(entry: CatalogEntry, label: str, amount: int) -> Line:
    """What a catalog entry adds, cited to the entry's own page."""
    return Line(source_id=entry.id, label=label, amount=amount, citation=entry.citation)


@dataclass(frozen=True, slots=True, kw_only=True)
class Breakdown:
    """A worked-out total: each term that counted, its sum, and any saved
    catalog entry ids not present in the loaded catalog."""

    total_kind: BreakdownKind
    lines: tuple[Line, ...]
    #: Botch dice a rule adds to the base one if this is rolled with a stress
    #: die.
    botch_dice: tuple[Line, ...] = ()
    unknown: tuple[str, ...] = ()
    #: What couldn't be counted and why, in words.
    notes: tuple[str, ...] = ()

    @property
    def total(self) -> int:
        return sum(line.amount for line in self.lines)

    @property
    def circumstances(self) -> frozenset[str]:
        """The claimed circumstances that changed it or its botch dice."""
        every = (line.circumstance for line in (*self.lines, *self.botch_dice))
        return frozenset(filter(None, every))
