"""Which Supernatural Abilities a character may start with (DE p. 64).

A Virtue gives most of them. The Gift lets someone have one with no Virtue, and
casting Hermetic magic is the one a magus has.
"""

from __future__ import annotations

from typing import Final

from ..catalog import DE_BOOK, Ability, Citation
from ..records import AbilityXp
from .abilities import ability_key
from .context import RuleContext
from .creation import Check
from .ledger import listed, spends_of
from .modifiers import has_the_gift
from .openings import opener, opener_so_far

SUPERNATURAL_CITATION: Final = Citation(book=DE_BOOK, page=64, verified=True)


def check_supernatural_abilities(context: RuleContext) -> Check | None:
    """Whether they have no more Supernatural Abilities than The Gift lets
    them, beside those a Virtue or Flaw gives or opens to them. None if they
    have no such Ability. One the catalog lacks counts for nothing."""
    learned = _with_no_virtue(context)
    if not learned:
        return None
    most = _most_with_no_virtue(context)
    names = listed({label for _, label in learned})
    if len(learned) <= most:
        words = f"The Gift lets them have {names} with no Virtue."
    elif most:
        words = f"The Gift lets them have only one of these with no Virtue: {names}."
    else:
        words = f"They need a Virtue to have {names}."
    return Check(
        step="Supernatural Abilities",
        mark="✔" if len(learned) <= most else "✘",
        words=words,
        citation=SUPERNATURAL_CITATION,
    )


def may_learn(context: RuleContext, ability: Ability, detail: str) -> bool:
    """Whether The Gift lets them have the Supernatural Ability, of that kind,
    with no Virtue: it is the one they have, or they have yet to choose one."""
    learned = [key for key, _ in _with_no_virtue(context)]
    if (asked := ability_key(ability.id, detail)) not in learned:
        learned.append(asked)
    return ability.type == "supernatural" and (
        len(learned) <= _most_with_no_virtue(context)
    )


def _most_with_no_virtue(context: RuleContext) -> int:
    return int(context.character.type != "magus" and has_the_gift(context))


def _with_no_virtue(context: RuleContext) -> list[tuple[tuple[str, str], str]]:
    """The key and label of each Supernatural Ability they have experience in
    that nothing they hold gives or opens to them."""
    return [
        (ability_key(held.id, held.detail), ability.label(held.detail))
        for held in context.character.abilities
        if isinstance(ability := context.catalog.get(held.id), Ability)
        and ability.type == "supernatural"
        and held.xp
        and not held.grants
        and not _is_opened(context, ability, held)
    ]


def _is_opened(context: RuleContext, ability: Ability, held: AbilityXp) -> bool:
    """Whether something they hold opens it to them at every stage whose
    experience went into it."""
    stages = {
        spend.budget
        for spend in spends_of(context.character)
        if ability_key(spend.target, spend.detail) == ability_key(held.id, held.detail)
    }
    if stages and opener_so_far(context, ability, held.detail):
        return True
    return all(
        opener(context, ability, held.detail, stage) for stage in stages or {None}
    )
