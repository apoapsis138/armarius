"""What a roll with an Ability teaches or costs when a Virtue or Flaw alone
decided it (DE p. 123)."""

from __future__ import annotations

from dataclasses import replace

from ..catalog import DecidedRollTeaches
from ..records import AbilityKey, Character
from .abilities import ability_held
from .context import RuleContext
from .experience import with_ability
from .modifiers import facts_in_force
from .rolls import Roll


def decided_xp(context: RuleContext, made: Roll, ability: AbilityKey) -> int:
    """The experience in `ability` that `made` with it gives for having succeeded
    only by what something they hold added, or takes, below 0, for having failed
    only by what it took. A botch fails by itself."""
    if made.target is None or made.botched:
        return 0
    met = made.total >= made.target.amount
    for entry, _, fact in facts_in_force(context, DecidedRollTeaches):
        if not fact.names(ability):
            continue
        for line in made.breakdown.lines:
            if line.source_id != entry.id or (line.amount > 0) != met:
                continue
            others = tuple(e for e in made.breakdown.lines if e is not line)
            without = replace(made, breakdown=replace(made.breakdown, lines=others))
            if (without.total >= made.target.amount) != met:
                return fact.amount if met else -fact.amount
    return 0


def with_decided_xp(
    context: RuleContext, made: Roll, ability: AbilityKey
) -> tuple[Character, int]:
    """The character once `made` has taught or cost them that, and how much it
    was: never more than they have. ValueError if that is nothing."""
    gained = decided_xp(context, made, ability)
    if not gained:
        raise ValueError("Nothing they hold decided that roll by itself.")
    held = ability_held(context.character, ability.ability_id, ability.detail)
    gained = max(gained, -held.xp)
    if not gained:
        raise ValueError("They have no experience in it to lose.")
    left = held.xp + gained
    # What they were given for free can be lost too.
    given = min(held.granted_xp, left)
    after = replace(
        held,
        xp=left,
        granted_xp=given,
        grants=held.grants if given else (),
        specialty=held.specialty if left else "",
    )
    return with_ability(context.character, after), gained
