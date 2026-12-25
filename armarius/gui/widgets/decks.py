"""Cards in named groups, and a score's pips."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QGridLayout,
    QVBoxLayout,
    QWidget,
)

from ..style.pieces import CARDS_ACROSS, card_grid, chapter_title, serif, text
from ..style.tokens import VALUE, M
from ..themes import Palette
from .layouts import discard

#: A group of a CardDeck: its key, its heading (None: none) and its cards' ids.
DeckGroup = tuple[str, str | None, Sequence[str]]


class CardDeck(QWidget):
    """Cards in grids under headings, drawn again as a filter changes. Each
    card is made once, by `make` from its id, and kept: making cards is
    what costs, and one keystroke in a search may bring back hundreds. A
    group's grid is kept too, so a card that stays in its group is only
    placed again, never moved to another parent (which costs nearly as
    much as making it). Pattern: an object pool of the cards."""

    def __init__(self, make: Callable[[str], QWidget], p: Palette) -> None:
        super().__init__()
        self._make, self._p = make, p
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(M)
        self._cards: dict[str, QWidget] = {}
        self._grids: dict[str, QWidget] = {}

    def draw(self, groups: Sequence[DeckGroup], empty: str = "") -> None:
        """Each group's heading and its cards in order, or `empty` alone
        when there are none. Only the cards and grids left out this time
        are hidden: hiding one that is shown again costs a repaint."""
        placed = {i for _key, _heading, ids in groups for i in ids}
        kept = {key for key, _heading, _ids in groups}
        while self._column.count():
            item = self._column.takeAt(0)
            old = item.widget() if item is not None else None
            if old is not None and old not in self._grids.values():
                discard(old)
        for i, card in self._cards.items():
            if i not in placed:
                card.hide()
        for key, box in self._grids.items():
            if key not in kept:
                box.hide()
            grid = box.layout()
            while grid is not None and grid.count():
                grid.takeAt(0)
        if not groups and empty:
            self._column.addWidget(
                text(empty, self._p["dim"], serif(VALUE, italic=True))
            )
        for key, heading, ids in groups:
            if heading is not None:
                self._column.addWidget(chapter_title(heading, self._p))
            if key not in self._grids:
                self._grids[key] = card_grid([])
            box = self._grids[key]
            grid = box.layout()
            assert isinstance(grid, QGridLayout)
            for n, i in enumerate(ids):
                if i not in self._cards:
                    self._cards[i] = self._make(i)
                card = self._cards[i]
                grid.addWidget(card, n // CARDS_ACROSS, n % CARDS_ACROSS)
                # A new card, or one left out last time; show() on one
                # already shown would still cost.
                if card.isHidden():
                    card.show()
            self._column.addWidget(box)
            if box.isHidden():
                box.show()


class Pips(QWidget):
    """Filled and empty pips, as on a paper sheet."""

    SIZE = 14

    def __init__(self, filled: int, total: int, colour: str) -> None:
        super().__init__()
        self.filled, self.total, self.colour = filled, total, colour
        self.setFixedSize(total * self.SIZE, self.SIZE)
        self.setToolTip(f"{filled} of {total}")

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self.colour), 1.2))
        for i in range(self.total):
            if i < self.filled:
                painter.setBrush(QColor(self.colour))
            else:
                painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(i * self.SIZE + 2, 2, 10, 10))
        painter.end()
