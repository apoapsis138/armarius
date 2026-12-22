"""Data-driven `Modifier` Interpreter (ADR 0002).

Walks a character's saved catalog entries, resolves each against the loaded
`Catalog`, and collects every matching `Modifier` as a provenance-bearing
`Line`. Entries missing from the catalog are reported in `unknown` rather
than dropped, and duplicate occurrences of a non-repeatable entry are
counted once (DE p. 63).
"""

from __future__ import annotations

from ..catalog import Catalog, TotalKind
from .breakdown import Line
from .context import RuleContext


def collect_modifiers(
    context: RuleContext,
    catalog: Catalog,
    total_kind: TotalKind,
) -> tuple[tuple[Line, ...], tuple[str, ...]]:
    """Matching modifier `Line`s for `total_kind` and any unknown entry ids."""
    lines: list[Line] = []
    unknown: list[str] = []
    seen_known: set[str] = set()
    seen_unknown: set[str] = set()
    for taken in context.character.virtues_and_flaws:
        entry = catalog.get(taken.id)
        if entry is None:
            if taken.id not in seen_unknown:
                seen_unknown.add(taken.id)
                unknown.append(taken.id)
            continue
        if entry.id in seen_known:
            continue
        seen_known.add(entry.id)
        for modifier in entry.modifiers:
            if modifier.total == total_kind:
                lines.append(
                    Line(
                        label=entry.name,
                        amount=modifier.amount,
                        citation=entry.citation,
                    )
                )
    return tuple(lines), tuple(unknown)
