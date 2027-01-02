"""The Abilities that what a character holds opens to them or closes (DE
pp. 119, 144, 158, 167)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog import (
    Ability,
    AbilityFact,
    Citation,
    Closes,
    GivenStage,
    Opens,
    VirtueOrFlaw,
    is_among,
)
from ..records import AbilityKey, AbilityXp, TakenEntry
from .abilities import ABILITY_STEP
from .context import RuleContext
from .ledger import spends_from
from .modifiers import facts_in_force, held_entries
from .scores import xp_for_score
from .taking import is_from_creation


@dataclass(frozen=True, slots=True, kw_only=True)
class SaidBy:
    """The Virtue or Flaw that opens or closes an Ability, as they hold it."""

    label: str
    citation: Citation
    held: TakenEntry
    #: The highest score it opens the Ability to, or the most experience it
    #: opens in all to every Ability it opens; None for any.
    most_score: int | None = None
    most_xp: int | None = None

    @property
    def xp(self) -> int:
        """The most experience it lets one Ability have, if it says a most."""
        if self.most_score is None:
            return self.most_xp or 0
        return xp_for_score(self.most_score + 1, ABILITY_STEP) - 1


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
        for entry, taken, fact in facts_in_force(context, Opens)
        if fact.stage in stages
        and fact.most_score is None
        and is_of(context, fact, ability, detail)
    ]
    if found:
        return min(found, key=lambda each: each[0])[1]
    gives = context.budget(stage) if stage else None
    if not isinstance(gives, GivenStage) or not gives.lists(ability, detail):
        return None
    copies = (each for each in held_entries(context)[0] if each[0].id == gives.id)
    return next((_said_by(context, *each) for each in copies), None)


def openers_so_far(
    context: RuleContext, ability: Ability, detail: str
) -> tuple[SaidBy, ...]:
    """Each Virtue and Flaw they hold that opens that kind of the Ability to
    them only up to a limit and as they are made, the one that opens it furthest
    first."""
    found = [
        replace(_said_by(context, entry, taken), most_score=fact.most_score)
        for entry, taken, fact in facts_in_force(context, Opens)
        if fact.most_score is not None and is_of(context, fact, ability, detail)
    ]
    found += (
        replace(_said_by(context, entry, taken), most_xp=must.xp)
        for entry, taken in held_entries(context)[0]
        if (must := entry.must_spend) and is_among(must.abilities, ability.id, detail)
    )
    return tuple(sorted(found, key=lambda each: each.xp, reverse=True))


def closer(
    context: RuleContext,
    ability: Ability,
    detail: str,
    *,
    stage: str = "",
    in_play: bool = False,
    leaving_out: str = "",
) -> SaidBy | None:
    """The Virtue or Flaw they hold that closes that kind of the Ability to
    them, whatever opens it. `stage` is the id of the creation stage they learn
    it at, if they do at one, and `leaving_out` the copy id of an entry not to
    count, to ask whether they could learn it but for that one."""
    return next(
        (
            _said_by(context, entry, taken)
            for entry, taken, fact in facts_in_force(context, Closes)
            if _closes(context, entry, taken, fact, ability, detail, in_play=in_play)
            and not (fact.creation_only and (in_play or not is_from_creation(taken)))
            and not (leaving_out and taken.copy_id == leaving_out)
            and not _learned_apart(
                context, fact, ability, detail, stage=stage, in_play=in_play
            )
        ),
        None,
    )


def untaught_closer(
    context: RuleContext, ability: Ability, detail: str
) -> SaidBy | None:
    """The Virtue or Flaw they hold that leaves that kind of the Ability to a
    teacher, in play (DE p. 143)."""
    return next(
        (
            _said_by(context, entry, taken)
            for entry, taken, fact in facts_in_force(context, Closes)
            if fact.taught_in_play
            and _closes(context, entry, taken, fact, ability, detail, in_play=True)
        ),
        None,
    )


def _closes(
    context: RuleContext,
    entry: VirtueOrFlaw,
    taken: TakenEntry,
    fact: Closes,
    ability: Ability,
    detail: str,
    *,
    in_play: bool,
) -> bool:
    """Whether the `fact` of that copy of `entry` closes that kind of the
    Ability."""
    if not fact.all_but_chosen:
        return is_of(context, fact, ability, detail)
    asked = AbilityKey(ability.id, detail)
    return not any(
        AbilityKey(each.value, each.detail).matches(asked)
        for each in context.catalog.all_aimed_at(entry, taken, fact.chosen)
    ) and not (
        ability.type == "supernatural"
        and any(
            held.key.matches(asked)
            and _is_from_a_virtue(context, held, in_play=in_play)
            for held in context.character.abilities
        )
    )


def _is_from_a_virtue(context: RuleContext, held: AbilityXp, *, in_play: bool) -> bool:
    """Whether a Virtue they hold gave them the Ability, by the end of creation
    unless they learn it `in_play`. An older gift names no copy of it."""
    return any(
        entry.kind == "virtue"
        and entry.id == grant.by
        and grant.by_copy in ("", taken.copy_id)
        and (in_play or is_from_creation(taken) and not grant.gained)
        for entry, taken in held_entries(context)[0]
        for grant in held.grants
    )


def _learned_apart(
    context: RuleContext,
    fact: Closes,
    ability: Ability,
    detail: str,
    *,
    stage: str,
    in_play: bool,
) -> bool:
    """Whether they learn that kind of the Ability at the one stage the closing
    `fact` is apart from, or did. Of someone first made in play no ledger says
    what that stage taught them, so it is whatever they have that it teaches."""
    if fact.apart_from is None:
        return False
    if stage == fact.apart_from and not in_play:
        return True
    if in_play and not context.character.creation_ledger:
        taught = context.budget(fact.apart_from)
        known = {held.key for held in context.character.abilities if held.xp}
        if not (taught and taught.lists(ability, detail)):
            return False
    else:
        spent = spends_from(context, fact.apart_from)
        known = {spend.ability_key for spend in spent if spend.buys == "abilities"}
    return AbilityKey(ability.id, detail) in known


def kinds_named(context: RuleContext, ability: Ability) -> set[str]:
    """Each kind of the Ability that something they hold opens, or leaves open,
    by name."""
    named = {
        fact.detail
        for *_, fact in facts_in_force(context, Opens)
        if fact.target == ability.id
    }
    named |= {
        ref.detail
        for entry, _ in held_entries(context)[0]
        for ref in (entry.must_spend.abilities if entry.must_spend else ())
        if ref.id == ability.id
    }
    named |= {
        each.detail
        for entry, taken, fact in facts_in_force(context, Closes)
        if fact.all_but_chosen
        for each in context.catalog.all_aimed_at(entry, taken, fact.chosen)
        if each.value == ability.id
    }
    return named - {""}


def _said_by(context: RuleContext, entry: VirtueOrFlaw, taken: TakenEntry) -> SaidBy:
    label = context.catalog.label(taken)
    return SaidBy(label=label, citation=entry.citation, held=taken)


def covered(context: RuleContext, fact: AbilityFact) -> tuple[Ability, ...]:
    """Every Ability the fact names, by itself, its type or a group it is in, by
    name."""
    found = (
        each
        for each in context.catalog.entries.values()
        if isinstance(each, Ability) and is_of(context, fact, each, fact.detail)
    )
    return tuple(sorted(found, key=lambda each: each.name))


def is_of(
    context: RuleContext, fact: AbilityFact, ability: Ability, detail: str
) -> bool:
    """Whether the fact names that kind of the Ability, its whole type or a
    group it is in."""
    if fact.names(AbilityKey(ability.id, detail)):
        return True
    whole = context.catalog.ability_type(ability.type)
    if whole is not None and fact.target == whole.id:
        return True
    return ability.id in context.catalog.grouped(fact.target or "")
