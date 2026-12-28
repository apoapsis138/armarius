"""The frame drawn round the selected thing."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

#: A blue no theme draws with, so it can't pass for part of the screen.
_INK = "#1f6feb"
_WIDTH = 3


class Outline(QWidget):
    """Laid over a window, round one widget of it; clicks pass through."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def surround(self, target: QWidget) -> None:
        corner = target.mapTo(self._window, QPoint(0, 0))
        frame = QRect(corner, target.size()).adjusted(-2, -2, 2, 2)
        if frame != self.geometry():
            self.setGeometry(frame)
        self.show()
        self.raise_()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setPen(QPen(QColor(_INK), _WIDTH))
        painter.drawRect(self.rect().adjusted(1, 1, -2, -2))
