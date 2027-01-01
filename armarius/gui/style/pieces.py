"""The small pieces a page is set with: labels in the book face, chapter
titles, a name with a gilt initial, cards and pills.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, QRectF
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...style.palettes import Palette
from .ornaments import Tailpiece, corner_flourishes
from .paper import lift
from .sheet import card_edge_token, repolish, styled
from .titles import (
    COMPACT_PICTURE,
    INITIAL_SCALE,
    EndLine,
    GiltName,
    NameTitle,
    PaintedInitial,
    chapter_title,
    display_name,
    initial_letter,
)
from .tokens import XS, L, M, S
from .typography import (
    data_font,
    heading,
    heading_ink,
    mix,
    own_sheet,
    serif,
    set_ink,
    text,
    title,
)

if TYPE_CHECKING:
    from .pills import (
        FILTER,
        SETTING,
        STATUS,
        TIER_BADGE,
        TINT,
        SettingValue,
        StatusPill,
        badge,
        light_chip,
        pill,
        status_tint,
        tier_badge,
    )

_PILL_NAMES = frozenset(
    {
        "FILTER",
        "SETTING",
        "STATUS",
        "TIER_BADGE",
        "TINT",
        "SettingValue",
        "StatusPill",
        "badge",
        "light_chip",
        "pill",
        "status_tint",
        "tier_badge",
    }
)


def __getattr__(name: str) -> object:
    if name in _PILL_NAMES:
        # start-up: load pill widgets only when a screen draws pills or chips.
        from . import pills

        return getattr(pills, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "CARDS_ACROSS",
    "COMPACT_PICTURE",
    "FILTER",
    "INITIAL_SCALE",
    "PAGE_MARGIN",
    "SETTING",
    "STATUS",
    "TIER_BADGE",
    "TINT",
    "Card",
    "EndLine",
    "GiltName",
    "NameTitle",
    "PaintedInitial",
    "PinnedPage",
    "SettingValue",
    "StatusPill",
    "badge",
    "card_grid",
    "chapter_title",
    "data_font",
    "display_name",
    "heading",
    "heading_ink",
    "initial_letter",
    "light_chip",
    "mix",
    "own_sheet",
    "pill",
    "scrolling_page",
    "serif",
    "set_ink",
    "status_tint",
    "text",
    "tier_badge",
    "title",
]

#: Cards to a row of a page.
CARDS_ACROSS = 3


class Card(QFrame):
    """A panel lying on the page, with a soft shadow and a flourish in
    each corner; `edge` colours its left border (a Virtue's green)."""

    def __init__(self, p: Palette, *, pad: int = M, edge: str | None = None) -> None:
        super().__init__()
        self.p, self.edge, self.faded = p, edge, False
        styled(self, p, "card")
        self.setProperty("faded", False)
        self.setProperty("clickable", False)
        self.setProperty("edged", edge is not None)
        if edge is not None:
            self.setProperty("edge", card_edge_token(edge, p))
        lift(self, p)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(pad, pad, pad, pad)
        self.column.setSpacing(S)

    def set_edge(self, edge: str) -> None:
        """Colour its left border anew (it was given one when made)."""
        assert self.edge is not None
        self.edge = edge
        self.setProperty("edge", card_edge_token(edge, self.p))
        repolish(self)

    def fade(self) -> None:
        """Show the card, once it has its words, as switched off: flat on the
        page in a broken outline, its words all in one quiet ink that can
        still be read."""
        self.faded = True
        self.setProperty("faded", True)
        self.setProperty("edge", None)
        repolish(self)
        if shadow := self.graphicsEffect():
            shadow.setEnabled(False)
        # start-up: load StatusPill only when fading a card.
        from .pills import StatusPill

        for label in self.findChildren(QLabel):
            if not isinstance(label, StatusPill):
                set_ink(label, self.p["dim"])

    def _paint_flourishes(self, painter: QPainter) -> None:
        frame = QRectF(self.rect()).adjusted(3 if self.edge else 0, 0, 0, 0)
        corner_flourishes(painter, frame, self.p, 8 if self.height() < 80 else 12)

    def _paint_overlay(self, painter: QPainter) -> None:
        pass

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        if not self.faded:
            painter.save()
            self._paint_flourishes(painter)
            painter.restore()
        self._paint_overlay(painter)
        painter.end()


def card_grid(cards: Sequence[QWidget], across: int = CARDS_ACROSS) -> QWidget:
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(M)
    for i, card in enumerate(cards):
        grid.addWidget(card, i // across, i % across)
    for column in range(across):
        grid.setColumnStretch(column, 1)
    return box


#: The room either side of a chapter's parts (scrolling_page).
PAGE_MARGIN = L


def scrolling_page(p: Palette, *widgets: QWidget, fills: bool = False) -> QScrollArea:
    """A chapter: its parts one under another, closed by a tailpiece,
    scrolling; or, where they `fills` it, with nothing under them."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    body = QWidget()
    # Before it is filled: Qt styles all that a widget holds each time it moves.
    area.setWidget(body)
    column = QVBoxLayout(body)
    column.setContentsMargins(PAGE_MARGIN, XS, PAGE_MARGIN, M)
    column.setSpacing(M)
    for widget in widgets:
        column.addWidget(widget)
    if not fills:
        column.addWidget(Tailpiece(p))
        column.addStretch(1)
    return area


class PinnedPage(QWidget):
    """A chapter whose `head` stays in sight over the `area` that scrolls."""

    def __init__(self, head: QWidget, area: QScrollArea) -> None:
        super().__init__()
        self.area = area
        self._over = QVBoxLayout()
        self._over.addWidget(head)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        column.addLayout(self._over)
        column.addWidget(area, 1)
        for part in (area.viewport(), area.verticalScrollBar()):
            part.installEventFilter(self)
        self._line_up()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        kinds = QEvent.Type
        if event.type() in (kinds.Resize, kinds.Show, kinds.Hide):
            self._line_up()
        return super().eventFilter(watched, event)

    def _line_up(self) -> None:
        """End the head where the scrolled part ends, clear of its scroll bar."""
        bar = self.area.width() - self.area.viewport().width()
        self._over.setContentsMargins(PAGE_MARGIN, XS, PAGE_MARGIN + bar, 0)
