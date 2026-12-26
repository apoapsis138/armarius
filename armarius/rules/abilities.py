"""The Abilities a character has, and what experience has bought in them (DE
pp. 49, 157)."""

from __future__ import annotations

from ..catalog import DE_BOOK, Ability, Citation, folded
from ..records import AbilityXp, Character
from .context import RuleContext
from .modifiers import facts_in_force
from .scores import score_from_xp, xp_for_score

USE_CITATION = Citation(book=DE_BOOK, page=157, verified=True)

#: Experience points for each point of an Ability's score (DE p. 49).
ABILITY_STEP = 5


def ability_score(held: AbilityXp) -> int:
    """The score its experience points have bought (DE p. 49)."""
    return score_from_xp(held.xp, ABILITY_STEP)


def ability_key(ability_id: str, detail: str) -> tuple[str, str]:
    """An Ability as it compares: one in another case is the same one."""
    return ability_id, folded(detail)


def ability_held(character: Character, ability_id: str, detail: str) -> AbilityXp:
    """What more experience in the Ability adds to: the one the character has, else
    one differing only in case, else one with nothing in it yet."""
    records = character.abilities
    exact = (a for a in records if (a.id, a.detail) == (ability_id, detail))
    key = ability_key(ability_id, detail)
    alike = (a for a in records if ability_key(a.id, a.detail) == key)
    return next(exact, None) or next(
        alike, AbilityXp(id=ability_id, detail=detail, xp=0)
    )


def ability_row(character: Character, ability_id: str, detail: str) -> tuple[str, str]:
    """Which Ability of theirs that is: the one more experience would go into,
    since two they hold may differ only in case, or how it compares if they
    have none."""
    held = ability_held(character, ability_id, detail)
    if held in character.abilities:
        return held.id, held.detail
    return ability_key(ability_id, detail)


def next_ability_score_xp(held: AbilityXp) -> int:
    """The experience points its next score costs in all (DE p. 49,
    Advancement Table)."""
    return xp_for_score(ability_score(held) + 1, ABILITY_STEP)


def ignores_specialties(context: RuleContext) -> bool:
    """Whether something they hold keeps any specialty of theirs from counting
    (DE p. 149)."""
    return any(True for _ in facts_in_force(context, "ignores_specialties"))


def specialty_in_use(context: RuleContext, held: AbilityXp) -> str:
    """The specialty of theirs that may add to the Ability, if any may."""
    return "" if ignores_specialties(context) else held.specialty


def takes_specialization(context: RuleContext, ability: Ability) -> bool:
    """Whether whoever learns the Ability should have a specialty in it: as the
    Ability says, or else as its type does (DE p. 157)."""
    if ability.takes_specialization is not None:
        return ability.takes_specialization
    rule = context.catalog.ability_type(ability.type)
    return rule is None or rule.takes_specialization


def lacks_specialization(context: RuleContext, held: AbilityXp) -> bool:
    """Whether they have experience in an Ability, but not the specialty they
    should have in it. One the catalog lacks asks for none, and nor does any of
    theirs while no specialty counts."""
    ability = context.catalog.get(held.id)
    return (
        isinstance(ability, Ability)
        and held.xp > 0
        and not held.specialty
        and takes_specialization(context, ability)
        and not ignores_specialties(context)
    )
