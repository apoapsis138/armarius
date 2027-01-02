"""What a season's experience can go into: how good a character is at it, what
it is called, and whether they may learn it."""

from __future__ import annotations

from ..catalog import Ability
from ..records import UNNAMED, PlanSubject
from .abilities import USE_CITATION, ability_held, blank_problem
from .access import ability_access
from .context import RuleContext
from .counted_xp import ability_score, art_score, counted_art_xp, counted_xp
from .ledger import label_of
from .modifiers import has_the_gift
from .openings import untaught_closer
from .traditions import TAUGHT_CITATION, Hindrance, arts_hindrance


def subject_score(context: RuleContext, subject: PlanSubject) -> int:
    if subject.art is not None:
        return art_score(context, subject.art)
    assert subject.ability_id is not None
    held = ability_held(context.character, subject.ability_id, subject.detail)
    return ability_score(context, held)


def subject_xp(context: RuleContext, subject: PlanSubject) -> int:
    """What their experience in it counts for."""
    if subject.art is not None:
        return counted_art_xp(context, subject.art)
    assert subject.ability_id is not None
    held = ability_held(context.character, subject.ability_id, subject.detail)
    return counted_xp(context, held)


def subject_label(context: RuleContext, subject: PlanSubject) -> str:
    if subject.ability_id is None:
        return str(subject.art).capitalize()
    return label_of(context, "abilities", subject.ability_id, subject.detail)


def is_language(context: RuleContext, ability_id: str) -> bool:
    ability = context.catalog.get(ability_id)
    return isinstance(ability, Ability) and ability.is_language


def closed(
    context: RuleContext, subject: PlanSubject, *, taught: bool = False
) -> Hindrance | None:
    """What keeps them from learning the subject in play, where `taught` says
    that a teacher teaches them it; None if nothing does."""
    if subject.ability_id is None:
        if not has_the_gift(context):
            who = context.character.name or UNNAMED
            words = f"Without The Gift, {who} can't learn an Art."
            return Hindrance(words=words, citation=TAUGHT_CITATION)
        return arts_hindrance(context)
    ability = context.catalog.get(subject.ability_id)
    if not isinstance(ability, Ability):
        return Hindrance(
            words="The catalog has no such Ability.", citation=USE_CITATION
        )
    if why := blank_problem(ability, subject.detail):
        return Hindrance(words=why, citation=ability.citation)
    access = ability_access(context, ability, "in_play", subject.detail)
    if not access.allowed:
        return Hindrance(words=access.words, citation=access.citation)
    if taught or not (by := untaught_closer(context, ability, subject.detail)):
        return None
    words = (
        f"{by.label} lets only a teacher teach them {ability.label(subject.detail)}."
    )
    return Hindrance(words=words, citation=by.citation)


def is_first_learned(context: RuleContext, subject: PlanSubject) -> bool:
    """Whether it is a Supernatural Ability they have none of yet, which The Gift
    alone lets them learn (DE p. 383)."""
    if subject.ability_id is None:
        return False
    ability = context.catalog.get(subject.ability_id)
    if not isinstance(ability, Ability) or ability.type != "supernatural":
        return False
    if ability_held(context.character, subject.ability_id, subject.detail).xp:
        return False
    access = ability_access(context, ability, "in_play", subject.detail)
    return access.reason == "gifted"
