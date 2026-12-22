"""Data-driven `Modifier` Interpreter (ADR 0002).

Walks a character's saved catalog entries, resolves each against
`context.catalog`, evaluates any `when` condition against `context`, and
collects every matching `Modifier` as a provenance-bearing `Line`. Entries
missing from the catalog are reported in `unknown` rather than dropped.
"""

from __future__ import annotations

from ..catalog import Condition, HasState, TotalKind, VirtueOrFlaw
from .breakdown import Line
from .context import RuleContext


def matches(condition: Condition | None, context: RuleContext) -> bool:
    """Evaluate a data-driven modifier `condition` against `context`."""
    if condition is None:
        return True
    match condition:
        case HasState(state=state):
            return state in context.character.states


def held_virtues_and_flaws(
    context: RuleContext,
) -> tuple[list[tuple[VirtueOrFlaw, str]], tuple[str, ...]]:
    """Each Virtue and Flaw that counts, with its label, and the ids the
    catalog has no Virtue or Flaw for.

    Non-repeatable catalog entries count at most once even if repeated on the
    character record (DE p. 63); repeatable entries count per occurrence.
    """
    held: list[tuple[VirtueOrFlaw, str]] = []
    unknown: dict[str, None] = {}
    seen: set[str] = set()
    for taken in context.character.virtues_and_flaws:
        entry = context.catalog.get(taken.id)
        if not isinstance(entry, VirtueOrFlaw):
            unknown[taken.id] = None
        elif entry.repeatable or entry.id not in seen:
            seen.add(entry.id)
            held.append((entry, entry.label(taken.detail)))
    return held, tuple(unknown)


def collect_modifiers(
    context: RuleContext,
    total_kind: TotalKind,
) -> tuple[tuple[Line, ...], tuple[str, ...]]:
    """Matching modifier `Line`s for `total_kind` and any unknown entry ids."""
    held, unknown = held_virtues_and_flaws(context)
    lines = tuple(
        Line(
            source_id=entry.id,
            label=label,
            amount=modifier.amount,
            citation=entry.citation,
        )
        for entry, label in held
        for modifier in entry.modifiers
        if modifier.total == total_kind and matches(modifier.when, context)
    )
    return lines, unknown
