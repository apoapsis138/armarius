"""The frame drawn round the selected thing, or round where it would go."""

from __future__ import annotations

import shiboken6
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

#: A blue no theme draws with, so it can't pass for part of the screen.
_INK = "#1f6feb"
_WIDTH = 3


class Outline(QWidget):
    """Laid over a window, round one widget of it; clicks pass through."""

    def __init__(self, window: QWidget, *, dashed: bool = False) -> None:
        super().__init__(window)
        self._window = window
        self.dashed = dashed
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
        line = Qt.PenStyle.DashLine if self.dashed else Qt.PenStyle.SolidLine
        painter.setPen(QPen(QColor(_INK), _WIDTH, line))
        painter.drawRect(self.rect().adjusted(1, 1, -2, -2))


def outlined(
    outline: Outline | None, target: QWidget | None, *, dashed: bool = False
) -> Outline | None:
    """`outline` moved round `target`, or a new one where it is of another
    window; none where there is nothing to go round."""
    if outline is not None and not shiboken6.isValid(outline):
        outline = None
    if outline is not None and (
        target is None or outline.parentWidget() is not target.window()
    ):
        outline.hide()
        outline.setParent(None)
        outline.deleteLater()
        outline = None
    if target is not None:
        outline = outline or Outline(target.window(), dashed=dashed)
        outline.surround(target)
    return outline
