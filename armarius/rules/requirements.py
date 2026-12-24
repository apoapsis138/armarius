"""Whether a character holds what their type, and what they hold, says they
must and should (DE pp. 62-64).

Pattern: Interpreter over the conditions an entry of the catalog is written
with. No type, Virtue or Flaw is named here.
"""

from __future__ import annotations

from typing import Final, Literal

from ..catalog import (
    AnyOf,
    HasFact,
    Holds,
    HoldsKindVirtue,
    IsOfType,
    MythicCompanionKind,
    Not,
    Required,
    Requirement,
    VirtueOrFlaw,
)
from .context import RuleContext
from .creation import Check, Mark
from .modifiers import held_entries
from .taking import as_created

#: How a condition stands: it is so; only something they have yet to take
#: would make it so; something the catalog lacks may make it so; or what they
#: are or hold keeps it from being so.
_Standing = Literal["met", "lacking", "unknown", "broken"]

_MUST: Final[dict[_Standing, Mark]] = {
    "met": "✔",
    "lacking": "○",
    "unknown": "☞",
    "broken": "✘",
}


def bars(context: RuleContext, need: Requirement) -> bool:
    """Whether `need` says an entry isn't for their type."""
    return need.bars_a_type and _standing(context, need.condition) != "met"


def check_requirements(context: RuleContext) -> tuple[Check, ...]:
    """How each thing their type asks of them stands, and then all that each
    Virtue and Flaw they hold asks. What is met is said of a "must" alone."""
    created = as_created(context)
    found: list[Check] = []
    if allowed := context.catalog.allowance_for(context.character.type):
        found += _asked(created, allowed.requires)
    for entry, taken in held_entries(created)[0]:
        needs = tuple(need for need in entry.requires if not need.bars_a_type)
        found += _asked(created, needs, f"What {entry.label(taken.detail)} requires")
    return tuple(found)


def _asked(
    context: RuleContext, needs: tuple[Requirement, ...], step: str = ""
) -> list[Check]:
    return [
        check
        for need in needs
        if (check := _check(context, need, step or need.name)) is not None
    ]


def _check(context: RuleContext, need: Requirement, step: str) -> Check | None:
    standing = _standing(context, need.condition)
    if need.strength == "should" and standing == "met":
        return None
    words = "Nothing is amiss." if standing == "met" else need.words
    if standing == "unknown":
        words += " Something the catalog doesn't have may be what is asked for."
    mark = _MUST[standing] if need.strength == "must" else "☞"
    return Check(step=step, mark=mark, words=words, citation=need.citation)


def _standing(context: RuleContext, condition: Required) -> _Standing:
    match condition:
        case IsOfType(type=type):
            return "met" if context.character.type == type else "broken"
        case HasFact(fact=fact):
            # An entry the catalog lacks makes no fact so, for any rule.
            facts = (entry.facts for entry, _ in held_entries(context)[0])
            return "met" if any(fact in each for each in facts) else "lacking"
        case Holds():
            return _how_many(context, condition)
        case HoldsKindVirtue():
            return _of_their_kind(context)
        case Not(condition=negated):
            inner = _standing(context, negated)
            opposite: dict[_Standing, _Standing] = {"met": "broken", "unknown": inner}
            return opposite.get(inner, "met")
        case AnyOf(conditions=conditions):
            each = {_standing(context, part) for part in conditions}
            order: tuple[_Standing, ...] = ("met", "unknown", "broken", "lacking")
            return next(standing for standing in order if standing in each)


def _how_many(context: RuleContext, asked: Holds) -> _Standing:
    held, unknown = held_entries(context)
    if asked.entry:
        # One the catalog has yet to have is still known by its id.
        held_now = context.character.virtues_and_flaws
        count, unknown = sum(taken.id == asked.entry for taken in held_now), ()
    else:
        count = sum(_is_of(entry, asked) for entry, _ in held)
    if asked.most is not None and count > asked.most:
        return "broken"
    if count >= asked.least:
        return "met"
    return "unknown" if unknown else "lacking"


def _is_of(entry: VirtueOrFlaw, asked: Holds) -> bool:
    return (
        asked.of_kind in (None, entry.kind)
        and asked.size in (None, entry.size)
        and asked.category in (None, entry.category)
    )


def _of_their_kind(context: RuleContext) -> _Standing:
    chosen = context.character.mythic_kind
    kind = context.catalog.get(chosen or "")
    if not isinstance(kind, MythicCompanionKind):
        return "unknown" if chosen else "lacking"
    held = {taken.id for taken in context.character.virtues_and_flaws}
    return "met" if kind.type_virtue in held else "lacking"
