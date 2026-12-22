"""Computed totals with book-and-page provenance (ADR 0003)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Citation, TotalKind


@dataclass(frozen=True, slots=True, kw_only=True)
class Line:
    """One term contributing to a `Breakdown`, citing its book and printed page."""

    label: str
    amount: int
    citation: Citation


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
