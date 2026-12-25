"""The Abilities that what a character holds opens to them or closes (DE
pp. 119, 144, 158, 167)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Ability, Citation, Fact, GivenStage, VirtueOrFlaw, folded
from ..records import TakenEntry
from .context import RuleContext
from .modifiers import facts_in_force, held_entries


@dataclass(frozen=True, slots=True, kw_only=True)
class SaidBy:
    """The Virtue or Flaw that opens or closes an Ability, as they hold it."""

    label: str
    citation: Citation


def opener(
    context: RuleContext,
    ability: Ability,
    detail: str,
    stage: str | None = None,
    *,
    only_at_stage: bool = False,
) -> SaidBy | None:
    """The Virtue or Flaw they hold that opens that kind of the Ability to them,
    the one that opens most if several do. `stage` is the id of the creation
    stage they learn it at, and `only_at_stage` leaves out whatever opens the
    Ability at every stage. One whose own experience they learn it with opens
    all that experience is for."""
    stages = (stage,) if only_at_stage else (None, stage)
    found = [
        (
            (fact.target == ability.id, bool(fact.detail), fact.stage is not None),
            _said_by(context, entry, taken),
        )
        for entry, taken, fact in facts_in_force(context, "opens")
        if fact.stage in stages and _names(context, fact, ability, detail)
    ]
    if found:
        return min(found, key=lambda each: each[0])[1]
    gives = context.catalog.budget(stage) if stage else None
    if not isinstance(gives, GivenStage) or not gives.lists(ability, detail):
        return None
    copies = (each for each in held_entries(context)[0] if each[0].id == gives.id)
    return next((_said_by(context, *each) for each in copies), None)


def closer(
    context: RuleContext,
    ability: Ability,
    detail: str,
    *,
    in_play: bool = False,
    leaving_out: str = "",
) -> SaidBy | None:
    """The Virtue or Flaw they hold that closes that kind of the Ability to
    them, whatever opens it. `leaving_out` is the copy id of one not to count,
    to ask whether they could learn it but for that one."""
    return next(
        (
            _said_by(context, entry, taken)
            for entry, taken, fact in facts_in_force(context, "closes")
            if _names(context, fact, ability, detail)
            and not (in_play and fact.creation_only)
            and not (leaving_out and taken.copy_id == leaving_out)
        ),
        None,
    )


def kinds_named(context: RuleContext, ability: Ability) -> set[str]:
    """Each kind of the Ability that something they hold opens by name."""
    return {
        fact.detail
        for *_, fact in facts_in_force(context, "opens")
        if fact.target == ability.id and fact.detail
    }


def _said_by(context: RuleContext, entry: VirtueOrFlaw, taken: TakenEntry) -> SaidBy:
    return SaidBy(label=context.catalog.label(taken), citation=entry.citation)


def _names(context: RuleContext, fact: Fact, ability: Ability, detail: str) -> bool:
    if fact.target == ability.id:
        return not fact.detail or folded(fact.detail) == folded(detail)
    whole = context.catalog.ability_type(ability.type)
    return whole is not None and fact.target == whole.id
