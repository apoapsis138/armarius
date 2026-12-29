"""Helpers for windows that host a record page holding a Codex."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from ..style.pieces import PinnedPage

if TYPE_CHECKING:
    from .codex import Codex

#: Below this window height the rail's rows are drawn short so every chapter
#: fits above the season card (such as on a 1366x768 laptop).
COMPACT_BELOW = 800


@runtime_checkable
class CodexHost(Protocol):
    """A page widget that owns a `Codex` frame."""

    codex: Codex


@runtime_checkable
class Compactable(Protocol):
    """A page widget that compacts its chrome on short windows."""

    def set_compact(self, compact: bool) -> None: ...


def codex_of(page: QWidget | None) -> Codex | None:
    """The Codex of `page`, if it is a record page that holds one."""
    return page.codex if isinstance(page, CodexHost) else None


def focus_rail(page: QWidget) -> None:
    """Put the keyboard on `page`'s rail of chapters, if it has one."""
    if (codex := codex_of(page)) is not None:
        codex.rail.setFocus(Qt.FocusReason.OtherFocusReason)


def scroll_area_of(page: QWidget | None) -> QScrollArea | None:
    """The scrolling body of `page` (the page itself, or its active chapter)."""
    if isinstance(page, QScrollArea):
        return page
    codex = codex_of(page)
    current = codex.pages.currentWidget() if codex is not None else None
    if isinstance(current, PinnedPage):
        return current.area
    return current if isinstance(current, QScrollArea) else None


def scrolled(page: QWidget | None) -> int:
    """How far down `page` is scrolled."""
    area = scroll_area_of(page)
    return area.verticalScrollBar().value() if area is not None else 0


def scroll_to(page: QWidget | None, value: int) -> None:
    """Scroll a page drawn just now to `value`, once it is laid out at the size
    it has in its window, as what is pinned over the scroll takes from it."""
    if page is None or (area := scroll_area_of(page)) is None:
        return
    page.show()
    holder = page.parentWidget()
    if holder is not None and (layout := holder.layout()) is not None:
        layout.activate()
    QApplication.sendPostedEvents(area, QEvent.Type.LayoutRequest)
    area.verticalScrollBar().setValue(value)


def chapter_of(page: QWidget | None) -> str | None:
    """The active chapter title of `page`'s Codex, if any."""
    codex = codex_of(page)
    item = codex.rail.currentItem() if codex is not None else None
    return item.text() if item is not None else None


def set_page_compact(page: QWidget | None, compact: bool) -> None:
    """Compact `page`'s header and rail if it supports it, else its Codex."""
    if isinstance(page, Compactable):
        page.set_compact(compact)
    elif (codex := codex_of(page)) is not None:
        codex.set_compact(compact)


def prepare_codex(page: QWidget, chapter: str | None, *, compact: bool) -> None:
    """Choose `chapter` before settling so reopening a record at a later
    chapter does not build its first chapter on the way."""
    codex = codex_of(page)
    if codex is None:
        return
    if chapter is not None:
        codex.open_chapter(chapter)
    codex.settle()
    set_page_compact(page, compact)
