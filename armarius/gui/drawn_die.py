"""The ten-sided die as the desktop draws it: the Chronicle pane's dice
(chronicle_pane) and the Roll form's Stress tile (form_tiles) are one
widget, so the form and the pane show the same die."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QWidget

from .. import artwork
from ..style import fonts
from . import pictures


def number_font(size: float, *, bold: bool = True) -> QFont:
    """Numbers are set in the system's UI face (the desktop's type rules)."""
    font = QFont(fonts.UI)
    font.setPointSizeF(size)
    font.setBold(bold)
    return font


#: The kite face turned to the viewer, on d10.svg's 256 square
#: (tools/draw_d10.py): top, left, lower point, right.
KITE = ((128, 22), (72, 140), (128, 176), (184, 140))


class Die(QWidget):
    """One ten-sided die (assets/drawn/d10.svg) with its face written on
    the kite turned to the viewer. A `marked` die (a zero: the botch check
    or a botch) has its kite filled solid and its face knocked out in
    `paper`; a `doubled` die (a 1 that exploded) has a second rim drawn
    just inside its kite. Each shows by its shape, not by colour alone. A
    die with no `face` (the Roll form's Stress tile) is drawn blank."""

    def __init__(
        self,
        face: int | None,
        colour: str,
        side: int,
        kind: str,
        *,
        marked: bool = False,
        doubled: bool = False,
        paper: str,
    ) -> None:
        super().__init__()
        self.face, self.colour = face, colour
        self.marked, self.doubled, self.paper = marked, doubled, paper
        self.setObjectName(kind)
        self.setFixedSize(side, side)
        self.setToolTip("" if face is None else f"{face}")
        self._picture: QPixmap = pictures.pixmap(
            artwork.icon("d10"), colour, side, self.devicePixelRatioF() or 2.0
        )

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = self.width()
        painter.drawPixmap(0, 0, side, side, self._picture)
        if self.marked:
            kite = QPolygonF([QPointF(x * side / 256, y * side / 256) for x, y in KITE])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.colour))
            painter.drawPolygon(kite)
        if self.doubled:
            # A second rim, the kite drawn again a little inside the first.
            cx, cy = 128, 108
            inner = QPolygonF(
                [
                    QPointF(
                        (cx + (x - cx) * 0.72) * side / 256,
                        (cy + (y - cy) * 0.72) * side / 256,
                    )
                    for x, y in KITE
                ]
            )
            painter.setPen(QPen(QColor(self.colour), max(1.2, side / 30)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(inner)
        face = self.face
        if face is not None:
            painter.setPen(QColor(self.paper if self.marked else self.colour))
            painter.setFont(number_font(side * (0.15 if face >= 10 else 0.2)))
            # The kite face sits a little above the die's middle.
            painter.drawText(
                QRectF(0, side * 0.32, side, side * 0.34),
                Qt.AlignmentFlag.AlignCenter,
                str(face),
            )
        painter.end()
