"""Adding, editing, deleting and giving a character's raw vis, as Commands (ADR
0048). What taints a lot is its storyguide's to say, and no answer or Diary line
someone else may read tells of it."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace

from ..catalog import Catalog, Taint
from ..diary_lines import DiaryLine
from ..records import (
    MOST_VIS_LOTS,
    UNNAMED,
    Art,
    Character,
    VisLot,
    is_whole_number,
)
from ..rules import (
    has_warning,
    names_of_taints,
    pawns_in_words,
    vis_handed_over,
    vis_words,
    with_vis_used,
)
from ..seats import seen
from .command import (
    Change,
    Command,
    RecordsRead,
    Refusal,
    refuse_others_read,
    refuse_unread,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TaintMark:
    """What a storyguide says of a lot's Taint, both parts each time. Nobody else
    may say anything of it."""

    #: The catalog's entry for it; None for vis with none.
    taint: str | None
    #: Whether the players know of it.
    known: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class AddRawVis(Command):
    """Give a character raw vis, as a lot of its own even if they have some like
    it."""

    line_kind = "vis"
    read: RecordsRead
    character_id: str
    art: Art
    pawns: int
    words: str = ""
    mark: TaintMark | None = None

    def apply(self, change: Change) -> str:
        who = _read_alone(change, self.read, self.character_id)
        mark = self.mark or TaintMark(taint=None, known=False)
        _refuse_unknown_taint(mark, None, change.catalog)
        try:
            new = VisLot(
                id=secrets.token_hex(16),
                art=self.art,
                pawns=self.pawns,
                words=" ".join(self.words.split()),
                taint=mark.taint,
                taint_known=mark.known,
            )
            after = replace(who, raw_vis=(*who.raw_vis, new))
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(after)
        what = vis_words(new)
        if new.taint:
            tainted = _taint_words(new, change.catalog)
            change.for_storyguide.append(f"{who.name or UNNAMED}'s {what}: {tainted}")
        return f"{who.name or UNNAMED} gained {what}."


@dataclass(frozen=True, slots=True, kw_only=True)
class EditRawVis(Command):
    """Say again what one of a character's lots is. Without a `mark` its Taint
    stays as it is, and the answer doesn't say there is one."""

    line_kind = "vis"
    read: RecordsRead
    character_id: str
    lot_id: str
    art: Art
    pawns: int
    words: str = ""
    mark: TaintMark | None = None

    def apply(self, change: Change) -> str | DiaryLine:
        who = _read_alone(change, self.read, self.character_id)
        old = held_lot(who, self.lot_id)
        mark = self.mark or TaintMark(taint=old.taint, known=old.taint_known)
        _refuse_unknown_taint(mark, old, change.catalog)
        try:
            new = replace(
                old,
                art=self.art,
                pawns=self.pawns,
                words=" ".join(self.words.split()),
                taint=mark.taint,
                taint_known=mark.known,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        lots = tuple(new if each == old else each for each in who.raw_vis)
        change.write.put(replace(who, raw_vis=lots))
        was, now = vis_words(old), vis_words(new)
        owner = who.name or UNNAMED
        tainted = ""
        if (new.taint, new.taint_known) != (old.taint, old.taint_known):
            tainted = f"{owner}'s {now}: {_taint_words(new, change.catalog)}"
        if was == now:
            if tainted:
                return DiaryLine(tainted, "taint")
            return f"{owner}'s {was} stayed as it was."
        if tainted:
            change.for_storyguide.append(tainted)
        return f"{owner}'s {was} became {now}."


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteRawVis(Command):
    """Take vis off a character, the whole lot at once."""

    line_kind = "vis"
    read: RecordsRead
    character_id: str
    lot_id: str

    def apply(self, change: Change) -> str:
        who = _read_alone(change, self.read, self.character_id)
        old = held_lot(who, self.lot_id)
        lots = tuple(each for each in who.raw_vis if each != old)
        change.write.put(replace(who, raw_vis=lots))
        return f"{who.name or UNNAMED} no longer has {vis_words(old)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class GiveRawVis(Command):
    """Hand a lot of vis, or some of its pawns, to another character. It arrives
    as a lot of its own, with its Taint and whether the players know of it. Both
    must have been read, so no pawn is given twice."""

    line_kind = "vis"
    read: RecordsRead
    character_id: str
    lot_id: str
    pawns: int
    receiver_id: str

    def apply(self, change: Change) -> str:
        for each in (self.character_id, self.receiver_id):
            refuse_unread(each, self.read)
        if self.receiver_id == self.character_id:
            raise Refusal("Give it to someone else.")
        if len(self.read.versions) > 2:
            raise Refusal("A gift of vis reads who gives it, who gets it and no other.")
        giver = change.saga.get(Character, self.character_id).record
        if giver.play_state == "In Creation":
            raise Refusal("A character In Creation gives no vis yet.")
        found = seen(change.viewer, change.saga, self.receiver_id)
        if found is None or not isinstance(found.record, Character):
            raise Refusal("There is no such character to give it to.")
        receiver, lot = found.record, held_lot(giver, self.lot_id)
        if not (is_whole_number(self.pawns) and 1 <= self.pawns <= lot.pawns):
            raise Refusal(f"Give from 1 to {lot.pawns} of its pawns.")
        if len(receiver.raw_vis) >= MOST_VIS_LOTS:
            raise Refusal(f"{receiver.name or UNNAMED} has no room for more vis.")
        for each in vis_handed_over(giver, lot, self.pawns, receiver):
            change.write.put(each)
        what = vis_words(replace(lot, pawns=self.pawns))
        return f"{giver.name or UNNAMED} gave {what} to {receiver.name or UNNAMED}."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetTaintedVisUsed(Command):
    """Say how many pawns with one Taint a character has used, whatever was
    counted. Only for a Taint with a warning, as no other is counted, but a count
    they have already may always be changed."""

    line_kind = "taint"
    read: RecordsRead
    character_id: str
    taint: str
    pawns: int

    def apply(self, change: Change) -> str:
        who = _read_alone(change, self.read, self.character_id)
        if all(used.taint != self.taint for used in who.tainted_vis_used):
            if not isinstance(change.catalog.get(self.taint), Taint):
                raise Refusal("The catalog has no such Taint.")
            if not has_warning(self.taint, change.catalog):
                raise Refusal("That Taint has no warning, so its use isn't counted.")
        try:
            change.write.put(with_vis_used(who, self.taint, self.pawns))
        except ValueError as error:
            raise Refusal(str(error)) from error
        what = names_of_taints((self.taint,), change.catalog)
        return (
            f"{who.name or UNNAMED}'s count of {what} vis used was set to "
            f"{pawns_in_words(self.pawns)}."
        )


def _read_alone(change: Change, read: RecordsRead, character_id: str) -> Character:
    refuse_others_read(character_id, read, "A change to vis")
    return change.saga.get(Character, character_id).record


def held_lot(who: Character, lot_id: str) -> VisLot:
    for lot in who.raw_vis:
        if lot.id == lot_id:
            return lot
    raise Refusal("The character no longer has that vis.")


def _refuse_unknown_taint(
    mark: TaintMark, old: VisLot | None, catalog: Catalog
) -> None:
    """A Taint the lot has already may stay, its source gone or out of play."""
    if mark.taint is None or (old and mark.taint == old.taint):
        return
    if not isinstance(catalog.get(mark.taint), Taint):
        raise Refusal("The catalog has no such Taint.")


def _taint_words(lot: VisLot, catalog: Catalog) -> str:
    """For a line that only the character's own storyguide may read."""
    if lot.taint is None:
        return "It has no Taint."
    name = names_of_taints((lot.taint,), catalog)
    told = "know" if lot.taint_known else "don't know"
    return f"Its Taint is {name}, which the players {told}."
