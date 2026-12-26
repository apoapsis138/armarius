"""A character's Characteristics (DE p. 27), Size (DE p. 26) and age, and what
being a child does to the first two (DE p. 44)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from ..catalog import DE_BOOK, Citation
from ..records import CHARACTERISTICS, Characteristic
from .breakdown import Breakdown, Line
from .context import RuleContext
from .dice import DieSource
from .modifiers import collect_modifiers, held_down
from .rolls import DieMode, Roll, roll
from .rolls import ease_factor as roll_ease_factor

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
    return age_in(context.saga.year, context.character.year_of_birth)


def age_in(year: int, year_of_birth: int | None) -> int | None:
    """The age someone born in `year_of_birth` reaches in `year`; None if that
    isn't known or is still to come."""
    if year_of_birth is None or year_of_birth > year:
        return None
    return year - year_of_birth


def characteristic_total(
    context: RuleContext,
    characteristic: Characteristic,
    citation: Citation = CHARACTERISTIC_CITATION,
) -> Breakdown:
    """What the character's `characteristic` counts as: the saved score and
    what changes it, held to the most it may be, with the botch dice a roll of
    it has. Every rule reads a Characteristic from here. A larger total takes
    its `lines`, with the score's `citation` the page that adds it to that
    total, and leaves its `notes` here."""
    if characteristic not in CHARACTERISTICS:
        raise ValueError(f"{characteristic!r} is not a Characteristic.")
    saved = Line(
        source_id=characteristic,
        label=characteristic.capitalize(),
        amount=getattr(context.character, characteristic),
        citation=citation,
    )
    counted = _total(context, "characteristic", saved, characteristic)
    botch_dice, _ = collect_modifiers(
        context, "characteristic", characteristic, affects="botch_dice"
    )
    lines = counted.lines
    return replace(
        counted,
        lines=(*lines, *held_down(context, characteristic, lines)),
        botch_dice=botch_dice,
    )


def characteristic_roll(
    dice: DieSource,
    context: RuleContext,
    characteristic: Characteristic,
    *,
    mode: DieMode,
    ease_factor: int | None = None,
    botch_adjustment: int = 0,
    cant_botch: bool = False,
) -> Roll:
    """Roll a bare Characteristic total plus a die against an Ease Factor
    (DE p. 7, p. 27), with nothing that an Ability would bring to it."""
    breakdown = characteristic_total(context, characteristic)
    target = (
        None if ease_factor is None else roll_ease_factor(ease_factor, context.catalog)
    )
    return roll(
        dice,
        breakdown,
        saga=context.saga,
        mode=mode,
        botch_adjustment=botch_adjustment,
        cant_botch=cant_botch,
        target=target,
        claimed_circumstances=context.claimed_circumstances,
    )


def size_total(context: RuleContext) -> Breakdown:
    """The character's Size: 0 for an average adult, and what changes it. The
    book says how far humans range, -2 to +2, and refuses nothing past it."""
    average = Line(source_id="size", label="Size", amount=0, citation=SIZE_CITATION)
    return _total(context, "size", average)


def _total(
    context: RuleContext,
    kind: Literal["characteristic", "size"],
    base: Line,
    target: Characteristic | None = None,
) -> Breakdown:
    years = age(context)
    child: tuple[Line, ...] = ()
    notes: tuple[str, ...] = ()
    if years is None:
        notes = ("Age unknown, so no child modifier is counted.",)
    elif years < YOUNGEST:
        notes = (f"Aged {years}, and the child modifiers start at {YOUNGEST}.",)
    else:
        child = tuple(
            Line(
                source_id="age",
                label=f"Child aged {years}",
                amount=band.size if kind == "size" else band.characteristics,
                citation=CHILD_CITATION,
            )
            for band in CHILD_BANDS
            if years in band.ages
        )
    modifiers, unknown = collect_modifiers(context, kind, target)
    return Breakdown(
        total_kind=kind,
        lines=(base, *child, *modifiers),
        unknown=unknown,
        notes=notes,
    )
