"""Which Supernatural Abilities a character may start with (DE p. 64).

A Virtue gives most of them. The Gift lets someone have one with no Virtue, and
casting Hermetic magic is the one a magus has.
"""

from __future__ import annotations

from typing import Final

from ..catalog import DE_BOOK, Ability, Citation
from ..records import AbilityKey, AbilityXp
from .abilities import ability_key
from .context import RuleContext
from .counted_xp import counted_when_spent
from .creation import Check
from .ledger import listed, spends_of
from .modifiers import has_the_gift
from .openings import opener, openers_so_far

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
        words = ""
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
    allowed = context.allowance
    is_spent = allowed is not None and allowed.gift_is_hermetic
    return int(not is_spent and has_the_gift(context))


def _with_no_virtue(context: RuleContext) -> list[tuple[AbilityKey, str]]:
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
    experience went into it. Experience past a limit that something sets is only
    for The Gift to cover. `check_access` marks it for whoever has none."""
    spent = [
        spend
        for spend in spends_of(context.character)
        if spend.buys == "abilities" and spend.ability_key == held.key
    ]
    if not spent:
        return opener(context, ability, held.detail) is not None
    opened = {
        stage: opener(context, ability, held.detail, stage) is not None
        for stage in {spend.budget for spend in spent}
    }
    unopened = [spend for spend in spent if not opened[spend.budget]]
    limited = openers_so_far(context, ability, held.detail)
    if limited and not _most_with_no_virtue(context):
        return True
    counted = counted_when_spent(context, held.key, unopened)
    return not unopened or any(counted <= each.xp for each in limited)
