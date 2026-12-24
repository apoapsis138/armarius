"""Data-driven `Modifier` Interpreter (ADR 0002).

Walks a character's saved catalog entries, resolves each against
`context.catalog`, evaluates any `when` condition against `context`, and
collects every matching `Modifier` as a provenance-bearing `Line`. Entries
missing from the catalog are reported in `unknown` rather than dropped.
"""

from __future__ import annotations

from dataclasses import replace

from ..catalog import (
    TARGETS,
    Condition,
    FactName,
    HasState,
    InCircumstance,
    Modifier,
    ModifierAim,
    TotalKind,
    VirtueOrFlaw,
    check_modifier_aim,
    check_target,
)
from ..records import TakenEntry
from .breakdown import Line, entry_line
from .context import RuleContext


def matches(condition: Condition | None, context: RuleContext) -> bool:
    """Whether a catalog entry's `condition` is met. A state counts only while
    something they hold lets them be in it."""
    if condition is None:
        return True
    match condition:
        case HasState(state=state):
            entered = state in context.character.states
            return entered and state in fact_targets(context, "may_enter")
        case InCircumstance(circumstance=circumstance):
            return circumstance in context.claimed_circumstances


def held_entries(
    context: RuleContext,
) -> tuple[list[tuple[VirtueOrFlaw, TakenEntry]], tuple[str, ...]]:
    """Each Virtue and Flaw that counts, with what the character keeps of it,
    and the ids the catalog has no Virtue or Flaw for.

    A copy past what the entry may be taken, in all or with one detail, doesn't
    count even if the character record has it (DE p. 63).
    """
    held: list[tuple[VirtueOrFlaw, TakenEntry]] = []
    unknown: dict[str, None] = {}
    counted: dict[str, list[str]] = {}
    for taken in context.character.virtues_and_flaws:
        entry = context.catalog.get(taken.id)
        if not isinstance(entry, VirtueOrFlaw):
            unknown[taken.id] = None
        elif entry.has_room(taken.detail, counted.setdefault(entry.id, [])):
            counted[entry.id].append(taken.detail)
            held.append((entry, taken))
    return held, tuple(unknown)


def held_virtues_and_flaws(
    context: RuleContext,
) -> tuple[list[tuple[VirtueOrFlaw, str]], tuple[str, ...]]:
    """`held_entries`, each with its label in place of its detail."""
    held, unknown = held_entries(context)
    return [(entry, entry.label(taken.detail)) for entry, taken in held], unknown


def social_statuses(
    context: RuleContext,
) -> tuple[tuple[tuple[VirtueOrFlaw, str], ...], tuple[str, ...]]:
    """The Social Status entries held, which alone give a rank (DE pp. 45,
    47), each with its label, and the ids the catalog doesn't have, any of
    which may be one."""
    held, unknown = held_virtues_and_flaws(context)
    return tuple(h for h in held if h[0].category == "social_status"), unknown


def declared_circumstances(context: RuleContext) -> frozenset[str]:
    """Every circumstance the held Virtues and Flaws name, for any total."""
    return frozenset(
        modifier.circumstance
        for entry, _ in held_entries(context)[0]
        for modifier in entry.modifiers
        if modifier.circumstance
    )


def fact_targets(context: RuleContext, name: FactName) -> frozenset[str]:
    """What the facts called `name` of the Virtues and Flaws they hold name."""
    return frozenset(
        fact.target
        for entry, _ in held_entries(context)[0]
        for fact in entry.facts_named(name)
        if fact.target is not None
    )


def has_the_gift(context: RuleContext) -> bool:
    """Whether a Virtue they hold gives them The Gift (DE p. 83)."""
    return any(
        entry.facts_named("has_the_gift") for entry, _ in held_entries(context)[0]
    )


def is_opened(context: RuleContext, entry_id: str) -> bool:
    """Whether a Virtue or Flaw they hold opens that entry to them, as Redcap
    does House Mercere (DE p. 105)."""
    return entry_id in fact_targets(context, "opens")


def _matches_target(
    modifier: Modifier,
    total_kind: TotalKind,
    target: str | None,
    detail: str,
) -> bool:
    if modifier.total != total_kind:
        return False
    spec = TARGETS.get(total_kind)
    if spec is not None and not spec.required:
        if modifier.target is None:
            return True
        if modifier.target != target:
            return False
        return modifier.detail in ("", detail)
    return modifier.target == target


def collect_modifiers(
    context: RuleContext,
    total_kind: TotalKind,
    target: str | None = None,
    *,
    detail: str = "",
    affects: ModifierAim = "total",
) -> tuple[tuple[Line, ...], tuple[str, ...]]:
    """Matching modifier `Line`s for `total_kind` (and optional `target`,
    `detail` and `affects`), and any unknown entry ids. ValueError for a
    target, detail or aim it doesn't have."""
    check_target(total_kind, target, detail)
    check_modifier_aim(total_kind, affects)
    held, unknown = held_virtues_and_flaws(context)
    lines = tuple(
        replace(
            entry_line(entry, label, modifier.amount),
            circumstance=modifier.circumstance,
        )
        for entry, label in held
        for modifier in entry.modifiers
        if modifier.affects == affects
        and _matches_target(modifier, total_kind, target, detail)
        and matches(modifier.when, context)
    )
    return lines, unknown
