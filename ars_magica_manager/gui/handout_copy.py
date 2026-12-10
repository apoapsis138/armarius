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

from collections.abc import Sequence

from PySide6.QtWidgets import QWidget

from ..handout_layout import Reading
from .handout_page import HandoutWindow, Shown, loaded
from .themes import Palette


def pixmaps(pictures: Sequence[bytes | None], waiting: bool = False) -> list[Shown]:
    """Each picture's bytes drawn, or why they can't be (handout_page.loaded),
    by number less one; while one not to hand is `waiting` (still on its
    way), None, a plain box, for it."""
    return [None if data is None and waiting else loaded(data) for data in pictures]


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
        pixmaps(reading.pictures, reading.waiting),
        parent,
        follows=follows,
        author=reading.author,
    )
    window.setObjectName("shown-handout")
    return window
