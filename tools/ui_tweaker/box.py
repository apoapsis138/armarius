"""A placeholder: a box that stands on a screen for something not built yet."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from armarius.gui.style import tokens
from armarius.gui.style.pieces import serif
from armarius.gui.themes import Palette

type Size = Literal["field", "button", "card"]
type Dimension = Literal["width", "height"]

SIZES: dict[Size, tuple[int, int]] = {
    "field": (200, 44),
    "button": (96, 28),
    "card": (320, 120),
}
#: In pixels, what one press of plus or minus adds or takes.
STEPS: dict[Dimension, int] = {"width": 24, "height": 8}
_UNLABELLED = "Placeholder"
_HATCH_ALPHA = 70


@dataclass(frozen=True, slots=True)
class Shape:
    """What a box is, as the panel shows it."""

    width: int
    height: int
    words: str


class Box(QWidget):
    """Hatched, with a dashed border, so it can't pass for part of the app."""

    def __init__(self, number: int, size: Size, p: Palette) -> None:
        super().__init__()
        #: Which box it is: it is made anew each time the changes go on.
        self.number = number
        self.words = ""
        self._p = p
        self.setFixedSize(*SIZES[size])

    @property
    def shape(self) -> Shape:
        return Shape(self.minimumWidth(), self.minimumHeight(), self.words)

    def set_words(self, words: str) -> None:
        self.words = words
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        ink, hatch = QColor(self._p["dim"]), QColor(self._p["dim"])
        hatch.setAlpha(_HATCH_ALPHA)
        frame = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.fillRect(frame, QBrush(hatch, Qt.BrushStyle.BDiagPattern))
        painter.setPen(QPen(ink, 1.5, Qt.PenStyle.DashLine))
        painter.drawRect(frame)
        labelled = bool(self.words.strip())
        painter.setFont(serif(tokens.LABEL, italic=not labelled))
        metrics = painter.fontMetrics()
        room = self.width() - 2 * tokens.S
        words = metrics.elidedText(
            self.words if labelled else _UNLABELLED, Qt.TextElideMode.ElideRight, room
        )
        plate = QRect(0, 0, metrics.horizontalAdvance(words) + tokens.S, 0)
        plate.setHeight(min(metrics.height(), self.height() - tokens.XS))
        plate.moveCenter(self.rect().center())
        painter.fillRect(plate, QColor(self._p["background"]))
        painter.setPen(QColor(self._p["foreground"]))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, words)
