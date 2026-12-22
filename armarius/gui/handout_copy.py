"""A shown written Handout's copy on the desktop: drawn on its Stationery
in the same window a storyguide's Preview opens (handout_page), from a
Reading the core laid out through its one tag parser
(handout_layout.reading, handout_markup.blocks).

The pictures are the bytes the copy holds (fetched by the picture request
at a seat), read through the picture loader; one that isn't there, or
can't be drawn, is a placeholder saying so, worded for the Reading's
author or a reader.

Pattern: the desktop's half of the Bridge handout_layout describes."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from ..handout_layout import Reading
from .handout_page import Drawn, HandoutWindow, loaded
from .themes import Palette


def drawn(reading: Reading) -> list[Drawn]:
    """Each of a Reading's pictures drawn, or why it can't be
    (handout_page.loaded, given why one not to hand isn't), by number
    less one."""
    return [
        loaded(data, reading.why_missing(number))
        for number, data in enumerate(reading.pictures, 1)
    ]


def copy_window(
    reading: Reading,
    p: Palette,
    parent: QWidget | None = None,
    *,
    follows: bool = False,
) -> HandoutWindow:
    """The window a shown written Handout's copy opens in: its page on its
    Stationery, on the theme's paper, with Close; given `follows`, the
    records it links are links (HandoutWindow)."""
    window = HandoutWindow(
        reading.laid,
        p,
        drawn(reading),
        parent,
        follows=follows,
        author=reading.author,
    )
    window.setObjectName("shown-handout")
    return window
