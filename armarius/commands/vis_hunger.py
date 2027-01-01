"""Consuming vis for Hunger for (Form) Magic (DE p. 133), by a Command of its own
or as the date leaves a season."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..calendarium import last_night, season_of
from ..catalog import Catalog
from ..records import UNNAMED, Character, Form, SagaDate, VisLot
from ..rules import (
    NO_AURA,
    RuleContext,
    fed,
    forms_hungered_for,
    gone_hungry,
    has_days,
    hunger_for,
    is_dead,
    is_settled,
    spend_vis,
    vis_for_hunger,
    vis_words,
)
from ..store import SagaReads
from .character_command import read_character
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read
from .due import Due, Outcome, Working
from .fatigue import fatigue_words
from .raw_vis import held_lot


@dataclass(frozen=True, slots=True, kw_only=True)
class ConsumeVisPawn(Command):
    """Have a character consume a pawn of the lot named, of a Form they hunger
    for. What it does for them is done at once."""

    read: RecordsRead
    character_id: str
    lot_id: str

    def apply(self, change: Change) -> str:
        refuse_others_read(self.character_id, self.read, "Consuming vis")
        context = read_character(
            change.saga, change.catalog, self.read, self.character_id
        )
        who = context.character
        name = who.name or UNNAMED
        if who.play_state == "In Creation":
            raise Refusal(f"{name} is In Creation, so no season asks for vis yet.")
        if is_dead(who):
            raise Refusal(f"{name} is dead.")
        lot = held_lot(who, self.lot_id)
        hungers = forms_hungered_for(context)
        form: Form | None = next((each for each in hungers if each == lot.art), None)
        if form is None:
            raise Refusal(f"{name} doesn't hunger for {lot.art.capitalize()} vis.")
        after = _consumed(who, form, lot, change.catalog, context.saga.date)
        change.write.put(after)
        if lot.taint is not None:
            change.for_storyguide.append(
                f"The vis that {name} consumed was {_taint(lot, change.catalog)}."
            )
        return f"{name} consumed {_a_pawn(lot)}. {fatigue_words(after)}"


def vis_hunger_due(saga: SagaReads, last: SagaDate, catalog: Catalog) -> Due | None:
    """The first hunger still to be settled as its season's last night comes. It
    waits for nobody: a pawn that nobody warns of is consumed, or a level is
    lost."""
    info = saga.info()
    season = season_of(info.date)
    night = last_night(season)
    if last < night:
        return None
    found: list[tuple[str, Form]] = [
        (stored.record.id, form)
        for stored in saga.find(Character)
        if has_days(stored.record)
        for form in forms_hungered_for(
            RuleContext(
                saga=info, character=stored.record, aura=NO_AURA, catalog=catalog
            )
        )
        if not is_settled(hunger_for(stored.record, form), season)
    ]
    if not found:
        return None
    character_id, form = min(found)

    def settle(working: Working) -> Outcome:
        who = working.saga.get(Character, character_id).record
        after, said = _at_seasons_end(who, form, working.catalog, night)
        working.put(after)
        return Outcome(f"{said} {fatigue_words(after)}")

    return Due(when=night, record_id=character_id, thing=form, work=settle)


def _at_seasons_end(
    who: Character, form: Form, catalog: Catalog, night: SagaDate
) -> tuple[Character, str]:
    """Only their storyguide reads these words, so they may name a Taint."""
    name = who.name or UNNAMED
    lot, held = vis_for_hunger(who, form, catalog)
    if lot is not None:
        tainted = f" It was {_taint(lot, catalog)}." if lot.taint else ""
        after = _consumed(who, form, lot, catalog, night)
        return after, f"{name} consumed {_a_pawn(lot)}.{tainted}"
    vis = f"{form.capitalize()} vis"
    why = f"had no {vis} to consume"
    if held:
        names = " or ".join(sorted({_taint_name(each, catalog) for each in held}))
        why = f"consumed no {vis}, as all they have is known to be {names}"
    after = gone_hungry(who, form, night)
    return after, f"{name} {why}, and lost a Long-Term Fatigue level."


def _consumed(
    who: Character, form: Form, lot: VisLot, catalog: Catalog, now: SagaDate
) -> Character:
    return fed(spend_vis(who, {lot.id: 1}, catalog).character, form, now)


def _a_pawn(lot: VisLot) -> str:
    return vis_words(replace(lot, pawns=1))


def _taint(lot: VisLot, catalog: Catalog) -> str:
    """For a line that only the character's own storyguide may read."""
    unknown = "" if lot.taint_known else ", which the players don't know"
    return f"{_taint_name(lot, catalog)}{unknown}"


def _taint_name(lot: VisLot, catalog: Catalog) -> str:
    entry = catalog.known(lot.taint) if lot.taint else None
    return entry.name if entry else str(lot.taint)
