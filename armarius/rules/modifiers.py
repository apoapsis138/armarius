"""Data-driven `Modifier` Interpreter (ADR 0002).

Walks a character's saved catalog entries, resolves each against
`context.catalog`, evaluates any `when` condition against `context`, and
collects every matching `Modifier` as a provenance-bearing `Line`. Entries
missing from the catalog are reported in `unknown` rather than dropped.
"""

from __future__ import annotations

from ..catalog import Condition, HasState, TotalKind
from .breakdown import Line
from .context import RuleContext


def matches(condition: Condition | None, context: RuleContext) -> bool:
    """Evaluate a data-driven modifier `condition` against `context`."""
    if condition is None:
        return True
    match condition:
        case HasState(state=state):
            return state in context.character.states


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
            if modifier.total == total_kind and matches(modifier.when, context):
                lines.append(
                    Line(
                        source_id=entry.id,
                        label=entry.name,
                        amount=modifier.amount,
                        citation=entry.citation,
                    )
                )
    return tuple(lines), tuple(unknown)
