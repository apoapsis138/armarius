"""Hunger for (Form) Magic: a pawn of vis of that Form each season, or a
Long-Term Fatigue level (DE p. 133). Also what is said of the vis they hold, by
that or by a vow not to own any (DE p. 138)."""

from __future__ import annotations

from dataclasses import replace

from ..calendarium import season_of
from ..catalog import CannotOwnVis, Catalog, Citation, HungersForVis
from ..records import (
    FORMS,
    Character,
    Form,
    SagaDate,
    SeasonYear,
    TakenEntry,
    VisHunger,
    VisLot,
)
from .condition import has_days
from .context import RuleContext
from .creation import Check, Concern
from .fatigue import lose_fatigue, regain_fatigue, still_counting
from .modifiers import facts_in_force
from .raw_vis import has_warning, names_of_taints, vis_in_order


def _hungers(context: RuleContext) -> dict[Form, tuple[TakenEntry, Citation]]:
    """Each Form they hunger for, with the Flaw that says so."""
    found: dict[str, tuple[TakenEntry, Citation]] = {}
    for entry, taken, fact in facts_in_force(context, HungersForVis):
        for chosen in context.catalog.all_aimed_at(entry, taken, fact.chosen):
            found.setdefault(chosen.value, (taken, entry.citation))
    return {form: found[form] for form in FORMS if form in found}


def forms_hungered_for(context: RuleContext) -> tuple[Form, ...]:
    return tuple(_hungers(context))


def hunger_for(character: Character, form: Form) -> VisHunger:
    """What the saga keeps of their hunger for it, or a hunger with nothing to
    tell yet."""
    kept = (each for each in character.vis_hungers if each.form == form)
    return next(kept, VisHunger(form=form))


def unsettled_hungers(context: RuleContext) -> tuple[Form, ...]:
    """Each Form they hunger for that the saga's season has neither had a pawn
    of nor taken a level for."""
    season = season_of(context.saga.date)
    return tuple(
        form
        for form in forms_hungered_for(context)
        if not _is_settled(hunger_for(context.character, form), season)
    )


def _is_settled(hunger: VisHunger, season: SeasonYear) -> bool:
    return season in (hunger.last_season_covered, hunger.last_season_hungry)


def vis_for_hunger(
    character: Character, form: Form, catalog: Catalog
) -> tuple[VisLot | None, tuple[VisLot, ...]]:
    """The lot of theirs a pawn is taken from with nobody choosing, and all that
    are of that Form. None is taken from one known to have a Taint with a
    warning."""
    held = tuple(lot for lot in character.raw_vis if lot.art == form)
    for lot in vis_in_order(held, catalog):
        if not (lot.taint_known and has_warning(lot.taint, catalog)):
            return lot, held
    return None, held


def fed(character: Character, form: Form, now: SagaDate) -> Character:
    """The character once they have consumed a pawn of that Form. It covers the
    season, and gives back one level the hunger took, covered before or not. While
    Baneful Circumstances apply, nothing gives a level back (DE p. 119), so it is
    left for rest to."""
    hunger = hunger_for(character, form)
    covered = replace(
        hunger,
        last_season_covered=season_of(now),
        levels_lost=max(0, hunger.levels_lost - 1),
    )
    after = _with_hunger(character, covered)
    if hunger.levels_lost and not character.baneful_circumstances:
        after = regain_fatigue(after, now, long_term=1)
    return still_counting(character, after, now)


def gone_hungry(character: Character, form: Form, now: SagaDate) -> Character:
    """The character once a season has ended without its pawn."""
    tired = lose_fatigue(character, now, long_term=1)
    hunger = hunger_for(character, form)
    lost = tired.long_term_fatigue - character.long_term_fatigue
    hungry = replace(
        hunger,
        last_season_hungry=season_of(now),
        levels_lost=hunger.levels_lost + lost,
    )
    return still_counting(character, _with_hunger(tired, hungry), now)


def without_ended_hungers(context: RuleContext, now: SagaDate) -> Character:
    """The context's character, each level that a hunger they no longer have took
    being as any other. What the season was covered by is kept, as they may have
    that hunger again."""
    character = context.character
    if not any(each.levels_lost for each in character.vis_hungers):
        return character
    forms = forms_hungered_for(context)
    kept = tuple(
        each if each.form in forms else replace(each, levels_lost=0)
        for each in character.vis_hungers
    )
    if kept == character.vis_hungers:
        return character
    return still_counting(character, replace(character, vis_hungers=kept), now)


def _with_hunger(character: Character, hunger: VisHunger) -> Character:
    others = (each for each in character.vis_hungers if each.form != hunger.form)
    return replace(character, vis_hungers=(*others, hunger))


def check_raw_vis(context: RuleContext) -> tuple[Check, ...]:
    """What is to be said over the vis they hold. It refuses nothing."""
    character = context.character
    found: list[Check] = []
    if character.raw_vis:
        for entry, taken, fact in facts_in_force(context, CannotOwnVis):
            found.append(_advice(context, taken, entry.citation, fact.words))
    if not has_days(character):
        return tuple(found)
    hungers = _hungers(context)
    for form in unsettled_hungers(context):
        taken, citation = hungers[form]
        lot, held = vis_for_hunger(character, form, context.catalog)
        if lot or not held:
            continue
        taints = names_of_taints((each.taint for each in held), context.catalog)
        words = (
            f"All their {form.capitalize()} vis is known to be {taints}, so none "
            "is consumed unless someone chooses to. Without a pawn by the season's "
            "end, they lose a Long-Term Fatigue level."
        )
        found.append(_advice(context, taken, citation, words))
    return tuple(found)


def _advice(
    context: RuleContext, taken: TakenEntry, citation: Citation, words: str
) -> Check:
    return Check(
        step=context.catalog.label(taken),
        mark="☞",
        words=words,
        citation=citation,
        about=(Concern(taken.copy_id, words),),
    )
