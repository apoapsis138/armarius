"""The present season card at the foot of a page's chapter rail: a flat gilt
card round the present season's medallion and its date.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..records import STAINED_GLASS, MedallionSet, Season
from .medallions import Medallion
from .plain_text import set_plain_tooltip
from .style import gilding, liveries
from .style.ornaments import corner_flourishes
from .style.paper import paper, shade
from .style.pieces import serif, text
from .style.tokens import VALUE, XS, M, S
from .themes import Palette


class SeasonPanel(QWidget):
    """The present season at the foot of the chapter rail, laid flat on a
    gilt leaf as the Inspector is (its paper, gilt frame and fine inner
    rule), with the card's small flourish in each corner: its medallion,
    glowing as the present season does, beside its name and year."""

    #: The medallion's radius, and the corner flourishes' size.
    RADIUS = 12
    FLOURISH = 12
    #: In pixels from the card's edge: its gilt frame; the fine rule
    #: inside that; where the corner flourishes start.
    FRAME_EDGE = 1.5
    FRAME_GAP = 3
    CORNER_INSET = 5.5

    def __init__(
        self,
        season: Season,
        year: int,
        p: Palette,
        *,
        drawn_as: MedallionSet = STAINED_GLASS,
    ) -> None:
        super().__init__()
        self.p = p
        self.season, self.year = season, year
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(f"{self.season} {self.year}")
        box = QVBoxLayout(self)
        box.setSpacing(0)
        box.setContentsMargins(M, S + XS, M, S + XS)
        line = QHBoxLayout()
        line.setSpacing(S)
        line.addStretch(1)
        self.medallion = Medallion(
            self.season, self.year, p, radius=self.RADIUS, now=True, drawn_as=drawn_as
        )
        set_plain_tooltip(self.medallion, "")
        line.addWidget(self.medallion, 0, Qt.AlignmentFlag.AlignVCenter)
        self.date = text(
            f"{self.season} {self.year}", p["heading"], serif(VALUE, caps=True)
        )
        line.addWidget(self.date, 0, Qt.AlignmentFlag.AlignVCenter)
        line.addStretch(1)
        box.addLayout(line)
        for part in (self.medallion, self.date):
            part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def sizeHint(self) -> QSize:
        layout = self.layout()
        return layout.sizeHint() if layout is not None else super().sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        painter.drawTiledPixmap(self.rect(), paper(self.p))
        painter.fillRect(rect, shade(self.p["panel"], 70))
        edge, gap, inset = self.FRAME_EDGE, self.FRAME_GAP, self.CORNER_INSET
        frame = rect.adjusted(edge, edge, -edge, -edge)
        worn = liveries.look(self.p).worn(frame)
        if worn is not None:
            painter.setClipRegion(worn, Qt.ClipOperation.IntersectClip)
        gilding.gilt_frame(painter, frame, self.p, gap=gap)
        corner_flourishes(
            painter,
            rect.adjusted(inset, inset, -inset, -inset),
            self.p,
            self.FLOURISH,
        )
        painter.end()
