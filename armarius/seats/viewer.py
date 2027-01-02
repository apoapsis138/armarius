"""Who is asking: the host's desktop or a Remote seat, by the id records name
them by, and the role they hold now."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, NamedTuple

from ..diary_lines import Removal
from ..records import (
    HOST,
    TROUPE,
    Book,
    Character,
    Disclosure,
    PlayState,
    Record,
    Role,
    SeasonPlan,
    TeachingRequest,
)

#: What a viewer is to a record, from the least to the most.
Standing = Literal["anyone", Role]


@dataclass(frozen=True, slots=True)
class Viewer:
    id: str
    role: Role

    @property
    def is_named_player(self) -> bool:
        """In the player role and someone in particular: `TABLE`'s id is no
        player's."""
        return self.role == "player" and self.id != ""

    @property
    def player(self) -> str | None:
        """Its id in the player role, `TABLE`'s empty one included; None for a
        storyguide."""
        return self.id if self.role == "player" else None

    def is_player(self, actor: str) -> bool:
        """Whether `actor` names this viewer, in the player role."""
        return self.is_named_player and actor == self.id

    def is_actor(self, actor: str, *, as_player: bool) -> bool:
        """Whether that is how the Diary names this viewer, in the role they have:
        the host by no name at all, as `TABLE` is never named."""
        if as_player:
            return self.is_player(actor)
        return self.role == "storyguide" and actor == (
            "" if self.id == HOST else self.id
        )

    def was_told(self, told: Disclosure) -> bool:
        """Whether it was to this viewer, in the player role, or to every player."""
        return self.is_player(told.player_id) or (
            self.is_named_player and told.player_id == TROUPE
        )

    def is_among(self, storyguides: frozenset[str] | None) -> bool:
        """Whether those ids name this viewer, in the storyguide role; None is
        every storyguide."""
        return self.role == "storyguide" and (
            storyguides is None or self.id in storyguides
        )

    def runs(self, record: Record) -> bool:
        """Whether the viewer is a storyguide of `record`: it is theirs, or
        assigned to no one (ADR 0015, which excepts nobody, the host
        included). A Season plan, a book or a request to be taught names none:
        whoever runs its character or holder does, so one is asked about through
        `seats.reads`, and nobody runs it here."""
        if isinstance(record, SeasonPlan | Book | TeachingRequest):
            return False
        return self.role == "storyguide" and record.storyguide_id in ("", self.id)

    def plays(self, record: Record) -> bool:
        """Whether `record` is a character the viewer plays, in the player
        role, theirs or the troupe's: a storyguide who also plays sees and
        changes those characters as a player only once they switch to it."""
        return (
            self.is_named_player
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


class TypedActs(NamedTuple):
    """What a viewer who plays or runs a character may do with an entry typed in
    their Diary, whether or not it is Removed."""

    edit: bool = False
    remove: bool = False
    put_back: bool = False


def typed_acts(
    viewer: Viewer, writer: str, removal: Removal | None, *, by_player: bool
) -> TypedActs:
    """Its writer, in the role they wrote it in, edits it. They Remove it, and a
    storyguide a player's. Whoever Removed it puts it back, and any storyguide, so
    that no player brings back what a storyguide took out. Until it is Removed,
    putting it back is for whoever may Remove it: to ask tells nobody else of it."""
    runs = viewer.role == "storyguide"
    own = viewer.is_actor(writer, as_player=by_player)
    remove = own or (runs and by_player)
    return TypedActs(
        edit=own,
        remove=remove,
        put_back=runs or viewer.is_actor(removal.by, as_player=removal.as_player)
        if removal
        else remove,
    )


def may_take(standing: Standing, play_state: PlayState) -> bool:
    """Whether one of that `standing` to a character may change their Virtues,
    Flaws and tradition: whoever runs or plays them In Creation, and only their
    storyguide once they are In Play."""
    return standing == "storyguide" or (
        standing != "anyone" and play_state == "In Creation"
    )


#: Everyone at the table at once: whatever any player may read.
TABLE = Viewer("", "player")
#: Whoever is at the host's own desktop, which reads for TABLE in Player view.
DESKTOP = Viewer(HOST, "storyguide")
