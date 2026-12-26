"""Computed totals with book-and-page provenance (ADR 0003)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..catalog import CatalogEntry, Citation, TotalKind
from ..records import check_catalog_id, check_int, check_plain_id

#: What a `Breakdown` can be of: a total a `Modifier` may change, or one that
#: has nothing else added to it.
BreakdownKind = TotalKind | Literal["personality", "reputation", "yearly_vis"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Line:
    """One term contributing to a `Breakdown`."""

    source_id: str
    label: str
    amount: int
    citation: Citation
    #: The circumstance the roller claimed for it, or "" if it always counts.
    circumstance: str = ""
    #: The fewest botch dice it may leave, if it takes some away.
    floor: int = 0
    #: Every amount the storyguide may pick for it, if the book prints a range.
    picked_from: range | None = None

    def __post_init__(self) -> None:
        check_catalog_id(self.source_id, "source id")
        check_int(self.amount, "Line amount")
        check_int(self.floor, "Line floor", minimum=0)
        if self.floor and self.amount > 0:
            raise ValueError("Only a line that takes botch dice away has a floor.")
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
    #: Claimed lines on an Art a spell compared and didn't use (DE p. 312).
    #: They aren't in the total, but each claim is still shown and counts.
    passed_over: tuple[Line, ...] = ()
    #: What a higher roll of it counts as, if a rule holds it to a most.
    most: Line | None = None
    #: What makes any stress roll of it that falls on a 0 botch at least once.
    always_botches: Line | None = None

    @property
    def total(self) -> int:
        return sum(line.amount for line in self.lines)
