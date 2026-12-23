"""Creating and saving a whole record, as Commands (ADR 0048)."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..records import Character, Record
from ..seats import put_back
from .command import Change, Command, RecordsRead, Refusal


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
        change.write.create(kept)
        return self.words


@dataclass(frozen=True, slots=True, kw_only=True)
class Put(Command):
    """Keep changes to a record the saga already has, with the saga's own value
    in each field the actor couldn't see or may not change. It must have been
    read, so it never overwrites a change blindly. It can move a character
    back In Creation, and only `FinishCreation` moves one on."""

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
        change.write.put(kept)
        return self.words
