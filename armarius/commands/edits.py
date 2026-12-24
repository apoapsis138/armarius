"""Creating and saving a whole record, as Commands (ADR 0048)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Final

from ..catalog import (
    Ability,
    Catalog,
    CatalogEntry,
    CitedTable,
    House,
    Spell,
    VirtueOrFlaw,
)
from ..records import Character, Grant, Record
from ..seats import put_back
from .command import Change, Command, RecordsRead, Refusal

#: What a catalog id on a character must name, in a refusal's words.
_NAMED: Final[dict[str, type[CatalogEntry]]] = {
    "House": House,
    "Virtue or Flaw": VirtueOrFlaw,
    "Ability": Ability,
    "Spell": Spell,
    "Reputation type": CitedTable,
    "giver": CatalogEntry,
}


def _catalog_ids(character: Character) -> Iterator[tuple[str, str, str]]:
    """Each catalog id an edit can put on a character: what it is saved on,
    what it must name and the id. The creation ledger is left out, since no
    edit changes it."""

    def given(on: str, grant: Grant) -> Iterator[tuple[str, str, str]]:
        if grant.by:
            yield on, "House" if grant.by_house else "giver", grant.by

    if character.house is not None:
        yield "House", "House", character.house
    for on, held in (
        ("Virtue or Flaw", character.virtues_and_flaws),
        ("Spell", character.spells),
    ):
        for taken in held:
            yield on, on, taken.id
            if taken.grant:
                yield from given(on, taken.grant)
    for ability in character.abilities:
        yield "Ability", "Ability", ability.id
        for grant in ability.grants:
            yield from given("Ability", grant)
    for reputation in character.reputations:
        yield "Reputation type", "Reputation type", reputation.type


def _refuse_unknown_ids(new: Record, saved: Record | None, catalog: Catalog) -> None:
    """Refuse an edit that adds a catalog id naming nothing loaded. One saved in
    the same place stays, so a character can still be edited once a pack is
    gone. The refusal doesn't repeat the id."""
    if not isinstance(new, Character):
        return
    kept: set[tuple[str, str, str]] = set()
    if isinstance(saved, Character):
        kept.update(_catalog_ids(saved))
    for on, what, entry_id in _catalog_ids(new):
        if (on, what, entry_id) in kept:
            continue
        entry = (
            catalog.table(entry_id, measures="reputation_type")
            if what == "Reputation type"
            else catalog.get(entry_id)
        )
        if not isinstance(entry, _NAMED[what]):
            raise Refusal(f"The catalog has no such {what}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Create(Command):
    """Keep a new record whose id is empty; the writer gives it a fresh
    random id inside the transaction and returns it on `Applied.created_id`."""

    record: Record
    words: str
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))

    def apply(self, change: Change) -> str:
        if self.record.id != "":
            raise Refusal("A new record must not carry an id.")
        kept = put_back(change.viewer, change.saga, self.record, self.read.versions)
        _refuse_unknown_ids(kept, None, change.catalog)
        change.write.create(kept)
        return self.words


@dataclass(frozen=True, slots=True, kw_only=True)
class Put(Command):
    """Keep changes to a record the saga already has, with the saga's own value
    in each field the actor couldn't see or may not change. It must have been
    read, so it never overwrites a change blindly. It can move a character
    back In Creation, and only `FinishCreation` moves one on. Like `Create`, it
    adds no catalog id that names nothing loaded."""

    read: RecordsRead
    record: Record
    words: str

    def apply(self, change: Change) -> str:
        if self.record.id not in self.read.versions:
            raise Refusal(f"{self.record.id!r} wasn't read before it was changed.")
        read = self.read.versions
        kept = put_back(change.viewer, change.saga, self.record, read)
        if (
            isinstance(kept, Character)
            and kept.play_state == "In Play"
            and change.saga.get(Character, kept.id).record.play_state == "In Creation"
        ):
            raise Refusal("A character goes In Play by finishing their creation.")
        saved = change.saga.look_up(kept.id)
        _refuse_unknown_ids(kept, saved.record if saved else None, change.catalog)
        change.write.put(kept)
        return self.words
