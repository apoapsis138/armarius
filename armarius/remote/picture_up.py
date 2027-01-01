"""A picture on its way from a seat: its pieces, held until the whole is here.

Nothing of it reaches the saga or the disk before then, so one that is given
up, or whose connection ends, leaves nothing behind.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, TypeIs, get_args

from .protocol import (
    PIECE,
    PIECES_AT_ONCE,
    ClientMessage,
    PortraitPartMsg,
    SetPortraitMsg,
    WireProtocolError,
)

#: The kinds of picture a host opens for a seat.
OpenedKind = Literal["png", "jpg"]
#: A new picture drawn from the bytes of one and its kind. ValueError, in words,
#: if it can't be drawn.
FreshCopy = Callable[[bytes, OpenedKind], bytes]


def opened_kind(suffix: str) -> OpenedKind | None:
    """The kind a file of that suffix is; None for one a host doesn't open."""
    return next((kind for kind in get_args(OpenedKind) if suffix == f".{kind}"), None)


class Upload:
    """What `head` began. A connection has one at a time."""

    def __init__(self, head: SetPortraitMsg) -> None:
        self._head = head
        self._held = bytearray(head.piece)
        self.is_open = True
        #: Its pieces that may already be on their way when it is given up.
        self._late = PIECES_AT_ONCE

    def close(self) -> None:
        """Give it up, and what is held of it."""
        self.is_open = False
        self._held.clear()

    def takes(self, msg: ClientMessage) -> bool:
        """Whether `msg` is a piece of this while it is open."""
        return self.is_open and self._has(msg)

    def lets_by(self, msg: ClientMessage) -> bool:
        """Whether `msg` is outside the limit on messages: the next piece, or
        one of the few that follow once this is given up."""
        if not self._has(msg):
            return False
        if self.is_open:
            return self._is_next(msg)
        self._late -= 1
        return self._late >= 0

    def _has(self, msg: ClientMessage) -> TypeIs[PortraitPartMsg]:
        """Whether `msg` is a piece of this, asked in the role that began it."""
        return (
            isinstance(msg, PortraitPartMsg)
            and msg.upload == self._head.request_id
            and msg.as_role == self._head.as_role
        )

    def _is_next(self, part: PortraitPartMsg) -> bool:
        at = len(self._held)
        return part.at == at and len(part.piece) == min(PIECE, self._head.size - at)

    def add(self, part: PortraitPartMsg) -> None:
        """Hold the next piece. WireProtocolError for any other, so what comes
        of one upload is never more than the size it was let in at."""
        if not self._is_next(part):
            raise WireProtocolError("malformed", "That isn't the next piece.")
        self._held += part.piece

    def whole(self, request_id: str) -> SetPortraitMsg | None:
        """The message it comes to, answered as `request_id`; None until its
        last piece is here."""
        if len(self._held) < self._head.size:
            return None
        return self._head.model_copy(
            update={"request_id": request_id, "piece": bytes(self._held)}
        )
