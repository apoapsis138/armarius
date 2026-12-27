"""Who is asking: the host's desktop or a Remote seat, by the id records name
them by, and the role they hold now."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..records import HOST, TROUPE, Character, Record, Role

#: What a viewer is to a record, from the least to the most.
Standing = Literal["anyone", Role]


@dataclass(frozen=True, slots=True)
class Viewer:
    id: str
    role: Role

    def runs(self, record: Record) -> bool:
        """Whether the viewer is a storyguide of `record`: it is theirs, or
        assigned to no one (ADR 0015, which excepts nobody, the host
        included)."""
        return self.role == "storyguide" and record.storyguide_id in ("", self.id)

    def plays(self, record: Record) -> bool:
        """Whether `record` is a character the viewer plays, in the player
        role, theirs or the troupe's: a storyguide who also plays sees and
        changes those characters as a player only once they switch to it."""
        return (
            self.role == "player"
            and self.id != ""
            and isinstance(record, Character)
            and record.owner in (self.id, TROUPE)
        )

    def for_players(self) -> Viewer:
        """Whose reading a copy for the players holds: in the player role the
        viewer's own; a storyguide's is the table's, who play nobody, so it
        never holds more than the storyguide reads."""
        return self if self.role == "player" else TABLE

    def standing(self, record: Record) -> Standing:
        if self.runs(record):
            return "storyguide"
        return "player" if self.plays(record) else "anyone"


#: Everyone at the table at once: whatever any player may read.
TABLE = Viewer("", "player")
#: Whoever is at the host's own desktop, which has no switch to the player's
#: view yet.
DESKTOP = Viewer(HOST, "storyguide")
