"""Computed totals with book-and-page provenance (ADR 0003)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import Final, Literal

from ..catalog import CatalogEntry, Citation, RatioChange, TotalKind
from ..records import check_catalog_id, check_int, check_plain_id
from .scores import increased, left_over, multiplied

#: What a `Breakdown` can be of: a total a `Modifier` may change, or one that
#: has nothing else added to it.
BreakdownKind = (
    TotalKind
    | Literal[
        "reputation",
        "yearly_vis",
        "load",
        "encumbrance",
        "night_terrors",
        "sleep_disorder",
        "bound_to_realm",
        "book_points",
    ]
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Line:
    """One term contributing to a `Breakdown`."""

    source_id: str
    label: str
    amount: int
    citation: Citation
    #: The circumstance the roller claimed for it, or "" if it always counts.
    circumstance: str = ""
    #: The least it may leave, if it takes away botch dice or some of an
    #: Advancement Total.
    floor: int = 0
    #: Every amount the storyguide may pick for it, if the book prints a range.
    picked_from: range | None = None
    #: Whether it counts only for whom the roll is made with.
    for_other_person: bool = False
    #: Whether a learner's teacher, or their book's author, is who has it.
    from_teacher: bool = False

    def __post_init__(self) -> None:
        check_catalog_id(self.source_id, "source id")
        check_int(self.amount, "Line amount")
        check_int(self.floor, "Line floor", minimum=0)
        if self.floor and self.amount > 0:
            raise ValueError("Only a line that takes some away has a floor.")
        if self.circumstance:
            check_plain_id(self.circumstance, "circumstance")
        if not self.label.strip():
            raise ValueError("Line label must not be empty.")


def entry_line(entry: CatalogEntry, label: str, amount: int) -> Line:
    """What a catalog entry adds, cited to the entry's own page."""
    return Line(source_id=entry.id, label=label, amount=amount, citation=entry.citation)


#: How a ratio changes a total: as an entry may say, or to what is `left` of it,
#: rounded up, as a month lost does (DE p. 379).
LineChange = RatioChange | Literal["left"]

#: What each makes of a total, in the order they are worked.
_CHANGED: Final[Mapping[LineChange, Callable[[int, Fraction], int]]] = MappingProxyType(
    {"multiply": multiplied, "left": left_over, "increase": increased}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RatioLine:
    """One change by a ratio to a whole total."""

    source_id: str
    label: str
    change: LineChange
    part: Fraction
    citation: Citation
    #: The circumstance the roller claimed for it, or "" if it always counts.
    circumstance: str = ""
    #: As a `Line`'s.
    from_teacher: bool = False

    def __post_init__(self) -> None:
        if self.part < 0 or (self.part == 0 and self.change != "left"):
            raise ValueError("A ratio must be above 0.")

    @property
    def turn(self) -> tuple[int, Fraction]:
        """When it is worked: what a total is multiplied by first, the least
        first, then what is left of it, then its increases, the largest first."""
        grows = self.change == "increase"
        return [*_CHANGED].index(self.change), -self.part if grows else self.part

    def worked(self, total: int) -> Line:
        """What it adds to that `total`, or takes from it."""
        return Line(
            source_id=self.source_id,
            label=self.label,
            amount=_CHANGED[self.change](total, self.part) - total,
            citation=self.citation,
            circumstance=self.circumstance,
            from_teacher=self.from_teacher,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Breakdown:
    """A worked-out total: each term that counted, its sum, and any saved
    catalog entry ids not present in the loaded catalog."""

    total_kind: BreakdownKind
    #: What is added to the score. A part of it, such as the aura, is already as
    #: whatever changes that part leaves it, and a Characteristic within its
    #: limits.
    lines: tuple[Line, ...]
    #: What the rule itself makes of the score and the die, as a Spontaneous
    #: spell halves them (DE p. 214).
    formula: RatioLine | None = None
    #: What is added after that `formula`, which leaves it whole.
    on_total: tuple[Line, ...] = ()
    #: What changes the whole total by a ratio, in any order.
    ratios: tuple[RatioLine, ...] = ()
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

    def worked(self, die: int = 0) -> tuple[Line, ...]:
        """Every term in the order it counts: the score, the rule's `formula`,
        what is added to the total, and each ratio in its turn. A `die` is part of
        what is worked on and has no line. The most that a roll may come to is
        held to afterwards."""
        terms = list(self.lines)

        def change(ratio: RatioLine) -> None:
            terms.append(ratio.worked(die + sum(line.amount for line in terms)))

        if self.formula:
            change(self.formula)
        terms += self.on_total
        for ratio in sorted(self.ratios, key=lambda each: each.turn):
            change(ratio)
        return tuple(terms)

    @property
    def terms(self) -> tuple[Line, ...]:
        """Every term of it before any die is thrown."""
        return self.worked()

    @property
    def total(self) -> int:
        return sum(line.amount for line in self.terms)
