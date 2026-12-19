"""Undo Last Season from a storyguide's Remote seat (undo_season.py).

The backups are the host's, so the seat only asks: `undo_offer` says what
can be undone (the season it goes back to, the season it is now, and the
records changed since), and `undo_season` does it, on the host's own saga
and backups, with the same checks. Every seat then reads the saga as it is
again. Only a Storyguide-role seat may ask (ADR 0014); anything else gets
the one refusal. While another storyguide runs a record, the undo is left
to the host's own computer (ADR 0015), and the seat is told so.

Pattern: two more Commands in the member registry's table (protocol.py).
"""

from __future__ import annotations

from .. import players, storage, undo_season
from ..models import Saga
from . import audit
from .protocol import (
    STORYGUIDE_ONLY,
    Body,
    Field,
    MessageSpec,
    Refused,
    Reply,
    Session,
)

#: How the changed records travel in one reply.
SEPARATOR = "\n"
#: The reply while the undo is left to the host's own computer.
LEFT_TO_HOST = "left_to_host"


def _storyguides_offer(
    saga_id: str, session: Session
) -> tuple[Saga, str, undo_season.Undo | None] | Reply:
    """The host's saga, the seat's player's name and what can be undone;
    Refused unless the seat is a storyguide's. While another storyguide
    runs a record, now or in the copies the undo reads, the LEFT_TO_HOST
    reply instead, read before any name is: an undo puts back the whole
    saga, theirs too, and the records changed since would name what that
    seat may not read (ADR 0015). As Advance Season, it is then left to
    the host (viewing.SEASON_WIDE), but a seat missing another's unknown
    records can't always tell, so it is told, and not as a strike."""
    try:
        saga = storage.load_saga(saga_id)
    except (OSError, ValueError) as gone:
        raise Refused from gone
    player = players.player_by_id(saga, session.player_id)
    if player is None or player.role != players.STORYGUIDE:
        raise Refused
    found = undo_season.offer(saga)
    if found is not None and undo_season.another_ran(saga, found, player.id):
        return Reply(LEFT_TO_HOST)
    return saga, player.name, found


def undo_specs(saga_id: str, log: audit.AuditLog | None = None) -> list[MessageSpec]:
    """`undo_offer` and `undo_season`, for a signed-in storyguide's seat."""

    def offer(session: Session, body: Body) -> Reply:
        got = _storyguides_offer(saga_id, session)
        if isinstance(got, Reply):
            return got
        _saga, _name, found = got
        if found is None:
            return Reply("no_undo")
        return Reply(
            "undo",
            {
                "back_to": found.back_to,
                "now": found.now,
                "lost": SEPARATOR.join(found.lost)[:4000],
            },
        )

    def undo(session: Session, body: Body) -> Reply:
        got = _storyguides_offer(saga_id, session)
        if isinstance(got, Reply):
            return got
        saga, name, found = got
        if found is None or found.now != str(body["now"]):
            return Reply("no_undo")  # gone, or the saga moved meanwhile
        try:
            done = undo_season.undo(saga, found, defer_backup_rotation=True)
            storage.save_saga(saga, storage.Saver(name))
        except ValueError:
            raise Refused from None
        if done.finish is not None:
            done.finish()
        if log is not None:
            log.record(
                audit.SEASON_UNDONE,
                player_id=session.player_id,
                device_id=session.device_id,
            )
        return Reply("undone", {"message": done.message})

    return [
        MessageSpec("undo_offer", {}, offer, STORYGUIDE_ONLY),
        MessageSpec(
            "undo_season", {"now": Field(str, max_length=40)}, undo, STORYGUIDE_ONLY
        ),
    ]
