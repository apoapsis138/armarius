"""The Saga date at the foot of a page's chapter rail: a gilt strip with the
day, and under it the present season's card, which ends the season when pressed.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .. import artwork
from ..port import Act, PageView
from . import pictures
from .cards import CARD_KEYS, card_clicked, card_key
from .medallions import Medallion
from .places import at
from .plain_text import plain_label, set_plain_tooltip
from .style import focus_ring, gilding, liveries
from .style.ornaments import corner_flourishes
from .style.paper import paper, shade
from .style.pieces import serif, text
from .style.tokens import HINT, VALUE, XS, M, S
from .themes import Palette


class GiltPanel(QWidget):
    """Anything laid flat on a gilt leaf as the Inspector is: its paper, gilt
    frame and fine inner rule, with a flourish `flourish` long in each corner,
    or none for 0."""

    #: In pixels from the panel's edge: its gilt frame; the fine rule
    #: inside that; where the corner flourishes start.
    FRAME_EDGE = 1.5
    FRAME_GAP = 3
    CORNER_INSET = 5.5

    def __init__(
        self,
        p: Palette,
        *,
        flourish: float = 0,
        parent: QWidget | None = None,
        flags: Qt.WindowType = Qt.WindowType.Widget,
    ) -> None:
        super().__init__(parent, flags)
        self.p, self.flourish = p, flourish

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
        if self.flourish:
            inside = rect.adjusted(inset, inset, -inset, -inset)
            corner_flourishes(painter, inside, self.p, self.flourish)
        painter.end()


class _DateStrip(GiltPanel):
    """The day, and the button that brings on the night or the morning."""

    BUTTON = 24

    def __init__(self, view: PageView, p: Palette, ask: Callable[[Act], object]):
        super().__init__(p)
        panel = view.panel
        row = QHBoxLayout(self)
        row.setContentsMargins(M, S, S, S)
        row.setSpacing(S)
        sky = plain_label()
        sky.setPixmap(
            pictures.pixmap(artwork.icon(_sky(panel.night)), p["mark"], 16, 2.0)
        )
        sky.setAccessibleName("Night" if panel.night else "Day")
        row.addWidget(sky)
        self.date = text(panel.date, p["foreground"], serif(VALUE))
        row.addWidget(self.date, 1)
        if (turn := panel.turn) is not None:
            button = QPushButton()
            button.setIcon(pictures.icon(_sky(not panel.night), p["label"], 14))
            button.setObjectName("edit")
            button.setFixedSize(self.BUTTON, self.BUTTON)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(turn.label)
            set_plain_tooltip(button, turn.label)
            button.clicked.connect(partial(_press, ask, turn))
            row.addWidget(at(button, "season panel", "turn"))


class _SeasonCard(GiltPanel):
    """The present season's medallion, glowing as it does, beside its name and
    year: the whole card does `act`, if its viewer may end the season."""

    #: The medallion's radius.
    RADIUS = 12
    PRESS_KEYS = CARD_KEYS

    def __init__(self, view: PageView, p: Palette, ask: Callable[[Act], object]):
        super().__init__(p, flourish=12)
        self.act, self.ask = view.panel.advance_season, ask
        season = f"{view.season} {view.year}"
        box = QVBoxLayout(self)
        box.setSpacing(0)
        box.setContentsMargins(M, S + XS, M, S + XS)
        line = QHBoxLayout()
        line.setSpacing(S)
        line.addStretch(1)
        self.medallion = Medallion(
            view.season,
            view.year,
            p,
            radius=self.RADIUS,
            now=True,
            drawn_as=view.medallions,
        )
        set_plain_tooltip(self.medallion, "")
        line.addWidget(self.medallion, 0, Qt.AlignmentFlag.AlignVCenter)
        date = text(season, p["heading"], serif(VALUE, caps=True))
        line.addWidget(date, 0, Qt.AlignmentFlag.AlignVCenter)
        line.addStretch(1)
        box.addLayout(line)
        parts: list[QWidget] = [self.medallion, date]
        self.setAccessibleName(season)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if self.act is not None:
            does = text(self.act.label, p["label"], serif(HINT, italic=True))
            box.addWidget(does, 0, Qt.AlignmentFlag.AlignHCenter)
            parts.append(does)
            self.setAccessibleName(f"{season}. {self.act.label}")
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setProperty(focus_ring.OUTSIDE, True)
            at(self, "season panel", "season")
        for part in parts:
            part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def _press(self) -> None:
        if self.act is not None:
            self.ask(self.act)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        card_clicked(event, self._press)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not card_key(self, event, self._press):
            super().keyPressEvent(event)


class SeasonPanel(QWidget):
    """The date's strip over the season's card. `ask` has an act of either
    done."""

    def __init__(
        self, view: PageView, p: Palette, ask: Callable[[Act], object]
    ) -> None:
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        self.strip, self.card = _DateStrip(view, p, ask), _SeasonCard(view, p, ask)
        column.addWidget(self.strip)
        column.addWidget(self.card)
        self.medallion = self.card.medallion

    def sizeHint(self) -> QSize:
        layout = self.layout()
        return layout.sizeHint() if layout is not None else super().sizeHint()


def _sky(night: bool) -> artwork.Concept:
    return "moon" if night else "sun"


def _press(ask: Callable[[Act], object], act: Act, _checked: bool = False) -> None:
    ask(act)
