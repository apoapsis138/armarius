"""What a character's Virtues cost and their Flaws pay for, and whether they
keep to what their type may start with (DE pp. 61-63).

Pattern: Specification reduced to plain functions. Each type's limits are a
catalog entry, so no type is named here. A type with no such entry has no
points and no checks.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Final

from ..catalog import (
    Citation,
    VirtueFlawAllowance,
    VirtueKind,
    VirtueOrFlaw,
    VirtueSize,
)
from ..records import TakenEntry
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext
from .creation import Check, Mark, in_points
from .modifiers import collect_modifiers, held_entries, matches
from .taking import as_created

#: What one of each size costs, or pays for if it is a Flaw (DE p. 61).
SIZE_POINTS: Final[dict[VirtueSize, int]] = {"free": 0, "minor": 1, "major": 3}


def flaw_points(context: RuleContext) -> Breakdown | None:
    """The points of Flaws they may still take, less than 0 if they have too
    many. None if nothing says how many their type may have."""
    allowed = _allowance(context)
    if allowed is None:
        return None
    return _left(context, "flaw", allowed.flaw_points, allowed)


def virtue_points(context: RuleContext) -> Breakdown | None:
    """The points of Virtues their Flaws pay for and they have yet to spend,
    less than 0 if they have spent too many. None as `flaw_points`."""
    allowed = _allowance(context)
    if allowed is None:
        return None
    return _left(context, "virtue", _paid_for(context, allowed), allowed)


def check_flaws(context: RuleContext) -> Check | None:
    """Whether they have no more Flaws than their type may start with."""
    allowed, budget = _allowance(context), flaw_points(context)
    if allowed is None or budget is None:
        return None
    left = budget.total
    minor = sum(entry.size == "minor" for entry, _ in _counted(context, "flaw"))
    broken: list[str] = []
    if left < 0:
        broken.append(f"{in_points(-left)} of Flaws too many.")
    if allowed.minor_flaws is not None and minor > allowed.minor_flaws:
        broken.append(
            f"{minor} Minor Flaws, and no more than {allowed.minor_flaws} may be taken."
        )
    room = f"Room for {in_points(left)} more." if left else "No room for more."
    return _check(context, "Flaws", broken, room, allowed.citation, budget)


def check_virtues(context: RuleContext) -> Check | None:
    """Whether their Flaws pay for their Virtues, and whether any could."""
    allowed, budget = _allowance(context), virtue_points(context)
    if allowed is None or budget is None:
        return None
    left = budget.total
    spent = _paid_for(context, allowed) - left
    beyond = spent - allowed.virtue_points
    broken: list[str] = []
    if left < 0:
        broken.append(f"{in_points(-left)} of Virtues their Flaws don't pay for.")
    if beyond > 0:
        broken.append(f"{in_points(beyond)} more than any Flaws could pay for.")
    room = f"{in_points(left)} left to spend." if left else "Every point is spent."
    return _check(context, "Virtues", broken, room, allowed.citation, budget)


def check_barred(context: RuleContext) -> Check | None:
    """Every size, category and entry barred to their type, whoever gave it."""
    allowed = _allowance(context)
    if allowed is None:
        return None
    held, _ = held_entries(as_created(context))
    barred = [
        entry.label(taken.detail)
        for entry, taken in held
        if entry.size in allowed.barred_sizes
        or entry.category in allowed.barred_categories
        or not all(matches(need.condition, context) for need in entry.requires)
    ]
    broken = [f"Not for their type: {', '.join(barred)}."] if barred else []
    return Check(
        step="Virtues and Flaws for their type",
        mark="✘" if broken else "✔",
        words=" ".join(broken) or "Nothing their type may not take.",
        citation=allowed.citation,
    )


def _allowance(context: RuleContext) -> VirtueFlawAllowance | None:
    return context.catalog.allowance_for(context.character.type)


def _house_gave(taken: TakenEntry) -> bool:
    """Whether a House gave it, so that it is outside every limit on points
    and on Minor Flaws (DE p. 63)."""
    return taken.grant is not None and taken.grant.by_house


def _held(
    context: RuleContext, kind: VirtueKind
) -> Iterator[tuple[VirtueOrFlaw, TakenEntry]]:
    held, _ = held_entries(as_created(context))
    return ((entry, taken) for entry, taken in held if entry.kind == kind)


def _counted(
    context: RuleContext, kind: VirtueKind
) -> Iterator[tuple[VirtueOrFlaw, TakenEntry]]:
    return (each for each in _held(context, kind) if not _house_gave(each[1]))


def _paid_for(context: RuleContext, allowed: VirtueFlawAllowance) -> int:
    """The points of Virtues that their Flaws pay for."""
    gained = sum(SIZE_POINTS[entry.size] for entry, _ in _counted(context, "flaw"))
    return min(gained * allowed.virtue_points_per_flaw_point, allowed.virtue_points)


def _left(
    context: RuleContext, kind: VirtueKind, start: int, allowed: VirtueFlawAllowance
) -> Breakdown:
    """`start` points, less what each Virtue or Flaw of that kind takes."""
    total_kind = "virtue_points" if kind == "virtue" else "flaw_points"
    modifiers, unknown = collect_modifiers(as_created(context), total_kind)
    first = Line(
        source_id=allowed.id,
        label=(
            "Points of Virtues their Flaws pay for"
            if kind == "virtue"
            else f"Points of Flaws a {allowed.label()} may take"
        ),
        amount=start,
        citation=allowed.citation,
    )
    return Breakdown(
        total_kind=total_kind,
        lines=(first, *modifiers, *(_line(*each) for each in _held(context, kind))),
        unknown=unknown,
    )


def _line(entry: VirtueOrFlaw, taken: TakenEntry) -> Line:
    label, grant = entry.label(taken.detail), taken.grant
    if grant and _house_gave(taken):
        # A saved citation is never taken as verified.
        page = Citation(book=grant.book, page=grant.page, verified=False)
        given = f"{label} (free, {grant.reason})"
        return Line(source_id=entry.id, label=given, amount=0, citation=page)
    points = SIZE_POINTS[entry.size]
    return entry_line(entry, label if points else f"{label} (free)", -points)


def _check(
    context: RuleContext,
    step: str,
    broken: list[str],
    room: str,
    citation: Citation,
    budget: Breakdown,
) -> Check:
    """How a step with points stands. What the catalog lacks counts for
    nothing, so without a limit broken that is only advice."""
    uncounted = any(
        taken.id in budget.unknown and not _house_gave(taken)
        for taken in as_created(context).character.virtues_and_flaws
    )
    mark: Mark = "✘" if broken else "☞" if uncounted else "✔"
    words = broken or [room]
    if uncounted:
        words = [*words, "Something the catalog doesn't have isn't counted."]
    return Check(
        step=step, mark=mark, words=" ".join(words), citation=citation, budget=budget
    )


#: In the order the book makes a character.
VIRTUE_AND_FLAW_CHECKS: tuple[Callable[[RuleContext], Check | None], ...] = (
    check_flaws,
    check_virtues,
    check_barred,
)
