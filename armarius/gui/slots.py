"""The shell's slot for a feature's own page, such as the Chronicle's: the
window draws whatever is in `SHELL_PAGES` without knowing what it is (ADR
0051).

Pattern: Strategy kept as a plain dict. The core adds nothing to it and never
imports a feature; with the dict empty the shell is whole.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from PySide6.QtWidgets import QScrollArea

from ..port import PageView
from ..seats import Viewer
from .open_saga import OpenSaga
from .themes import Palette


class PageSlot(Protocol):
    """A feature's page over the open saga, as `viewer` may have it, in the
    theme `p`, with the view it was drawn from, which the window heads itself
    by. It is asked for again on every change to the saga."""

    def __call__(
        self, saga: OpenSaga, viewer: Viewer, p: Palette
    ) -> tuple[PageView, QScrollArea]: ...


@dataclass(frozen=True, slots=True)
class ShellPage:
    #: Its name on the trail.
    title: str
    build: PageSlot


#: The pages features have added, by key.
SHELL_PAGES: dict[str, ShellPage] = {}
