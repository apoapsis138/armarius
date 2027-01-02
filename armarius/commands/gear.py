"""Gear on a character: what an edit of it is checked against, and handing a
piece to someone else as a Command (ADR 0048)."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Armor, Catalog, CatalogEntry, Weapon
from ..records import (
    MOST_GEAR_PIECES,
    UNNAMED,
    Character,
    GearItem,
    is_whole_number,
)
from ..rules import gear_name, handed_over, with_gear_ids
from ..seats import seen
from .command import Change, Command, RecordsRead, Refusal, refuse_unread


def settle_gear(new: Character, saved: Character | None, catalog: Catalog) -> Character:
    """An edited character, with a random id on each piece the edit adds.
    Refuses an id the edit made up or moved to something else, and a weapon or
    armor in a form that the catalog doesn't have it in. One saved in that form
    may stay."""
    had = {piece.id: piece for piece in saved.gear if piece.id} if saved else {}
    for piece in new.gear:
        was = had.get(piece.id)
        if piece.id and was is None:
            raise Refusal("An edit can't choose a piece of gear's id.")
        if was and was.entry != piece.entry:
            raise Refusal("An edit can't turn a piece of gear into something else.")
        if piece.entry and (was is None or was.coverage != piece.coverage):
            _refuse_wrong_form(piece, catalog.get(piece.entry))
    return with_gear_ids(new)


def _refuse_wrong_form(piece: GearItem, entry: CatalogEntry | None) -> None:
    match entry:
        case Weapon(is_unarmed=True):
            raise Refusal(f"{entry.name} is a way to fight, and nobody can have one.")
        case Weapon() if piece.coverage is not None:
            raise Refusal(
                f"{entry.name} is no armor, so it is neither partial nor full."
            )
        case Armor() if piece.coverage is None:
            raise Refusal(f"Say whether the {entry.name} is partial or full.")
        case Armor() if not entry.is_made_as(piece):
            raise Refusal(f"There is no {piece.coverage} {entry.name}.")
        case Weapon() | Armor():
            pass
        case _:
            raise Refusal("The catalog has no such Weapon or armor.")


@dataclass(frozen=True, slots=True, kw_only=True)
class GiveGear(Command):
    """Hand a piece of gear, or some of several alike, to another character.
    It arrives carried and with an id of its own, so nothing that named it where
    it was finds it again. Both must have been read, so one piece is never given
    twice."""

    line_kind = "gear"
    read: RecordsRead
    #: Who gives it.
    character_id: str
    item_id: str
    quantity: int
    receiver_id: str

    def apply(self, change: Change) -> str:
        for each in (self.character_id, self.receiver_id):
            refuse_unread(each, self.read)
        if self.receiver_id == self.character_id:
            raise Refusal("Give it to someone else.")
        giver = change.saga.get(Character, self.character_id).record
        found = seen(change.viewer, change.saga, self.receiver_id)
        if found is None or not isinstance(found.record, Character):
            raise Refusal("There is no such character to give it to.")
        receiver = found.record
        piece = next((each for each in giver.gear if each.id == self.item_id), None)
        if piece is None or not self.item_id:
            raise Refusal(f"{giver.name or UNNAMED} doesn't have that.")
        if not (
            is_whole_number(self.quantity) and 1 <= self.quantity <= piece.quantity
        ):
            raise Refusal(f"Give from 1 to {piece.quantity} of it.")
        if len(receiver.gear) >= MOST_GEAR_PIECES:
            raise Refusal(f"{receiver.name or UNNAMED} has no room for more gear.")
        for each in handed_over(giver, piece, self.quantity, receiver):
            change.write.put(each)
        name = gear_name(change.catalog, piece)
        what = name if self.quantity == 1 else f"{name} ({self.quantity})"
        return f"{giver.name or UNNAMED} gave {what} to {receiver.name or UNNAMED}."
