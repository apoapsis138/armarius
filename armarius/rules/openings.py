"""The Abilities that what a character holds opens to them or closes (DE
pp. 119, 144, 158, 167)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Ability, Citation, Fact, VirtueOrFlaw, folded
from ..records import TakenEntry
from .context import RuleContext
from .modifiers import facts_in_force


@dataclass(frozen=True, slots=True, kw_only=True)
class SaidBy:
    """The Virtue or Flaw that opens or closes an Ability, as they hold it."""

    label: str
    citation: Citation


def opener(
    context: RuleContext,
    ability: Ability,
    detail: str | None = None,
    stage: str | None = None,
    *,
    past_its_list: bool = False,
) -> SaidBy | None:
    """The Virtue or Flaw they hold that opens the Ability to them, one that
    opens its whole type before one that names it. No `detail` is any kind of
    it. `stage` is the id of the creation stage they learn it at, and
    `past_its_list` asks for one that opens the Ability at that stage alone,
    which counts whatever Abilities the stage lists."""
    stages = (stage,) if past_its_list else (None, stage)
    found = [
        (fact.target == ability.id, _said_by(entry, taken))
        for entry, taken, fact in facts_in_force(context, "opens")
        if fact.stage in stages
        and _names(context, fact, ability)
        and (not fact.detail or detail is None or _is_kind(fact, detail))
    ]
    return min(found, key=lambda each: each[0])[1] if found else None


def closer(
    context: RuleContext,
    ability: Ability,
    detail: str | None = None,
    *,
    in_play: bool = False,
    leaving_out: str | None = None,
) -> SaidBy | None:
    """The Virtue or Flaw they hold that closes the Ability to them, whatever
    opens it. No `detail` is every kind of it. `leaving_out` is the copy id of
    one not to count, to ask whether they could learn it but for that one."""
    return next(
        (
            _said_by(entry, taken)
            for entry, taken, fact in facts_in_force(context, "closes")
            if _names(context, fact, ability)
            and not (in_play and fact.creation_only)
            and (not fact.detail or (detail is not None and _is_kind(fact, detail)))
            and (leaving_out is None or taken.copy_id != leaving_out)
        ),
        None,
    )


def _said_by(entry: VirtueOrFlaw, taken: TakenEntry) -> SaidBy:
    return SaidBy(label=entry.label(taken.detail), citation=entry.citation)


def _names(context: RuleContext, fact: Fact, ability: Ability) -> bool:
    whole = context.catalog.ability_type(ability.type)
    return fact.target == ability.id or (whole is not None and fact.target == whole.id)


def _is_kind(fact: Fact, detail: str) -> bool:
    return folded(fact.detail) == folded(detail)
