"""What experience counts for: the points saved in an Art or an Ability, and
what the entries a character holds add to those spent on it as they were made
(DE pp. 69, 91). Nothing here is saved, so taking a point back, or the entry,
takes back what it added."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace
from fractions import Fraction
from itertools import combinations
from math import prod

from ..catalog import CreationChange, VirtueOrFlaw, XpIncrease
from ..records import AbilityKey, AbilityXp, Art, CreationSpend, TakenEntry
from .abilities import ABILITY_STEP, ability_key, ability_row
from .context import RuleContext
from .ledger import spends_of
from .modifiers import held_entries
from .scores import ART_STEP, increased, round_up, score_from_xp, xp_for_score
from .taking import as_created


def counted_xp(context: RuleContext, held: AbilityXp) -> int:
    """What the experience in the Ability counts for. Points given for free, or
    put in by hand, count for themselves alone."""
    increases = _increases(context, held.key)
    if not increases:
        return held.xp
    character = context.character
    row = ability_row(character, held.id, held.detail)
    paid = [
        spend
        for spend in spends_of(character)
        if spend.buys == "abilities"
        and ability_row(character, spend.target, spend.detail) == row
    ]
    return _counted(held.xp, held.xp - held.granted_xp, paid, increases)


def counted_art_xp(context: RuleContext, art: Art) -> int:
    """As `counted_xp`, for an Art, with what others share with it. What is
    shared is worked out from what was spent alone, and no increase is taken of
    it (DE pp. 69, 77)."""
    xp, paid = _art_xp(context, art)
    if increases := _increases(context, art):
        xp = _counted(xp, xp, paid, increases)
    return xp + sum(sum(by_art.values()) for _, by_art in shared_art_xp(context, art))


def shared_art_xp(
    context: RuleContext, art: Art
) -> tuple[tuple[VirtueOrFlaw, dict[Art, int]], ...]:
    """Each entry that has other Arts share what was spent on them with this
    one, and what each of them adds."""
    found: list[tuple[VirtueOrFlaw, dict[Art, int]]] = []
    for entry, _ in held_entries(as_created(context))[0]:
        for shared in entry.creation.shared_xp:
            if art not in shared.arts:
                continue
            by_art: dict[Art, int] = {}
            for other in shared.arts:
                xp, paid = _art_xp(context, other)
                spent = min(xp, sum(each.amount for each in paid))
                if other != art and spent > 0:
                    by_art[other] = round_up(spent * shared.part)
            if by_art:
                found.append((entry, by_art))
    return tuple(found)


def _art_xp(context: RuleContext, art: Art) -> tuple[int, list[CreationSpend]]:
    """The experience saved in the Art, and what was spent on it."""
    character = context.character
    xp = next((held.xp for held in character.arts if held.art == art), 0)
    bought = ("arts", art)
    return xp, [s for s in spends_of(character) if (s.buys, s.target) == bought]


def counted_when_spent(
    context: RuleContext, ability: AbilityKey, spends: Iterable[CreationSpend]
) -> int:
    """What those `spends` alone would count for in the Ability."""
    return _increased(list(spends), _increases(context, ability))


def ability_score(context: RuleContext, held: AbilityXp) -> int:
    """The score its experience has bought (DE p. 49)."""
    return score_from_xp(counted_xp(context, held), ABILITY_STEP)


def next_ability_score_xp(context: RuleContext, held: AbilityXp) -> int:
    """What experience must count for in all to buy its next score (DE p. 49,
    Advancement Table)."""
    return xp_for_score(ability_score(context, held) + 1, ABILITY_STEP)


def art_score(context: RuleContext, art: Art) -> int:
    return score_from_xp(counted_art_xp(context, art), ART_STEP)


def next_art_score_xp(context: RuleContext, art: Art) -> int:
    """As `next_ability_score_xp`, for an Art."""
    return xp_for_score(art_score(context, art) + 1, ART_STEP)


def _increases(context: RuleContext, target: AbilityKey | Art) -> list[XpIncrease]:
    """All that make experience in it count for more, the largest first. What
    they gained later adds nothing to what they were made with."""
    found = [
        each
        for entry, taken in held_entries(as_created(context))[0]
        for each in entry.creation.xp_increases
        if is_about(context, entry, taken, each, target)
    ]
    return sorted(found, key=lambda each: each.part, reverse=True)


def is_about(
    context: RuleContext,
    entry: VirtueOrFlaw,
    taken: TakenEntry,
    change: CreationChange,
    target: AbilityKey | Art,
) -> bool:
    """Whether `change`, one of the entry's, names that Ability or Art, as it
    was `taken`."""
    if change.chosen:
        chosen = context.catalog.aimed_at(entry, taken, change.chosen)
        if chosen is None:
            return False
        if isinstance(target, str):
            return chosen.value == target
        return ability_key(chosen.value, chosen.detail) == target
    if isinstance(target, str):
        return False
    return target.ability_id in context.catalog.grouped(*change.ability_groups)


def _counted(
    xp: int, most: int, paid: list[CreationSpend], increases: Sequence[XpIncrease]
) -> int:
    """`xp` and what is added to so much of what was `paid`, `most` at most,
    as is still in it. A storyguide may have taken some away, which is of the
    stage that has the least added for each point, whatever was spent first."""

    def worth(spend: CreationSpend) -> Fraction:
        parts = (1 + i.part for i in increases if i.apart_from != spend.budget)
        return prod(parts, start=Fraction(1))

    left: list[CreationSpend] = []
    for spend in sorted(paid, key=lambda each: (-worth(each), each.budget)):
        if (room := most - sum(each.amount for each in left)) <= 0:
            break
        left.append(replace(spend, amount=min(room, spend.amount)))
    spent = sum(spend.amount for spend in left)
    return xp - spent + _increased(left, increases)


def _increased(paid: Sequence[CreationSpend], increases: Sequence[XpIncrease]) -> int:
    """What was `paid`, with each increase taken in turn of what the ones before
    it made of it, less what came from the stage that one is apart from. So
    what is counted is kept for each lot of stages that may be left out."""
    named = {each.apart_from for each in increases}
    apart = {each.budget for each in paid if each.budget in named}
    lots = [
        frozenset(lot)
        for size in range(len(apart) + 1)
        for lot in combinations(sorted(apart), size)
    ]
    counted = {
        lot: sum(each.amount for each in paid if each.budget not in lot) for lot in lots
    }
    for increase in increases:
        without = {each for each in apart if each == increase.apart_from}
        counted = {
            lot: xp + increased(more := counted[lot | without], increase.part) - more
            for lot, xp in counted.items()
        }
    return counted[frozenset()]
