"""The small pieces a page is set with: labels in the book face, chapter
titles, a name with a gilt initial, cards and pills.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QEvent, QObject, QRectF
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import QFrame, QGridLayout, QScrollArea, QVBoxLayout, QWidget

from ...style import palettes as pal
from ...style.palettes import Palette
from .ornaments import Tailpiece, corner_flourishes
from .paper import lift, translucent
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
    text,
    title,
)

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
        self.p, self.edge = p, edge
        self.setObjectName("card")
        left = f"border-left:4px solid {edge};" if edge else ""
        self.setStyleSheet(
            f"QFrame#card {{ background:{translucent(p['surface'], pal.CARD_OPACITY)};"
            f" border:1px solid {translucent(p['rule'], 150)}; border-radius:6px;"
            f" {left} }}"
            " QFrame#card QWidget { background:transparent; }"
        )
        lift(self, p)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(pad, pad, pad, pad)
        self.column.setSpacing(S)

    def set_edge(self, edge: str) -> None:
        """Colour its left border anew (it was given one when made)."""
        assert self.edge is not None
        self.setStyleSheet(self.styleSheet().replace(self.edge, edge))
        self.edge = edge

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        frame = QRectF(self.rect()).adjusted(3 if self.edge else 0, 0, 0, 0)
        corner_flourishes(
            QPainter(self), frame, self.p, 8 if self.height() < 80 else 12
        )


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


def scrolling_page(p: Palette, *widgets: QWidget) -> QScrollArea:
    """A chapter: its parts one under another, closed by a tailpiece,
    scrolling."""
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
