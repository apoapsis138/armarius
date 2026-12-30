"""Making a character from one of the book's templates (DE pp. 31-42), and
paying for the scores a kind of Mythic Companion must have.

Pattern: Prototype. The template is copied once, by the same steps that make a
character by hand, so its gifts are marked, its experience is in the ledger and
the checks of creation read it as they read any other.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import (
    Ability,
    Catalog,
    CharacterTemplate,
    CreationStage,
    EntryRef,
    GivenStage,
    House,
    MythicCompanionKind,
    Spell,
    with_answers,
)
from ..records import (
    CHARACTERISTICS,
    AbilityKey,
    Art,
    Character,
    CreationSpend,
    PersonalityTrait,
)
from .abilities import ABILITY_STEP, ability_held
from .access import ability_access
from .character_types import with_type_gifts
from .characteristics import characteristic_total
from .context import RuleContext
from .counted_xp import counted_art_xp, counted_xp
from .experience import creation_stages, experience_left, spend_xp
from .gear import with_gear_ids
from .grants import Pick
from .houses import take_and_settle_house
from .magical_traditions import choose_house_with_tradition
from .scores import ART_STEP, xp_for_score
from .stage_years import is_theirs
from .taking import take_starting_spell

_UNSAID: Final = "An answer can't be empty or have spaces around it."
GEAR_NOTE: Final = "Gear from the book: {gear}"


@dataclass(frozen=True, slots=True, kw_only=True)
class _Wanted:
    """A printed score, and what its experience must count for."""

    target: Ability | Art
    detail: str = ""
    specialty: str = ""
    counts_for: int
    #: What is spent on it, where the book says so.
    spent: int | None = None


def made_from_template(
    context: RuleContext, template: CharacterTemplate, answers: Mapping[str, str]
) -> Character:
    """The context's character, new and with nothing but a name, an owner and
    a covenant, as `template` has them, still In Creation. `answers` has what
    each of its blanks is filled with, by key. ValueError for any other
    answers, and for what the steps of creation refuse."""
    if set(answers) != {ask.key for ask in template.asks}:
        raise ValueError("Answer everything the template leaves open.")
    if any(not said or said != said.strip() for said in answers.values()):
        raise ValueError(_UNSAID)
    named = [
        AbilityKey(each.id, with_answers(each.detail, answers))
        for each in template.abilities
    ]
    if len(set(named)) != len(named):
        raise ValueError("They would have one Ability twice, so change an answer.")
    character = replace(
        context.character,
        type=template.type,
        play_state="In Creation",
        year_of_birth=context.year - template.age,
        apprenticed_at=template.apprenticed_at,
        personality_traits=tuple(
            PersonalityTrait(name=trait.name, score=trait.score)
            for trait in template.traits
        ),
        gear=tuple(each.piece() for each in template.gear),
        private_notes=GEAR_NOTE.format(gear=template.gear_note),
    )
    context = replace(context, character=with_gear_ids(character))
    context = replace(context, character=with_type_gifts(context))
    context = _with_house(context, template, answers)
    for ref in template.virtues_and_flaws:
        taken = take_and_settle_house(context, _filled(ref, answers))
        context = replace(context, character=taken)
    context = _with_characteristics(context, template)
    context = _with_experience(context, _wanted(context, template, answers))
    return _with_spells(context, template)


def _filled(ref: EntryRef, answers: Mapping[str, str]) -> EntryRef:
    return replace(
        ref,
        choices=tuple(
            replace(
                chosen,
                value=with_answers(chosen.value, answers),
                detail=with_answers(chosen.detail, answers),
            )
            for chosen in ref.choices
        ),
    )


def _with_house(
    context: RuleContext, template: CharacterTemplate, answers: Mapping[str, str]
) -> RuleContext:
    house = context.catalog.get(template.house) if template.house else None
    if not isinstance(house, House):
        return context
    picks = tuple(
        Pick(choice=pick.choice, entry=_filled(pick.entry, answers))
        for pick in template.house_picks
    )
    return replace(
        context, character=choose_house_with_tradition(context, house, picks)
    )


def _with_characteristics(
    context: RuleContext, template: CharacterTemplate
) -> RuleContext:
    """Each bought at what is left of its printed score once what they hold
    has added its part."""
    bought = {
        name: printed - characteristic_total(context, name).total
        for name, printed in zip(CHARACTERISTICS, template.characteristics, strict=True)
    }
    return replace(context, character=replace(context.character, **bought))


def _with_spells(context: RuleContext, template: CharacterTemplate) -> Character:
    character = context.character
    stage = next((s for s in creation_stages(context) if "spells" in s.buys), None)
    for spell_id in template.spells:
        spell = context.catalog.get(spell_id)
        if stage is None or not isinstance(spell, Spell):
            raise ValueError("The catalog lacks a spell that template has.")
        ticked = spell_id in template.within_focus
        character = take_starting_spell(character, stage, spell, within_focus=ticked)
    return character


def details_asked(catalog: Catalog, kind: MythicCompanionKind) -> tuple[Ability, ...]:
    """The Abilities the kind asks a least score in without saying which one of
    that name, such as Area Lore (DE p. 58)."""
    needed = (catalog.get(need.id) for need in kind.minimums if not need.detail)
    return tuple(a for a in needed if isinstance(a, Ability) and a.has_blank)


def with_least_abilities(
    context: RuleContext, kind: MythicCompanionKind, details: Mapping[str, str]
) -> Character:
    """The character with the least score the kind asks for in each Ability (DE
    pp. 57-58), as far as they are short of it, each paid for by the years of
    their life if those may, and by a Virtue's own experience if not. One that
    nothing they hold opens to them, as a Spirit Votary's Penetration may be, is
    left for the checks of creation to name. `details` says which one each of `details_asked` is, by
    its id. ValueError for any other."""
    if set(details) != {each.id for each in details_asked(context.catalog, kind)}:
        raise ValueError("Say which of each Ability their kind leaves open.")
    if any(not said or said != said.strip() for said in details.values()):
        raise ValueError(_UNSAID)
    for need in kind.minimums:
        ability = context.catalog.get(need.id)
        if not isinstance(ability, Ability):
            raise ValueError("The catalog lacks an Ability their kind asks for.")
        want = _Wanted(
            target=ability,
            detail=need.detail or details.get(need.id, ""),
            counts_for=xp_for_score(need.score, ABILITY_STEP),
        )
        payers = _payers(context, want)
        # The last of the years, as a sample childhood replaces what the first
        # of them paid for.
        years = [stage for stage in payers if not isinstance(stage, GivenStage)]
        for stage in (years or payers)[-1:]:
            context = _pay(context, stage, want)
    return context.character


def _payers(context: RuleContext, want: _Wanted) -> list[CreationStage]:
    """The budgets that may pay for it, whether or not they have enough left."""
    return [
        stage
        for stage in creation_stages(context)
        if is_theirs(context, stage)
        and "spells" not in stage.buys
        and _may_pay(context, stage, want)
    ]


def _with_experience(context: RuleContext, wanted: Sequence[_Wanted]) -> RuleContext:
    """Each score paid for with the least that reaches it. The budgets
    that may pay for the fewest of them are spent first, each on what the
    fewest others may pay for. What is over goes to the last that may pay for
    it, where the checks of creation mark it."""
    stages = [
        stage
        for stage in creation_stages(context)
        if is_theirs(context, stage) and "spells" not in stage.buys
    ]
    payers = {want: _payers(context, want) for want in wanted}
    if not all(payers.values()):
        raise ValueError("Nothing pays for a score they are to have.")
    paid_for = {
        stage.id: sorted(
            (want for want in wanted if stage in payers[want]),
            key=lambda want: len(payers[want]),
        )
        for stage in stages
    }
    for stage in sorted(stages, key=lambda stage: len(paid_for[stage.id])):
        paid = paid_for[stage.id]
        if stage.one_ability:
            # Of two living languages, the native one is the one known best.
            paid = sorted(paid, key=lambda want: -want.counts_for)[:1]
        for want in paid:
            most = experience_left(context, stage).total
            context = _pay(context, stage, want, most)
    for want in wanted:
        context = _pay(context, payers[want][-1], want)
    # A gift may have paid for all of an Ability, whose specialty is theirs too.
    specialties = {
        AbilityKey(want.target.id, want.detail): want.specialty
        for want in wanted
        if not isinstance(want.target, str)
    }
    abilities = tuple(
        replace(row, specialty=specialties.get(row.key, row.specialty))
        for row in context.character.abilities
    )
    return replace(context, character=replace(context.character, abilities=abilities))


def _wanted(
    context: RuleContext, template: CharacterTemplate, answers: Mapping[str, str]
) -> list[_Wanted]:
    found: list[_Wanted] = []
    for each in template.abilities:
        ability = context.catalog.get(each.id)
        if not isinstance(ability, Ability):
            raise ValueError("The catalog lacks an Ability that template has.")
        found.append(
            _Wanted(
                target=ability,
                detail=with_answers(each.detail, answers),
                specialty=each.specialty,
                counts_for=xp_for_score(each.score, ABILITY_STEP) + each.xp,
            )
        )
    found += (
        _Wanted(
            target=each.art,
            counts_for=xp_for_score(each.score, ART_STEP) + each.xp,
            spent=each.spent,
        )
        for each in template.arts
    )
    return found


def _may_pay(context: RuleContext, stage: CreationStage, want: _Wanted) -> bool:
    """ValueError where the answer is one the stage refuses, such as Latin for
    a native language (DE p. 164)."""
    if isinstance(want.target, str):
        return "arts" in stage.buys
    allowed = ability_access(context, want.target, stage, want.detail).allowed
    if allowed and stage.refuses(want.detail):
        refused = " or ".join(stage.refused_details)
        raise ValueError(f"{stage.label()} can't be spent on {refused}.")
    return allowed


def _pay(
    context: RuleContext, stage: CreationStage, want: _Wanted, most: int | None = None
) -> RuleContext:
    """With the least of the stage's experience spent on `want` that brings it
    to its score, or `most` of it."""
    amount = _short(context, stage, want)
    if most is not None:
        amount = min(amount, most)
    if amount <= 0:
        return context
    return _spend(context, stage, want, amount)


def _spend(
    context: RuleContext, stage: CreationStage, want: _Wanted, amount: int
) -> RuleContext:
    of_art = isinstance(want.target, str)
    spend = CreationSpend(
        budget=stage.id,
        buys="arts" if of_art else "abilities",
        target=want.target if isinstance(want.target, str) else want.target.id,
        detail=want.detail,
        amount=amount,
    )
    return replace(context, character=spend_xp(context.character, spend))


def _short(context: RuleContext, stage: CreationStage, want: _Wanted) -> int:
    """How much more of the stage's experience brings `want` to its score."""
    if want.spent is not None and isinstance(want.target, str):
        arts = context.character.arts
        return want.spent - sum(a.xp for a in arts if a.art == want.target)
    gap = want.counts_for - _counts_for(context, want)
    # What they hold may make experience count for more, and never for less.
    return bisect_left(
        range(gap),
        want.counts_for,
        key=lambda amount: _counts_for(
            _spend(context, stage, want, amount) if amount else context, want
        ),
    )


def _counts_for(context: RuleContext, want: _Wanted) -> int:
    if isinstance(want.target, str):
        return counted_art_xp(context, want.target)
    held = ability_held(context.character, want.target.id, want.detail)
    return counted_xp(context, held)
