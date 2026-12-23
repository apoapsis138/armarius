"""Personality Traits, and what is rolled with one (DE p. 28)."""

from __future__ import annotations

from ..catalog import DE_BOOK, Citation
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext

PERSONALITY_CITATION = Citation(book=DE_BOOK, page=28, verified=True)


def personality_roll(
    context: RuleContext, *, trait: str, ease_factor: int
) -> tuple[Breakdown, Line]:
    """What is added to the die for a Personality roll, the Trait and nothing
    else, and the Ease Factor it has to reach (DE p. 28). ValueError for a
    Trait the character doesn't have, or an Ease Factor its table doesn't."""
    character = context.character
    held = next((t for t in character.personality_traits if t.name == trait), None)
    if held is None:
        raise ValueError(f"{character.name} has no such Personality Trait.")
    table = context.catalog.table_for("personality_ease_factor")
    if table is None or table.lookup(ease_factor) is None:
        raise ValueError(f"A Personality roll has no Ease Factor {ease_factor}.")
    line = Line(
        source_id="personality_trait",
        label=f"Personality Trait: {held.name}",
        amount=held.score,
        citation=PERSONALITY_CITATION,
    )
    return (
        Breakdown(total_kind="personality", lines=(line,)),
        entry_line(table, "Ease Factor", ease_factor),
    )
