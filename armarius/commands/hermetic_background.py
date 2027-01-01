"""Changing what a sheet keeps under Hermetic Background: who trained a magus,
their Wizard's Sigil and who holds a member's voting sigil (ADR 0048)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..catalog import House
from ..records import MAX_CHOICE_LENGTH, UNNAMED, Character, one_line
from ..rules import ex_house
from ..seats import link_to_keep, seen
from .command import Change, Command, RecordsRead, Refusal, refuse_unread
from .edits import refuse_a_sigil_outside_the_order


@dataclass(frozen=True, slots=True, kw_only=True)
class Parens:
    """Who trained a magus: one in the saga, or a name with the catalog id of
    their House, or, with neither, nobody yet."""

    character_id: str | None = None
    name: str = ""
    house: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EditHermeticBackground(Command):
    """Change any of the three, leaving each that is None as it is. They are
    saved together, so a form that asks for all of them makes one change.
    Whoever plays the magus changes the first two, naming a parens in words
    alone; their storyguide changes any."""

    read: RecordsRead
    character_id: str
    parens: Parens | None = None
    wizard_sigil: str | None = None
    #: Who is to hold the voting sigil; empty for the member themselves.
    sigil_holder_id: str | None = None

    def apply(self, change: Change) -> str:
        refuse_unread(self.character_id, self.read)
        saved = change.saga.get(Character, self.character_id).record
        kept = saved
        if self.parens is not None:
            kept = _with_parens(kept, self.parens, change)
        if self.wizard_sigil is not None:
            if kept.type != "magus":
                raise Refusal("Only a magus has a Wizard's Sigil.")
            kept = replace(kept, wizard_sigil=self.wizard_sigil)
        if self.sigil_holder_id is not None:
            kept = replace(kept, sigil_holder_id=self._holder(saved, change))
            refuse_a_sigil_outside_the_order(kept, saved, change)
        if kept != saved:
            change.write.put(kept)
        return self._said(saved, kept, change)

    def _holder(self, saved: Character, change: Change) -> str | None:
        asked = self.sigil_holder_id or None
        if asked is not None:
            # The Diary names them, so its readers must be those who may.
            refuse_unread(asked, self.read)
        held = saved.sigil_holder_id
        return link_to_keep(change.viewer, change.saga, self.read.versions, held, asked)

    def _said(self, saved: Character, kept: Character, change: Change) -> str:
        who = kept.name or UNNAMED
        sigil = kept.wizard_sigil != saved.wizard_sigil
        holder = kept.sigil_holder_id
        voting = holder != saved.sigil_holder_id
        parens = _parens_of(kept) != _parens_of(saved)
        if sigil + voting + parens > 1:
            return f"{who}'s Hermetic Background changed."
        if parens:
            return f"{who}'s Parens changed."
        if sigil:
            return f"{who}'s Wizard's Sigil changed."
        if voting and holder is None:
            return f"{who} casts their own voting sigil."
        if voting and holder is not None:
            held_by = change.saga.get(Character, holder).record
            name = ex_house(held_by.name or UNNAMED, held_by.house, change.catalog)
            return f"{name} holds {who}'s voting sigil."
        return f"{who}'s Hermetic Background stays as it was."


def _parens_of(character: Character) -> tuple[str | None, str, str | None]:
    return character.parens_id, character.parens_name, character.parens_house


def _with_parens(who: Character, parens: Parens, change: Change) -> Character:
    """`who` with `parens` in place of any they had. Who they may be trained by
    is refused in the same words for a magus the actor can't read as for
    nobody."""
    if parens != Parens() and who.type != "magus":
        raise Refusal("Only a magus has a parens.")
    name, linked = one_line(parens.name), parens.character_id
    if linked is not None:
        if name or parens.house is not None:
            raise Refusal("A parens is a magus in the saga or a name, not both.")
        found = seen(change.viewer, change.saga, linked)
        magus = found.record if found else None
        if (
            not isinstance(magus, Character)
            or magus.type != "magus"
            or magus.id == who.id
        ):
            raise Refusal("A parens in the saga is another magus.")
    if len(name) > MAX_CHOICE_LENGTH:
        raise Refusal("The parens's name is too long.")
    if parens.house is not None:
        if not name:
            raise Refusal("A parens's House goes with their name.")
        known = isinstance(change.catalog.get(parens.house), House)
        if not known and parens.house != who.parens_house:
            raise Refusal("The catalog has no such House.")
    return replace(who, parens_id=linked, parens_name=name, parens_house=parens.house)
