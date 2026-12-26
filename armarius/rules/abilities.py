"""Using an Ability (DE p. 157 and p. 158)."""

from __future__ import annotations

from dataclasses import replace

from ..catalog import DE_BOOK, Ability, Citation, folded
from ..records import AbilityXp, Character, Characteristic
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
            f"(Supernatural Abilities need experience, {USE_CITATION.printed})."
        )
    if ability.needs_experience and not held.xp:
        raise ValueError(f"{character.name} has no experience in {label}.")
    if specialty and not held.specialty:
        raise ValueError(f"{character.name} has no specialty in {label}.")
    return held, label


def ability_score_total(
    context: RuleContext,
    ability: Ability,
    *,
    detail: str = "",
    specialty: bool = False,
) -> Breakdown:
    """An Ability's score with all that changes it, for another total to add:
    1 more when the roller says the character's `specialty` applies, each
    Modifier that reaches the Ability, and the botch dice of having no
    experience in it (DE p. 157). `detail` picks one of several with a blank
    in the name, as each Area Lore is. ValueError for an Ability that can't be
    used untrained, a specialty the character doesn't have, or a `detail` for
    an Ability with no blank."""
    held, label = _resolve_held_ability(
        context, ability, detail=detail, specialty=specialty
    )
    lines = [entry_line(ability, label, ability_score(held))]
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


def ability_total(
    context: RuleContext,
    ability: Ability,
    *,
    detail: str = "",
    characteristic: Characteristic,
    specialty: bool,
) -> Breakdown:
    """Characteristic + Ability (DE p. 158), the Ability as
    `ability_score_total` has it. ValueError for what that refuses, or no such
    Characteristic."""
    rolled = characteristic_total(context, characteristic, ROLL_CITATION)
    score = ability_score_total(context, ability, detail=detail, specialty=specialty)
    return replace(score, lines=(*rolled.lines, *score.lines))


def _use_line(source_id: str, label: str, amount: int) -> Line:
    return Line(source_id=source_id, label=label, amount=amount, citation=USE_CITATION)
