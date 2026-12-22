"""Computed totals with book-and-page provenance (ADR 0003)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Citation, TotalKind
from ..records import PLAIN_ID


@dataclass(frozen=True, slots=True, kw_only=True)
class Line:
    """One term contributing to a `Breakdown`, citing its source id, display
    label, amount, and book and printed page."""

    source_id: str
    label: str
    amount: int
    citation: Citation

    def __post_init__(self) -> None:
        if not PLAIN_ID.fullmatch(self.source_id):
            raise ValueError(f"{self.source_id!r} is not a plain source id.")
        if not self.label.strip():
            raise ValueError("Line label must not be empty.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Breakdown:
    """A worked-out total: each term that counted, its sum, and any saved
    catalog entry ids not present in the loaded catalog."""

    total_kind: TotalKind
    lines: tuple[Line, ...]
    unknown: tuple[str, ...] = ()

    @property
    def total(self) -> int:
        return sum(line.amount for line in self.lines)
