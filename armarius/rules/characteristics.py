"""A character's Characteristics (DE p. 27), Size (DE p. 26) and age, and what
being a child does to the first two (DE p. 44)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog import DE_BOOK, Citation
from ..records import Characteristic
from .breakdown import Breakdown, Line
from .context import RuleContext
from .modifiers import collect_modifiers

SIZE_CITATION = Citation(book=DE_BOOK, page=26, verified=True)
CHARACTERISTIC_CITATION = Citation(book=DE_BOOK, page=27, verified=True)
CHILD_CITATION = Citation(book=DE_BOOK, page=44, verified=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class ChildBand:
    """One row of the child table: the ages it covers, and what it adds to
    every Characteristic and to Size."""

    ages: range
    characteristics: int
    size: int


#: From 14 a character is as an adult.
CHILD_BANDS = (
    ChildBand(ages=range(6, 8), characteristics=-4, size=-2),
    ChildBand(ages=range(8, 10), characteristics=-3, size=-2),
    ChildBand(ages=range(10, 12), characteristics=-2, size=-2),
    ChildBand(ages=range(12, 14), characteristics=-1, size=-1),
)
YOUNGEST = CHILD_BANDS[0].ages.start


def age(context: RuleContext) -> int | None:
    """The age the character reaches in the saga's year, or None when no year
    of birth is known or it is still to come."""
    born = context.character.year_of_birth
    if born is None or born > context.saga.year:
        return None
    return context.saga.year - born


def characteristic_total(
    context: RuleContext, characteristic: Characteristic
) -> Breakdown:
    """What the character's `characteristic` counts as: the saved score and
    what changes it. Every rule reads a Characteristic from here."""
    band, notes = _child_band(context)
    child = () if band is None else (_child_line(context, band.characteristics),)
    saved = Line(
        source_id=characteristic,
        label=characteristic.capitalize(),
        amount=getattr(context.character, characteristic),
        citation=CHARACTERISTIC_CITATION,
    )
    modifiers, unknown = collect_modifiers(context, "characteristic", characteristic)
    return Breakdown(
        total_kind="characteristic",
        lines=(saved, *child, *modifiers),
        unknown=unknown,
        notes=notes,
    )


def characteristic_lines(
    context: RuleContext, characteristic: Characteristic, citation: Citation
) -> tuple[Line, ...]:
    """The Characteristic's part of a larger total: its score, cited to the
    page that adds it to that total, then each thing that changes it. What
    couldn't be counted is said only by `characteristic_total`."""
    score, *changes = characteristic_total(context, characteristic).lines
    return replace(score, citation=citation), *changes


def size_total(context: RuleContext) -> Breakdown:
    """The character's Size: 0 for an average adult, and what changes it. The
    book says how far humans range, -2 to +2, and refuses nothing past it."""
    band, notes = _child_band(context)
    child = () if band is None else (_child_line(context, band.size),)
    average = Line(source_id="size", label="Size", amount=0, citation=SIZE_CITATION)
    modifiers, unknown = collect_modifiers(context, "size")
    return Breakdown(
        total_kind="size",
        lines=(average, *child, *modifiers),
        unknown=unknown,
        notes=notes,
    )


def _child_band(context: RuleContext) -> tuple[ChildBand | None, tuple[str, ...]]:
    """The row for the character's age, if any, and why one can't be told."""
    years = age(context)
    if years is None:
        return None, ("Age unknown, so no child modifier is counted.",)
    if years < YOUNGEST:
        return None, (f"Aged {years}, and the child modifiers start at {YOUNGEST}.",)
    return next((band for band in CHILD_BANDS if years in band.ages), None), ()


def _child_line(context: RuleContext, amount: int) -> Line:
    return Line(
        source_id="age",
        label=f"Child aged {age(context)}",
        amount=amount,
        citation=CHILD_CITATION,
    )
