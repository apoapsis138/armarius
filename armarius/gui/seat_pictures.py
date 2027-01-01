"""The Pictures a joined seat has been sent, and what became of one it sends."""

from __future__ import annotations

from collections import OrderedDict
from typing import Final

from ..commands import Applied
from ..port import OUT_OF_DATE, SheetView, Told
from ..port.pages import Page
from ..port.portrait import NOT_CHANGED, NOT_SENT
from ..port.saga import SagaView
from ..remote.client import HostUnreachableError, SeatClientError
from ..remote.page_asks import Made, TurnedDown
from .source import Sent

#: The most the Pictures kept may come to (bytes). A page's past that are drawn
#: as if they were gone.
MOST_PICTURES: Final = 64 * 1024 * 1024

CONNECTION_LOST: Final = "Connection Lost"
NOTHING_SENT: Final = "The connection is lost, so nothing was sent."
_PICTURE_NOT_SENT: Final = (
    "The connection is lost, so the picture wasn't sent. Nothing was changed."
)


class PicturesKept:
    """Pictures by name, those shown longest ago let go first."""

    def __init__(self) -> None:
        self._kept: OrderedDict[str, bytes] = OrderedDict()

    def get(self, name: str) -> bytes | None:
        return self._kept.get(name)

    def missing(self, named: set[str]) -> set[str]:
        return named - self._kept.keys()

    def keep(self, name: str, picture: bytes, named: set[str]) -> None:
        """Keep one of a page's `named`, if they don't come to too much."""
        size = sum(len(self._kept.get(each, b"")) for each in named)
        if size + len(picture) <= MOST_PICTURES:
            self._kept[name] = picture

    def trim(self, named: set[str]) -> None:
        for name in named & self._kept.keys():
            self._kept.move_to_end(name)
        size = sum(map(len, self._kept.values()))
        while size > MOST_PICTURES and next(iter(self._kept)) not in named:
            _, dropped = self._kept.popitem(last=False)
            size -= len(dropped)


def named_by(page: Page) -> set[str]:
    match page.view:
        case SagaView() as front:
            return {who.portrait for who in front.people if who.portrait}
        case SheetView() as sheet if sheet.portrait:
            return {sheet.portrait}
        case _:
            pass
    return set()


def portrait_outcome(
    answer: Made | TurnedDown | SeatClientError, *, sending: bool
) -> Sent:
    """What to show for the host's `answer` to a portrait. Nothing for one lost
    that may have been kept, which is said once its box is closed."""
    match answer:
        case Made():
            return Applied(event=None)
        case TurnedDown():
            words = OUT_OF_DATE if answer.reason == "stale" else answer.words
            return Told(title=NOT_SENT if sending else NOT_CHANGED, words=words)
        case HostUnreachableError(after_send=False):
            words = _PICTURE_NOT_SENT if sending else NOTHING_SENT
            return Told(title=CONNECTION_LOST, words=words)
        case _:
            pass
    return None
