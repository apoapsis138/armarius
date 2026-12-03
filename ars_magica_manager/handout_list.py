"""Each Player's Handouts: those they own, then those given them (Shared,
or Shown: shows.py gives Reads), in the saga's order. Every one is a live
Handout (ADR 0038), read as it is now, so the list is the saga's, and a
seat's is its own copy of the saga (seat_view sends it only the Handouts
its Player may read).

Pattern: Protection Proxy. `readable` decides whose list a reader may
read: their own, or any Player's for the storyguide."""

from __future__ import annotations

from . import chronicle, viewing
from .models import Handout, Saga

#: What a Handout holds: a record (shows.py made it of one), a picture,
#: or written words (handouts.py).
RECORD, PICTURE, WRITTEN = "record", "picture", "written"
#: How a picture Handout's source begins (shows.PICTURE_SOURCE).
_PICTURE_SOURCE = "picture:"


def kind_of(handout: Handout) -> str:
    """What `handout` holds: a record, a picture, or written words."""
    if not handout.source:
        return WRITTEN
    return PICTURE if handout.source.startswith(_PICTURE_SOURCE) else RECORD


def written_key(handout_id: str) -> str:
    """How a list and its arrangement name a Handout: by its id."""
    return f"handout:{handout_id}"


def given_to(saga: Saga, player_id: str) -> list[Handout]:
    """Player `player_id`'s own Handouts, then those given them, in the
    saga's order: their list's (every storyguide reads the rest, but a
    list of a player's own holds only what is theirs or given them;
    handout_access has the rule)."""
    if not player_id:
        return []
    own = [h for h in saga.handouts if h.owner == player_id]
    given = [h for h in saga.handouts if h.owner != player_id and player_id in h.grants]
    return [*own, *given]


#: Why a reader is refused another Player's Handouts.
NOT_YOURS = "Those Handouts aren't yours to read."


def readable(saga: Saga, player_id: str, reader: str) -> bool:
    """Whether `reader` may read Player `player_id`'s Handouts: their own,
    or any Player's for a storyguide (viewing)."""
    if reader == player_id:
        return True
    return chronicle.viewer_of(saga, reader).is_storyguide or (reader == viewing.HOST)
