"""What a character carries, as the rules count it."""

from __future__ import annotations

from ..catalog import DE_BOOK, Citation
from .breakdown import Breakdown, Line
from .context import RuleContext

ENCUMBRANCE_CITATION = Citation(book=DE_BOOK, page=403, verified=True)


def encumbrance_total(context: RuleContext) -> Breakdown:
    """How much what they carry hinders them, never below 0 (DE p. 403)."""
    carried = Line(
        source_id="encumbrance",
        label="Encumbrance",
        amount=context.character.encumbrance,
        citation=ENCUMBRANCE_CITATION,
    )
    return Breakdown(
        total_kind="encumbrance", lines=(carried,) if carried.amount else ()
    )
