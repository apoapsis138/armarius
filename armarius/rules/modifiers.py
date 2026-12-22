"""Data-driven `Modifier` Interpreter (ADR 0002).

Walks a character's saved catalog entries, resolves each against
`context.catalog`, and collects every matching `Modifier` as a
provenance-bearing `Line`. Entries missing from the catalog are reported in
`unknown` rather than dropped.
"""

from __future__ import annotations

from ..catalog import TotalKind
from .breakdown import Line
from .context import RuleContext


def collect_modifiers(
    context: RuleContext,
    total_kind: TotalKind,
) -> tuple[tuple[Line, ...], tuple[str, ...]]:
    """Matching modifier `Line`s for `total_kind` and any unknown entry ids."""
    lines: list[Line] = []
    unknown: list[str] = []
    for taken in context.character.virtues_and_flaws:
        entry = context.catalog.get(taken.id)
        if entry is None:
            unknown.append(taken.id)
            continue
        for modifier in entry.modifiers:
            if modifier.total == total_kind:
                lines.append(
                    Line(
                        source_id=entry.id,
                        label=entry.name,
                        amount=modifier.amount,
                        citation=entry.citation,
                    )
                )
    return tuple(lines), tuple(unknown)
