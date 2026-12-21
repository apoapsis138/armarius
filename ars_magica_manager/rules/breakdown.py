"""How a total was worked out: each line is one term with where it came
from, so a sheet can show the working and cite the rule behind every
number (the Rules Engine's convention: every rule cites its source)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from .rounding import round_down


@dataclass(frozen=True)
class Source:
    """A citation: the book, its chapter and section, and the page on
    Project: Redcap the rules reference took it from."""

    book: str
    section: str
    url: str

    def __str__(self) -> str:
        return f"{self.book}, {self.section}"


@dataclass(frozen=True)
class Line:
    """One term of a total: a flat amount added, or a multiplier applied
    (see rules.effects.combine for the order)."""

    label: str
    amount: float | None = None
    multiplier: float | None = None
    #: The rule this term comes from, or the Virtue/Flaw/Boon/Hook that
    #: carries it ("" for a figure typed on the sheet).
    source: str = ""
    #: The sentence a chronicle writes for the term ("" for none, as for
    #: a base figure the roll's own line shows).
    note: str = ""


@dataclass
class Breakdown:
    total: float
    lines: list[Line] = field(default_factory=list)

    @property
    def whole(self) -> int:
        """The total rounded down (DE p. 6), for a rule that takes it as a
        whole number and says nothing on rounding."""
        return round_down(self.total)


def whole_sum(lines: Iterable[Line]) -> int:
    """The lines' amounts added, rounded down once (DE p. 6)."""
    return round_down(sum(line.amount or 0 for line in lines))
