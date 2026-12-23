"""Using an Ability (DE p. 157 and p. 158)."""

from __future__ import annotations

from ..catalog import DE_BOOK, Ability, Citation
from ..records import AbilityXp, Characteristic
from .breakdown import Breakdown, Line, entry_line
from .context import RuleContext
from .modifiers import collect_modifiers
from .scores import score_from_xp

USE_CITATION = Citation(book=DE_BOOK, page=157, verified=True)
ROLL_CITATION = Citation(book=DE_BOOK, page=158, verified=True)

#: What having no experience in an Ability adds to a stress roll (DE p. 157).
UNTRAINED_BOTCH_DICE = 3


def ability_score(held: AbilityXp) -> int:
    """The score its experience points have bought (DE p. 49)."""
    return score_from_xp(held.xp, 5)


def next_ability_score_xp(held: AbilityXp) -> int:
    """The experience points its next score costs in all: 5 for each point
    of every score up to it (DE p. 49, Advancement Table)."""
    score = ability_score(held) + 1
    return 5 * score * (score + 1) // 2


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
    can't be used untrained, a specialty the character doesn't have, or a
    `detail` for an Ability with no blank."""
    if detail and not ability.has_blank:
        raise ValueError(f"{ability.name} is a single Ability, with no kinds.")
    character = context.character
    held = next(
        (a for a in character.abilities if (a.id, a.detail) == (ability.id, detail)),
        AbilityXp(id=ability.id, detail=detail, xp=0),
    )
    label = ability.label(detail)
    if ability.needs_experience and not held.xp:
        raise ValueError(f"{character.name} has no experience in {label}.")
    if specialty and not held.specialty:
        raise ValueError(f"{character.name} has no specialty in {label}.")
    lines = [
        Line(
            source_id=characteristic,
            label=characteristic.capitalize(),
            amount=getattr(character, characteristic),
            citation=ROLL_CITATION,
        ),
        entry_line(ability, label, ability_score(held)),
    ]
    if specialty:
        lines.append(_use_line("specialty", f"Specialty: {held.specialty}", 1))
    untrained = _use_line("untrained", f"No {label}", UNTRAINED_BOTCH_DICE)
    modifiers, unknown = collect_modifiers(context, "ability")
    return Breakdown(
        total_kind="ability",
        lines=(*lines, *modifiers),
        botch_dice=() if held.xp else (untrained,),
        unknown=unknown,
    )


def _use_line(source_id: str, label: str, amount: int) -> Line:
    return Line(source_id=source_id, label=label, amount=amount, citation=USE_CITATION)
