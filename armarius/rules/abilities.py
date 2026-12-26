"""The Abilities a character has, and what experience has bought in them (DE
pp. 49, 157)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import DE_BOOK, Ability, AbilityType, Citation, folded
from ..records import AbilityXp, Character
from .context import RuleContext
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


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityStanding:
    """One Ability a character holds, with its catalog type and advancement
    figures ready for a page."""

    ability_id: str
    detail: str
    name: str
    #: None when no loaded pack defines `ability_id`.
    type: AbilityType | None
    specialty: str
    score: int
    xp: int
    next_score_xp: int
    citation: Citation | None = None


def ability_standing(context: RuleContext) -> tuple[AbilityStanding, ...]:
    """Each Ability `context.character` holds, with its type, saved specialty,
    score, xp held and xp for its next score (DE p. 49). An Ability missing
    from loaded packs is kept with `type=None`."""
    rows: list[AbilityStanding] = []
    for held in context.character.abilities:
        entry = context.catalog.get(held.id)
        if isinstance(entry, Ability):
            name = entry.label(held.detail)
            ability_type: AbilityType | None = entry.type
            citation: Citation | None = entry.citation
        else:
            name = f"{held.id} ({held.detail})" if held.detail else held.id
            ability_type = None
            citation = None
        rows.append(
            AbilityStanding(
                ability_id=held.id,
                detail=held.detail,
                name=name,
                type=ability_type,
                specialty=held.specialty,
                score=ability_score(held),
                xp=held.xp,
                next_score_xp=next_ability_score_xp(held),
                citation=citation,
            )
        )
    return tuple(rows)


def takes_specialization(context: RuleContext, ability: Ability) -> bool:
    """Whether whoever learns the Ability should have a specialty in it: as the
    Ability says, or else as its type does (DE p. 157)."""
    if ability.takes_specialization is not None:
        return ability.takes_specialization
    rule = context.catalog.ability_type(ability.type)
    return rule is None or rule.takes_specialization


def lacks_specialization(context: RuleContext, held: AbilityXp) -> bool:
    """Whether they have experience in an Ability, but not the specialty they
    should have in it. One the catalog lacks asks for none."""
    ability = context.catalog.get(held.id)
    return (
        isinstance(ability, Ability)
        and held.xp > 0
        and not held.specialty
        and takes_specialization(context, ability)
    )
