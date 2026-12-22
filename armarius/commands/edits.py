"""Saving a whole record, as a Command (ADR 0048)."""

from __future__ import annotations

from dataclasses import dataclass

from ..records import Record
from ..seats import put_back
from .command import Change, Command, RecordsRead, Refusal


@dataclass(frozen=True, slots=True, kw_only=True)
class Put(Command):
    """Keep `record`, new or changed, with the saga's own value in each field
    the actor couldn't see or may not change. It must have been read
    (version 0 if it was new), so it never overwrites a change blindly."""

    read: RecordsRead
    record: Record
    words: str

    def apply(self, change: Change) -> str:
        if self.record.id not in self.read.versions:
            raise Refusal(f"{self.record.id!r} wasn't read before it was changed.")
        read = self.read.versions
        kept = put_back(change.viewer, change.saga, self.record, read)
        change.write.put(kept)
        return self.words
