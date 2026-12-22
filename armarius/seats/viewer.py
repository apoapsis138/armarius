"""Who is asking: the host's desktop or a Remote seat, by the id records name
them by, and the role they hold now."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..records import Character, Record

Role = Literal["player", "storyguide"]

#: The host's own id, which a record they run names as its storyguide. No
#: seat may be admitted under it.
HOST = "host"

#: What a viewer is to a record, from the least to the most.
Standing = Literal["anyone", "player", "storyguide"]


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
        role: a storyguide who also plays sees and changes their own
        characters as a player only once they switch to it."""
        return (
            self.role == "player"
            and isinstance(record, Character)
            and record.owner == self.id != ""
        )

    def standing(self, record: Record) -> Standing:
        if self.runs(record):
            return "storyguide"
        return "player" if self.plays(record) else "anyone"


#: Whoever is at the host's own desktop, which has no switch to the player's
#: view yet.
DESKTOP = Viewer(HOST, "storyguide")
