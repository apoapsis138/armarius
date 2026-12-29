"""Deleting a character, as a Command (ADR 0048)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog.holdings import HIDDEN_HOLDER
from ..records import UNNAMED, Character
from ..seats import Viewer, can_read
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal
from .edits import refuse_unread


@dataclass(frozen=True, slots=True, kw_only=True)
class Delete(Command):
    """Take a character out of the saga for good, with everything on their
    sheet. One another record links to stays."""

    read: RecordsRead
    character_id: str

    def apply(self, change: Change) -> str:
        refuse_unread(self.character_id, self.read)
        who = change.saga.get(Character, self.character_id).record
        if holds := sigils_held(change.saga, change.viewer, who):
            raise Refusal(holds)
        change.write.delete(Character, who.id)
        return f"{who.name or UNNAMED} was deleted."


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
