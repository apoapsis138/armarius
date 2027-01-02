"""What is known here of a form a joined saga's host holds open. The host drops
it with the connection, so one the connection was lost under is over."""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Final

from ..port import Told
from ..remote.client import HostSilentError, HostUnreachableError, SeatClientError
from ..remote.page_asks import Answering, Asking, Made, TurnedDown
from ..remote.view_codec import HeldForm
from .waiting import Deliver

FORM_LOST: Final = (
    "The connection was lost. This form cannot be saved. "
    "Close then re-open to resume editing."
)
CLOSED: Final = "The saga was closed."
log = logging.getLogger(__name__)

#: What came back from the host, or why nothing did.
type HostAnswer = Answering | SeatClientError


def held(handle: str) -> HeldForm | None:
    return HeldForm(handle) if handle else None


@dataclass(slots=True)
class SeatForm:
    #: What the host knows it by.
    name: str
    #: Asks the host something, by a request id if it is given one.
    send: Callable[[Asking, Deliver[HostAnswer], str], None]
    #: It may be answered, again after a refusal too.
    open: bool = True
    #: The connection it was opened over is gone.
    lost: bool = False
    #: What the host said of it as it was agreed to.
    told: Told | None = None
    #: What the host has to ask next, once it was agreed to.
    then: HeldForm | None = None

    def ask(
        self, asking: Asking, deliver: Deliver[HostAnswer], request_id: str = ""
    ) -> None:
        """Ask about it, unless the host has let it go."""

        def came(answer: HostAnswer) -> None:
            if not isinstance(answer, HostSilentError):
                self.lost |= isinstance(answer, HostUnreachableError)
            if self.lost and isinstance(answer, TurnedDown):
                # Asked over the next connection, which never held it.
                answer = HostUnreachableError(FORM_LOST)
            deliver(answer)

        if self.lost:
            deliver(HostUnreachableError(FORM_LOST))
        else:
            self.send(asking, came, request_id)

    def settle(self, answer: HostAnswer) -> None:
        """Note what agreeing to it came to: only a refusal leaves it open."""
        self.open = isinstance(answer, TurnedDown) and answer.again
        if isinstance(answer, Made | TurnedDown):
            self.told = answer.told
        if isinstance(answer, Made):
            self.then = held(answer.then)

    def why_over(self) -> str:
        """Why it can't be saved, if the connection is why."""
        return FORM_LOST if self.lost else ""


def outcome[Out](future: Future[Out]) -> Out | SeatClientError:
    """What `future` came to, or the error that says why it came to nothing."""
    if future.cancelled():
        return HostUnreachableError(CLOSED)
    if (error := future.exception()) is None:
        return future.result()
    if isinstance(error, SeatClientError):
        return error
    # Delivered as an error too, so that a wait always ends.
    log.error("Asking the host failed.", exc_info=error)
    return SeatClientError("Armarius couldn't read the host's answer.")
