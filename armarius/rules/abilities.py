"""Using an Ability (DE p. 157 and p. 158)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import DE_BOOK, Ability, AbilityType, Citation
from ..records import AbilityXp, Characteristic
from .breakdown import Breakdown, Line, entry_line
from .characteristics import characteristic_total
from .context import RuleContext
from .modifiers import collect_modifiers
from .scores import score_from_xp, xp_for_score

USE_CITATION = Citation(book=DE_BOOK, page=157, verified=True)
ROLL_CITATION = Citation(book=DE_BOOK, page=158, verified=True)

#: What using an Ability's specialty adds to its effective score (DE p. 157).
SPECIALTY_BONUS = 1
#: What having no experience in an Ability adds to a stress roll (DE p. 157).
UNTRAINED_BOTCH_DICE = 3
#: Experience points for each point of an Ability's score (DE p. 49).
ABILITY_STEP = 5


def ability_score(held: AbilityXp) -> int:
    """The score its experience points have bought (DE p. 49)."""
    return score_from_xp(held.xp, ABILITY_STEP)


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


def _resolve_held_ability(
    context: RuleContext,
    ability: Ability,
    *,
    detail: str,
    specialty: bool,
) -> tuple[AbilityXp, str]:
    if detail and not ability.has_blank:
        raise ValueError(f"{ability.name} is a single Ability, with no kinds.")
    character = context.character
    held = next(
        (a for a in character.abilities if (a.id, a.detail) == (ability.id, detail)),
        AbilityXp(id=ability.id, detail=detail, xp=0),
    )
    label = ability.label(detail)
    if ability.type == "supernatural" and not held.xp:
        raise ValueError(
            f"{character.name} has no experience in {label} "
            f"(Supernatural Abilities need experience, DE p. {USE_CITATION.page})."
        )
    if ability.needs_experience and not held.xp:
        raise ValueError(f"{character.name} has no experience in {label}.")
    if specialty and not held.specialty:
        raise ValueError(f"{character.name} has no specialty in {label}.")
    return held, label


def ability_score_line(
    context: RuleContext,
    ability: Ability,
    *,
    detail: str = "",
    specialty: bool = False,
) -> Line:
    """An Ability's score as one cited `Line`, with its +1 specialty folded in
    when `specialty` applies (DE p. 157), for another total to add. Returns only
    the score line (0 for an untrained unasterisked Ability); callers rolling
    an untrained Ability add `UNTRAINED_BOTCH_DICE` as `ability_total` does."""
    held, label = _resolve_held_ability(
        context, ability, detail=detail, specialty=specialty
    )
    score = ability_score(held)
    if specialty:
        return entry_line(
            ability, f"{label} ({held.specialty})", score + SPECIALTY_BONUS
        )
    return entry_line(ability, label, score)


def ability_modifiers(context: RuleContext) -> tuple[tuple[Line, ...], tuple[str, ...]]:
    """What is added to every Ability the character uses, and any entry the
    catalog doesn't have."""
    return collect_modifiers(context, "ability")


def ability_total(
    context: RuleContext,
    ability: Ability,
    *,
    detail: str = "",
    characteristic: Characteristic,
    specialty: bool,
) -> Breakdown:
    """Characteristic + Ability (DE p. 158), and 1 more when the roller says
    the character's `specialty` applies. `detail` picks one of several with a
    blank in the name, as each Area Lore is. ValueError for an Ability that
    can't be used untrained, a specialty the character doesn't have, a
    `detail` for an Ability with no blank, or no such Characteristic."""
    char_lines = characteristic_total(context, characteristic, ROLL_CITATION).lines
    held, label = _resolve_held_ability(
        context, ability, detail=detail, specialty=specialty
    )
    lines = [
        *char_lines,
        entry_line(ability, label, ability_score(held)),
    ]
    if specialty:
        lines.append(
            _use_line("specialty", f"Specialty: {held.specialty}", SPECIALTY_BONUS)
        )
    untrained = (
        ()
        if held.xp
        else (_use_line("untrained", f"No {label}", UNTRAINED_BOTCH_DICE),)
    )
    modifiers, unknown = collect_modifiers(
        context, "ability", ability.id, detail=detail
    )
    botch_modifiers, _ = collect_modifiers(
        context, "ability", ability.id, detail=detail, affects="botch_dice"
    )
    return Breakdown(
        total_kind="ability",
        lines=(*lines, *modifiers),
        botch_dice=(*untrained, *botch_modifiers),
        unknown=unknown,
    )


def _use_line(source_id: str, label: str, amount: int) -> Line:
    return Line(source_id=source_id, label=label, amount=amount, citation=USE_CITATION)
