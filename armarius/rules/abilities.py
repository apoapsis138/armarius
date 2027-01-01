"""The Abilities a character has and their specialties (DE pp. 49, 157)."""

from __future__ import annotations

from ..catalog import DE_BOOK, Ability, Citation, IgnoresSpecialties
from ..records import AbilityKey, AbilityXp, Character
from .context import RuleContext
from .modifiers import facts_in_force

USE_CITATION = Citation(book=DE_BOOK, page=157, verified=True)

#: Experience points for each point of an Ability's score (DE p. 49).
ABILITY_STEP = 5


def ability_key(ability_id: str, detail: str) -> AbilityKey:
    """An Ability as it compares: one in another case is the same one."""
    return AbilityKey(ability_id, detail)


def blank_problem(ability: Ability, detail: str) -> str:
    """Why `detail` doesn't say which kind of the Ability is meant; empty if it
    does."""
    if detail and not ability.has_blank:
        return f"{ability.name} is a single Ability, with no kinds."
    if ability.has_blank and not detail:
        return f"Which one has to be said: {ability.label()}."
    return ""


def ability_held(character: Character, ability_id: str, detail: str) -> AbilityXp:
    """What more experience in the Ability adds to: the one the character has, else
    one with nothing in it yet."""
    key = AbilityKey(ability_id, detail)
    return next(
        (held for held in character.abilities if held.key == key),
        AbilityXp(id=key.ability_id, detail=key.detail, xp=0),
    )


def ignores_specialties(context: RuleContext) -> bool:
    """Whether something they hold keeps any specialty of theirs from counting
    (DE p. 149)."""
    return any(True for _ in facts_in_force(context, IgnoresSpecialties))


def specialty_in_use(context: RuleContext, held: AbilityXp) -> str:
    """The specialty of theirs that may add to the Ability, if any may: none in
    one they have no experience in (DE p. 157)."""
    return held.specialty if held.xp and not ignores_specialties(context) else ""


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
