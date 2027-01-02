"""Consuming vis for Hunger for (Form) Magic (DE p. 133), by a Command of its own
or as the date leaves a season."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import ClassVar

from ..calendarium import last_night, season_of
from ..catalog import Catalog
from ..diary_lines import DiaryLine
from ..records import UNNAMED, Character, Form, SagaDate, VisLot
from ..rules import (
    NO_AURA,
    RuleContext,
    fed,
    forms_hungered_for,
    gone_hungry,
    has_days,
    is_dead,
    names_of_taints,
    spend_vis,
    unsettled_hungers,
    vis_for_hunger,
    vis_words,
    without_ended_hungers,
)
from ..store import SagaReads
from .character_command import CharacterCommand
from .due import Due, Outcome, Working
from .fatigue import fatigue_words
from .raw_vis import held_lot


@dataclass(frozen=True, slots=True, kw_only=True)
class ConsumeVisPawn(CharacterCommand):
    """Have a character consume a pawn of the lot named, of a Form they hunger
    for. What it does for them is done at once."""

    line_kind = "vis hunger"
    called: ClassVar[str] = "Consuming vis"

    lot_id: str

    def changed(self, context: RuleContext) -> Character:
        who = context.character
        name = who.name or UNNAMED
        if who.play_state == "In Creation":
            raise ValueError(f"{name} is In Creation, so no season asks for vis yet.")
        if is_dead(who):
            raise ValueError(f"{name} is dead.")
        lot = held_lot(who, self.lot_id)
        hungers = forms_hungered_for(context)
        form: Form | None = next((each for each in hungers if each == lot.art), None)
        if form is None:
            raise ValueError(f"{name} doesn't hunger for {lot.art.capitalize()} vis.")
        return _consumed(who, form, lot, context.catalog, context.saga.date)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        who = before.character
        pawn = _a_pawn(held_lot(who, self.lot_id))
        tired = fatigue_words(after.character)
        return f"{who.name or UNNAMED} consumed {pawn}. {tired}"

    def for_storyguide(self, before: RuleContext) -> tuple[str, ...]:
        who = before.character
        tainted = _tainted(who, held_lot(who, self.lot_id), before.catalog)
        return (tainted,) if tainted else ()


def vis_hunger_due(saga: SagaReads, last: SagaDate, catalog: Catalog) -> Due | None:
    """The first hunger still to be settled as its season's last night comes. It
    waits for nobody: a pawn that nobody warns of is consumed, or a level is
    lost. Due before any, at once, is the end of a hunger whose Flaw a source out
    of play no longer gives them, so that nights of rest give its levels back."""
    info = saga.info()
    night = last_night(season_of(info.date))
    people = [
        RuleContext(saga=info, character=stored.record, aura=NO_AURA, catalog=catalog)
        for stored in saga.find(Character)
        if has_days(stored.record)
    ]
    ended = [
        each.character.id
        for each in people
        if without_ended_hungers(each, info.date) != each.character
    ]
    if ended:
        return _ended(min(ended), info.date)
    if last < night:
        return None
    found: list[tuple[str, Form]] = [
        (each.character.id, form) for each in people for form in unsettled_hungers(each)
    ]
    if not found:
        return None
    character_id, form = min(found)

    def settle(working: Working) -> Outcome:
        who = working.saga.get(Character, character_id).record
        after, said, aside = _at_seasons_end(who, form, working.catalog, night)
        working.put(after)
        words = f"{said} {fatigue_words(after)}"
        return Outcome(DiaryLine(words, "vis hunger"), aside=aside)

    return Due(when=night, record_id=character_id, thing=form, work=settle)


def _ended(character_id: str, now: SagaDate) -> Due:
    def settle(working: Working) -> Outcome:
        who = working.saga.get(Character, character_id).record
        context = RuleContext(
            saga=working.saga.info(),
            character=who,
            aura=NO_AURA,
            catalog=working.catalog,
        )
        after = without_ended_hungers(context, now)
        gone = " or ".join(
            was.form.capitalize()
            for was, left in zip(who.vis_hungers, after.vis_hungers, strict=True)
            if was != left
        )
        working.put(after)
        name = who.name or UNNAMED
        words = (
            f"{name} no longer hungers for {gone} vis, so rest can give back the "
            "Long-Term Fatigue levels it took."
        )
        return Outcome(DiaryLine(words, "vis hunger"))

    return Due(when=now, record_id=character_id, thing="ended", work=settle)


def _at_seasons_end(
    who: Character, form: Form, catalog: Catalog, night: SagaDate
) -> tuple[Character, str, str]:
    """Them after it, what their player may read of it, and what only their
    storyguide may: the Taint of what they consumed."""
    name = who.name or UNNAMED
    lot, held = vis_for_hunger(who, form, catalog)
    if lot is not None:
        after = _consumed(who, form, lot, catalog, night)
        return after, f"{name} consumed {_a_pawn(lot)}.", _tainted(who, lot, catalog)
    vis = f"{form.capitalize()} vis"
    why = f"had no {vis} to consume"
    if held:
        # The players know of each of these Taints, or it would be consumed.
        why = f"consumed no {vis}, as all they have is known to be "
        why += names_of_taints((each.taint for each in held), catalog)
    after = gone_hungry(who, form, night)
    lost = "lost a Long-Term Fatigue level"
    if after.long_term_fatigue == who.long_term_fatigue:
        lost = "could lose no more Long-Term Fatigue levels"
    return after, f"{name} {why}, and {lost}.", ""


def _tainted(who: Character, lot: VisLot, catalog: Catalog) -> str:
    """What only their storyguide may read of the vis they consumed; empty for
    vis with no Taint."""
    if lot.taint is None:
        return ""
    return f"The vis that {who.name or UNNAMED} consumed was {_taint(lot, catalog)}."


def _consumed(
    who: Character, form: Form, lot: VisLot, catalog: Catalog, now: SagaDate
) -> Character:
    return fed(spend_vis(who, {lot.id: 1}, catalog).character, form, now)


def _a_pawn(lot: VisLot) -> str:
    return vis_words(replace(lot, pawns=1))


def _taint(lot: VisLot, catalog: Catalog) -> str:
    """For a line that only the character's own storyguide may read."""
    unknown = "" if lot.taint_known else ", which the players don't know"
    return f"{names_of_taints((lot.taint,), catalog)}{unknown}"
