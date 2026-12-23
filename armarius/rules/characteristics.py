"""A character's Characteristics (DE p. 27)."""

from __future__ import annotations

from dataclasses import replace

from ..catalog import DE_BOOK, Citation
from ..records import Characteristic
from .breakdown import Breakdown, Line
from .context import RuleContext
from .modifiers import collect_modifiers

CHARACTERISTIC_CITATION = Citation(book=DE_BOOK, page=27, verified=True)


def characteristic_total(
    context: RuleContext, characteristic: Characteristic
) -> Breakdown:
    """What the character's `characteristic` counts as: the saved score and
    what changes it. Every rule reads a Characteristic from here."""
    saved = Line(
        source_id=characteristic,
        label=characteristic.capitalize(),
        amount=getattr(context.character, characteristic),
        citation=CHARACTERISTIC_CITATION,
    )
    modifiers, unknown = collect_modifiers(context, "characteristic", characteristic)
    return Breakdown(
        total_kind="characteristic", lines=(saved, *modifiers), unknown=unknown
    )


def characteristic_lines(
    context: RuleContext, characteristic: Characteristic, citation: Citation
) -> tuple[Line, ...]:
    """The Characteristic's part of a larger total: its score, cited to the
    page that adds it to that total, then each thing that changes it."""
    score, *changes = characteristic_total(context, characteristic).lines
    return replace(score, citation=citation), *changes
