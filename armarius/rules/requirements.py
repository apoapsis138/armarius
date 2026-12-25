"""Whether a character holds what their type, and what they hold, says they
must and should, and only what may be held together (DE pp. 62-64).

Pattern: Interpreter over the conditions an entry of the catalog is written
with. No type, Virtue or Flaw is named here.
"""

from __future__ import annotations

from itertools import combinations
from typing import Final

from ..catalog import DE_BOOK, Citation, Holds, Requirement, VirtueOrFlaw
from .context import RuleContext
from .creation import Check, Mark
from .modifiers import (
    Standing,
    facts_in_force,
    held_entries,
    social_statuses,
    standing,
)
from .taking import as_created

STATUS_CITATION = Citation(book=DE_BOOK, page=63, verified=True)

_MUST: Final[dict[Standing, Mark]] = {
    "met": "✔",
    "lacking": "○",
    "unknown": "☞",
    "broken": "✘",
}


def bars(context: RuleContext, need: Requirement) -> bool:
    """Whether `need` says an entry isn't for their type."""
    return need.bars_a_type and standing(need.condition, context) != "met"


def check_requirements(context: RuleContext) -> tuple[Check, ...]:
    """How each thing their type asks of them stands, and then all that each
    Virtue and Flaw they hold asks. What is met is said of a "must" alone. One
    they hold may not be held without what it needs, so that is marked as what
    it can't be held with is."""
    created = as_created(context)
    found: list[Check] = []
    if allowed := context.catalog.allowance_for(context.character.type):
        found += _asked(created, allowed.requires)
    for entry, taken in held_entries(created)[0]:
        needs = tuple(
            need
            for need in entry.requires
            if not (need.bars_a_type or need.allows_beside)
        )
        found += _asked(created, needs, f"What {entry.label(taken.detail)} requires")
    return tuple(found)


def check_social_statuses(context: RuleContext) -> Check | None:
    """Whether each two Social Statuses they hold may be held together, which
    the book lets no one do unless either says so (DE p. 63). None if they hold
    fewer. One the catalog lacks counts for nothing, and an entry that may be
    taken more than once may be held with itself."""
    held, _ = social_statuses(as_created(context))
    if len(held) < 2:
        return None
    apart = [
        f"{label} and {other_label}"
        for (entry, label), (other, other_label) in combinations(held, 2)
        if entry.id != other.id and not _go_together(entry, other)
    ]
    return Check(
        step="Social Statuses together",
        mark="✘" if apart else "✔",
        words=f"Neither says it may be held with the other: {', '.join(apart)}."
        if apart
        else "Each may be held with the others.",
        citation=STATUS_CITATION,
    )


def check_good_reputations(context: RuleContext) -> tuple[Check, ...]:
    """Each Virtue or Flaw that lets them have no good Reputation while another
    gives them one (DE pp. 134-135, 146). A Reputation the storyguide added is
    the storyguide's ruling, which `check_reputations` speaks of."""
    created = as_created(context)
    giving = [
        entry.label(taken.detail)
        for entry, taken in held_entries(created)[0]
        if not all(reputation.bad for reputation in entry.grants.reputations)
    ]
    if not giving:
        return ()
    return tuple(
        Check(
            step="Good Reputations",
            mark="✘",
            words=f"{entry.label(taken.detail)} lets no one have a good Reputation, "
            f"as they have from {', '.join(giving)}.",
            citation=entry.citation,
        )
        for entry, taken, _ in facts_in_force(created, "bars_positive_reputation")
    )


def _go_together(one: VirtueOrFlaw, other: VirtueOrFlaw) -> bool:
    return any(
        need.allows_beside and need.condition.is_of(second)
        for first, second in ((one, other), (other, one))
        for need in first.requires
        if isinstance(need.condition, Holds)
    )


def _asked(
    context: RuleContext, needs: tuple[Requirement, ...], entry_step: str = ""
) -> list[Check]:
    return [
        check
        for need in needs
        if (check := _check(context, need, entry_step)) is not None
    ]


def _check(context: RuleContext, need: Requirement, entry_step: str) -> Check | None:
    stands = standing(need.condition, context)
    if need.strength == "should" and stands == "met":
        return None
    words = "Nothing is amiss." if stands == "met" else need.words
    if stands == "unknown":
        words += " Something the catalog doesn't have may be what is asked for."
    if entry_step and stands == "lacking":
        stands = "broken"
    mark = _MUST[stands] if need.strength == "must" else "☞"
    step = entry_step or need.name
    return Check(step=step, mark=mark, words=words, citation=need.citation)
