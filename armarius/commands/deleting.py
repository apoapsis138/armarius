"""Deleting a character, as a Command (ADR 0048)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog.holdings import HIDDEN_HOLDER
from ..records import UNNAMED, Character, SeasonPlan
from ..seats import Viewer, can_read, named_parens
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_unread


@dataclass(frozen=True, slots=True, kw_only=True)
class Delete(Command):
    """Take a character out of the saga, with everything on their sheet and
    their Season plans. One another record links to stays, unless it is a plan
    they were to teach in, which is left without a teacher, or a magus they
    trained, who keeps their name and House as a parens."""

    read: RecordsRead
    character_id: str

    def apply(self, change: Change) -> str:
        refuse_unread(self.character_id, self.read)
        who = change.saga.get(Character, self.character_id).record
        if holds := sigils_held(change.saga, change.viewer, who):
            raise Refusal(holds)
        for plan in change.saga.season_plans(teacher_id=who.id):
            change.write.put(replace(plan.record, teacher_id=None))
        for plan in change.saga.season_plans(character_id=who.id):
            change.write.delete(SeasonPlan, plan.record.id)
        for filius in trained_by(change.saga, who):
            change.write.put(replace(filius, **named_parens(who)))
        change.write.delete(Character, who.id)
        return f"{who.name or UNNAMED} was deleted."


def trained_by(saga: SagaReads, who: Character) -> list[Character]:
    """Everyone whose parens is `who`, whether or not anyone may know of them."""
    everyone = (stored.record for stored in saga.find(Character))
    return [each for each in everyone if each.parens_id == who.id]


def sigils_held(saga: SagaReads, viewer: Viewer, who: Character) -> str:
    """Why `who`, whom `viewer` runs, can't be deleted while they hold another's
    voting sigil, in words that name only magi `viewer` may know of; empty if
    they hold none."""
    giving = [
        stored.record
        for stored in saga.find(Character)
        if stored.record.sigil_holder_id == who.id
    ]
    if not giving:
        return ""
    held = sorted(
        f"{each.name or UNNAMED}'s sigil" for each in giving if can_read(viewer, each)
    )
    if len(held) < len(giving):
        held.append(f"the sigil of {HIDDEN_HOLDER[0].lower()}{HIDDEN_HOLDER[1:]}")
    *others, last = held
    listed = f"{', '.join(others)} and {last}" if others else last
    sigils = "sigils" if others else "sigil"
    name = who.name or UNNAMED
    return f"{name} holds {listed}. Give the {sigils} back, then delete {name}."
