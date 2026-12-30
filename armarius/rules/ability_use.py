"""Using an Ability (DE p. 157 and p. 158)."""

from __future__ import annotations

from dataclasses import replace

from ..catalog import (
    DE_BOOK,
    Ability,
    Citation,
    HalvedOutsideSpecialty,
    NoUntrainedUse,
    UsesUntrained,
    ZeroAlwaysBotches,
)
from ..records import AbilityKey, AbilityXp, Characteristic
from .abilities import USE_CITATION, ability_held, specialty_in_use
from .access import may_ever_learn
from .breakdown import Breakdown, Line, entry_line
from .characteristics import characteristic_total
from .context import RuleContext
from .counted_xp import ability_score
from .experience import creation_stages
from .modifiers import collect_modifiers, facts_in_force

ROLL_CITATION = Citation(book=DE_BOOK, page=158, verified=True)
NEVER_ROLLED_CITATION = Citation(book=DE_BOOK, page=87, verified=True)

#: What using an Ability's specialty adds to its effective score (DE p. 157).
SPECIALTY_BONUS = 1
#: What having no experience in an Ability adds to a stress roll (DE p. 157).
UNTRAINED_BOTCH_DICE = 3


def _resolve_held_ability(
    context: RuleContext,
    ability: Ability,
    *,
    key: AbilityKey,
    specialty: bool,
) -> tuple[AbilityXp, str]:
    if key.detail and not ability.has_blank:
        raise ValueError(f"{ability.name} is a single Ability, with no kinds.")
    character = context.character
    held = ability_held(character, key.ability_id, key.detail)
    label = ability.label(held.detail)
    if ability.type == "supernatural" and not held.xp:
        raise ValueError(
            f"{character.name} has no experience in {label} "
            f"(Supernatural Abilities need experience, {USE_CITATION.printed})."
        )
    if (
        ability.needs_experience
        and not held.xp
        and not _may_try(context, ability, key.detail)
    ):
        raise ValueError(f"{character.name} has no experience in {label}.")
    if not held.xp:
        for entry, taken, _ in facts_in_force(context, NoUntrainedUse):
            raise ValueError(
                f"{character.name} has no score in {label}, and "
                f"{context.catalog.label(taken)} lets them use none without one "
                f"({context.catalog.cite(entry.citation)})."
            )
    if specialty and not specialty_in_use(context, held):
        raise ValueError(f"{character.name} has no specialty in {label}.")
    return held, label


def _uses_untrained(context: RuleContext) -> bool:
    """Whether something they hold lets them use Abilities they have no
    experience in as Jack-of-All-Trades does (DE p. 87)."""
    return any(True for _ in facts_in_force(context, UsesUntrained))


def _may_try(context: RuleContext, ability: Ability, detail: str) -> bool:
    """Whether they may use an Ability that takes experience with none: only if
    they are normally able to learn it (DE p. 87), which experience given for it
    alone doesn't make them."""
    over = context.character.play_state == "In Play"
    return _uses_untrained(context) and may_ever_learn(
        context, creation_stages(context), ability, detail, creation_over=over
    )


def ability_score_total(
    context: RuleContext,
    ability: Ability,
    *,
    detail: str = "",
    specialty: bool = False,
) -> Breakdown:
    """An Ability's score with all that changes it, for another total to add:
    1 more, and whatever adds to that, when the roller says the character's
    `specialty` applies, each Modifier that reaches the Ability, the botch dice
    of having no experience in it (DE p. 157), and what makes any 0 with it a
    botch. `detail` picks one of several with a blank in the name, as each Area
    Lore is. ValueError for an Ability that they can't use untrained, a specialty
    the character doesn't have, or a `detail` for an Ability with no blank."""
    key = AbilityKey(ability.id, detail)
    held, label = _resolve_held_ability(context, ability, key=key, specialty=specialty)
    lines = [entry_line(ability, label, ability_score(context, held))]
    if specialty:
        lines.append(
            _use_line("specialty", f"Specialty: {held.specialty}", SPECIALTY_BONUS)
        )
        more, _ = collect_modifiers(
            context, "specialty_bonus", key.ability_id, detail=key.detail
        )
        lines.extend(more)
    # What they could never try without it still has the botch dice (DE p. 87).
    hindered = ability.needs_experience or not _uses_untrained(context)
    untrained = (
        (_use_line("untrained", f"No {label}", UNTRAINED_BOTCH_DICE),)
        if hindered and not held.xp
        else ()
    )
    modifiers, unknown = collect_modifiers(
        context, "ability", key.ability_id, detail=key.detail
    )
    botch_modifiers, _ = collect_modifiers(
        context, "ability", key.ability_id, detail=key.detail, affects="botch_dice"
    )
    careless = (
        entry_line(entry, context.catalog.label(taken), 0)
        for entry, taken, fact in facts_in_force(context, ZeroAlwaysBotches)
        if fact.names(key)
    )
    return Breakdown(
        total_kind="ability",
        lines=(*lines, *modifiers),
        botch_dice=(*untrained, *botch_modifiers),
        unknown=unknown,
        always_botches=next(careless, None),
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
    `ability_score_total` has it, and halved where only its `specialty` is
    whole. ValueError for what that refuses, an Ability
    nobody ever rolls, or no such Characteristic."""
    if ability.never_rolled:
        raise ValueError(
            f"{ability.name} is never rolled ({NEVER_ROLLED_CITATION.printed})."
        )
    rolled = characteristic_total(context, characteristic, ROLL_CITATION)
    score = ability_score_total(context, ability, detail=detail, specialty=specialty)
    halved = (
        None
        if specialty
        else halved_outside_specialty(
            context, AbilityKey(ability.id, detail), score.total
        )
    )
    return replace(
        score,
        lines=(*rolled.lines, *score.lines, *((halved,) if halved else ())),
        botch_dice=(*rolled.botch_dice, *score.botch_dice),
    )


def halved_outside_specialty(
    context: RuleContext, key: AbilityKey, score: int
) -> Line | None:
    """What takes half of `score` from whoever holds something that halves that
    Ability outside their specialty in it. Rounded down, as whatever the book
    doesn't say is (DE p. 6)."""
    for entry, taken, fact in facts_in_force(context, HalvedOutsideSpecialty):
        if fact.names(key) and score > 0:
            label = context.catalog.label(taken)
            return entry_line(entry, label, score // 2 - score)
    return None


def _use_line(source_id: str, label: str, amount: int) -> Line:
    return Line(source_id=source_id, label=label, amount=amount, citation=USE_CITATION)
