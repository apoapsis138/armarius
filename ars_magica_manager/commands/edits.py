"""Direct edits to a record, as Commands (ADR 0034)."""

from __future__ import annotations

from dataclasses import dataclass

from ..records import Record
from .command import Change, Command, RecordsRead, Refusal


@dataclass(frozen=True, slots=True, kw_only=True)
class Put(Command):
    """Keep `record` as given, new or changed. It must have been read
    (version 0 if it was new), so it never overwrites a change blindly."""

    record: Record
    words: str

    def apply(self, change: Change) -> str:
        if not (
            isinstance(self.read, RecordsRead) and self.record.id in self.read.versions
        ):
            raise Refusal(f"{self.record.id!r} wasn't read before it was changed.")
        change.write.put(self.record)
        return self.words
