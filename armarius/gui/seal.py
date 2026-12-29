"""The seal on a record's page that says whether the players know of it."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractButton

from .pictures import draw_eye
from .plain_text import set_plain_tooltip
from .themes import Palette

#: The seal's size, in pixels.
SEAL = 34


class Seal(QAbstractButton):
    """An eye in a ring, struck through and filled in the primary ink while the
    record is hidden from the players, a plain eye in the label ink once it is
    known. Its words are its tooltip; a click runs `act` (Reveal or Hide)."""

    def __init__(self, known: bool, p: Palette, act: Callable[[], object]) -> None:
        super().__init__()
        self.known, self.p = known, p
        self.setFixedSize(QSize(SEAL + 4, SEAL + 4))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName("Known" if known else "Hidden")
        set_plain_tooltip(
            self,
            "Known to the players. Click to hide it from them"
            if known
            else "Hidden from the players. Click to reveal it to them",
        )
        self.clicked.connect(lambda _checked=False: act())

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        hidden = not self.known
        ink = QColor(
            self.p["primary" if hidden else "heading" if self.underMouse() else "label"]
        )
        centre = QPointF(self.width() / 2, self.height() / 2)
        fill = QColor(ink)
        fill.setAlpha(40 if hidden else 15)
        painter.setPen(QPen(ink, 1.5))
        painter.setBrush(fill)
        painter.drawEllipse(centre, SEAL / 2, SEAL / 2)
        painter.translate(centre.x() - 10, centre.y() - 10)
        pen = draw_eye(painter, ink)
        if hidden:
            pen.setWidthF(2.0)
            painter.setPen(pen)
            painter.drawLine(QPointF(3, 17), QPointF(17, 3))
        painter.end()
