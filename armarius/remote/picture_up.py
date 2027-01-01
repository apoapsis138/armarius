"""A picture on its way from a seat: its pieces, held until the whole is here.

Nothing of it reaches the saga or the disk before then, so one that is given
up, or whose connection ends, leaves nothing behind.
"""

from __future__ import annotations

from .protocol import (
    PIECE,
    ClientMessage,
    PortraitPartMsg,
    SetPortraitMsg,
    WireProtocolError,
)


class Upload:
    """What `head` began. A connection has one at a time."""

    def __init__(self, head: SetPortraitMsg) -> None:
        self._head = head
        self._held = bytearray(head.piece)

    def takes(self, msg: ClientMessage) -> bool:
        """Whether `msg` is a piece of this, asked in the role that began it."""
        return (
            isinstance(msg, PortraitPartMsg)
            and msg.upload == self._head.request_id
            and msg.as_role == self._head.as_role
        )

    def add(self, part: PortraitPartMsg) -> None:
        """Hold the next piece. WireProtocolError for any other, so what comes
        of one upload is never more than the size it was let in at."""
        at = len(self._held)
        if part.at != at or len(part.piece) != min(PIECE, self._head.size - at):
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
