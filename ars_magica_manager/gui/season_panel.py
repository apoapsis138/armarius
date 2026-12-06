"""Advance Season on the desktop: the panel at the foot of a page's chapter
rail, and the dial shown in the middle of the window once the season has
moved on.

The panel is a flat gilt card, as the inspector is, round the present
season's medallion and its date, and the whole card is the Advance
Season button, so the season can be ended from whichever page is on
show. Creation Worksheets, Fights and Sieges have no rail, and so no
panel.

The dial is four medallions on a wheel. It turns a quarter to bring the
new season to the top, then gives way to the new season's medallion,
large, with its name and year under it, and fades. It moves only while
motion is on (motion.moving); a click or a key ends it at once.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Literal

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from ..models import Saga, Season
from ..models.common import SEASONS
from ..models.seasons import next_season
from . import motion, season_weather, sounds
from .medallions import ROOM, Medallion, paint_season
from .season_weather import sound, weather
from .style import gilding, liveries
from .style.ornaments import corner_flourishes
from .style.paper import paper, shade
from .style.pieces import own_sheet, serif, text
from .style.tokens import HINT, VALUE, XS, M, S
from .themes import Palette


class SeasonPanel(QAbstractButton):
    """The present season at the foot of the chapter rail, laid flat on a
    gilt leaf as the inspector is (its paper, gilt frame and fine inner
    rule), with the card's small flourish in each corner: its medallion,
    glowing as the present season does, beside its name and year, and the
    words Advance Season under them. The whole card is the button: a
    click, Space or Enter advances the season (after asking first); under
    the mouse or with the focus its inner rule lights in the mark. It
    looks the same on every page and at every height of the window."""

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
        saga: Saga,
        p: Palette,
        advance: Callable[[], None],
    ) -> None:
        super().__init__()
        self.p = p
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.season, self.year = saga.current_season, saga.current_year
        self.setAccessibleName("Advance Season")
        self.setToolTip(
            f"Advance Season: end {self.season} {self.year} and move the saga on"
        )
        box = QVBoxLayout(self)
        box.setSpacing(0)
        box.setContentsMargins(M, S + XS, M, S + XS)
        line = QHBoxLayout()
        line.setSpacing(S)
        line.addStretch(1)
        self.medallion = Medallion(
            saga, self.season, self.year, p, radius=self.RADIUS, now=True
        )
        # The card's own tooltip and click, not the medallion's.
        self.medallion.setToolTip("")
        line.addWidget(self.medallion, 0, Qt.AlignmentFlag.AlignVCenter)
        self.date = text(
            f"{self.season} {self.year}", p["heading"], serif(VALUE, caps=True)
        )
        line.addWidget(self.date, 0, Qt.AlignmentFlag.AlignVCenter)
        line.addStretch(1)
        box.addLayout(line)
        self.words = text("Advance Season", p["label"], serif(HINT, italic=True))
        self.words.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.words)
        for part in (self.medallion, self.date, self.words):
            part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clicked.connect(advance)

    def sizeHint(self) -> QSize:
        layout = self.layout()
        return layout.sizeHint() if layout is not None else super().sizeHint()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        painter.drawTiledPixmap(self.rect(), paper(self.p))
        painter.fillRect(rect, shade(self.p["panel"], 70))
        if self.isDown():
            painter.fillRect(rect, shade(self.p["shadow"], 30))
        edge, gap, inset = self.FRAME_EDGE, self.FRAME_GAP, self.CORNER_INSET
        frame = rect.adjusted(edge, edge, -edge, -edge)
        # A House whose frames are scraped wears the card's too, as it
        # does the inspector's (gilding.gilt_leaf).
        worn = liveries.look(self.p).worn(frame)
        if worn is not None:
            painter.setClipRegion(worn, Qt.ClipOperation.IntersectClip)
        gilding.gilt_frame(painter, frame, self.p, gap=gap)
        if self.underMouse() or self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(self.p["mark"]), 1))
            painter.drawRect(frame.adjusted(gap, gap, -gap, -gap))
        corner_flourishes(
            painter,
            rect.adjusted(inset, inset, -inset, -inset),
            self.p,
            self.FLOURISH,
        )
        painter.end()

    def event(self, e: QEvent) -> bool:
        handled = super().event(e)
        if e.type() in (
            QEvent.Type.HoverEnter,
            QEvent.Type.HoverLeave,
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            # The words take the heading's red while the card is lit.
            lit = e.type() in (QEvent.Type.HoverEnter, QEvent.Type.FocusIn) or (
                self.hasFocus() or self.underMouse()
            )
            colour = self.p["heading"] if lit else self.p["label"]
            self.words.setStyleSheet(
                own_sheet(f"color:{colour}; background:transparent")
            )
            self.update()
        return handled


# -- the dial --

#: The dial's steps in the order it walks them, each with how long it
#: takes in milliseconds: the old season alone, the wheel's quarter turn,
#: the pause on the new season, the change to its large medallion, the
#: pause on that, and the fade.
Step = Literal["still", "turn", "settle", "reveal", "hold", "fade"]
STEPS: tuple[tuple[Step, int], ...] = (
    ("still", 500),
    ("turn", 1400),
    ("settle", 350),
    ("reveal", 650),
    ("hold", 1400),
    ("fade", 450),
)
#: The whole run, and how long each step takes and when it starts, in
#: milliseconds.
RUN = sum(ms for _step, ms in STEPS)
LENGTHS: dict[Step, int] = dict(STEPS)
STARTS: dict[Step, int] = {
    step: sum(ms for _earlier, ms in STEPS[:index])
    for index, (step, _ms) in enumerate(STEPS)
}
_EASE = QEasingCurve(QEasingCurve.Type.OutCubic)


def through(step: Step, ms: float) -> float:
    """How far through `step` the dial is at `ms` into its run, easing
    out: 0 before the step, 1 once it is over."""
    part = min(1.0, max(0.0, (ms - STARTS[step]) / LENGTHS[step]))
    return _EASE.valueForProgress(part)


def seasons_from(season: Season, year: int) -> list[tuple[Season, int]]:
    """The four seasons from (season, year) on, in order."""
    out: list[tuple[Season, int]] = [(season, year)]
    while len(out) < len(SEASONS):
        out.append(next_season(*out[-1]))
    return out


def season_before(season: Season, year: int) -> tuple[Season, int]:
    """The season before (season, year): the one just ended."""
    index = SEASONS.index(season)
    if index == 0:
        return SEASONS[-1], year - 1
    return SEASONS[index - 1], year


def wheel_place(index: int, turned: float) -> tuple[float, float]:
    """Where the `index`th season from the old one sits on the wheel once
    it has `turned` (0 to 1) of its quarter: its angle in degrees, 0 at
    the top and clockwise, and how near the top it is (1 there, 0 a
    quarter or more away)."""
    angle = 90.0 * (index - turned)
    near = max(0.0, math.cos(math.radians(angle)))
    return angle, near


class SeasonDial(QWidget):
    """The season's wheel laid over `host` (the window's pages), dimming
    them: it turns on from `saga`'s previous season to its present one
    (or, turning `back` after Undo Season, from the season undone), then
    shows the present one large, and fades. `done` is called once it has
    gone, or at once when motion is off (no dial is shown then).

    The leaf carries the weather of the season the wheel turns from, then
    the present season's, which takes over as the wheel turns."""

    #: The wheel's radius, and its medallions' at the side and at the top.
    WHEEL = 104
    SMALL = 26
    LARGE = 40
    #: The present season's medallion once the wheel gives way to it.
    FEATURED = 62

    def __init__(
        self,
        host: QWidget,
        saga: Saga,
        p: Palette,
        done: Callable[[], None],
        back: bool = False,
    ) -> None:
        super().__init__(host)
        self.saga, self.p, self._done = saga, p, done
        self.season, self.year = saga.current_season, saga.current_year
        # The wheel starts on the season it turns from, and a quarter turn
        # on (anticlockwise) or back (clockwise) brings the present one up.
        self.way = -1 if back else 1
        start = (next_season if back else season_before)(self.season, self.year)
        self.wheel = seasons_from(*start)
        self.ms = 0.0
        self.turned = 0.0
        self.revealed = 0.0
        self.shown = 1.0
        self._ended = False
        self.setGeometry(host.rect())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        scale = max(1.0, host.devicePixelRatioF())
        self._small = {
            season: self._render(season, year, self.LARGE, scale, now=False)
            for season, year in self.wheel
        }
        self._featured = self._render(
            self.season, self.year, self.FEATURED, scale, now=True
        )
        # The weather of the season the wheel turns from, then the present
        # one's; none with the Season weather setting off.
        dark = QColor(p["surface"]).lightnessF() < 0.5
        on = season_weather.shown()
        self._weather = (
            weather(self.wheel[0][0], dark, scale, on=on),
            weather(self.season, dark, scale, on=on),
        )

    def _render(
        self, season: Season, year: int, radius: float, scale: float, *, now: bool
    ) -> QPixmap:
        """A season's medallion drawn once, to be scaled as the wheel turns."""
        side = math.ceil(radius * ROOM)
        art = QPixmap(math.ceil(side * scale), math.ceil(side * scale))
        art.setDevicePixelRatio(scale)
        art.fill(Qt.GlobalColor.transparent)
        g = QPainter(art)
        paint_season(
            g,
            self.saga,
            QPointF(side / 2, side / 2),
            radius,
            season,
            year,
            self.p,
            now=now,
        )
        g.end()
        return art

    def play(self) -> None:
        """Show the dial and turn it, with the present season's sound from
        its first frame (left to run on to its own fade if the dial is
        ended early); with no motion, `done` at once."""
        if not motion.moving():
            self._finish()
            return
        self.show()
        self.raise_()
        self.setFocus()
        sound_the_season(self.saga.current_season)
        self._walk(0)

    def _walk(self, index: int) -> None:
        """Walk the `index`th of STEPS, then the next; after the last, go."""
        if self._ended:
            return
        if index == len(STEPS):
            self._finish()
            return
        step, ms = STEPS[index]
        start = STARTS[step]
        motion.tween(
            self,
            self.draw_at,
            ms,
            name=step,
            start=start,
            end=start + ms,
            done=lambda: self._walk(index + 1),
            steady=True,
        )

    def draw_at(self, ms: float) -> None:
        """Draw the dial as it is `ms` into its run."""
        self.ms = ms
        self.turned = through("turn", ms)
        self.revealed = through("reveal", ms)
        self.shown = 1.0 - through("fade", ms)
        self.update()

    def _finish(self) -> None:
        """Gone, once: tell the window."""
        if self._ended:
            return
        self._ended = True
        self.hide()
        self.deleteLater()
        self._done()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._finish()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        self._finish()

    # -- drawing --

    def card(self) -> QRectF:
        """The gilt leaf the dial sits on, in the middle of the window."""
        width = min(440.0, self.width() - 32.0)
        height = min(470.0, self.height() - 32.0)
        centre = QRectF(self.rect()).center()
        return QRectF(centre.x() - width / 2, centre.y() - height / 2, width, height)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self.shown)
        painter.fillRect(self.rect(), shade(self.p["shadow"], 110))
        card = self.card()
        # The old weather gives way to the new as the wheel turns; the
        # leaf is seen through both (summer's shimmer ripples it).
        old, new = self._weather
        name = self._name_box(card)
        old_part, new_part = 1 - self.turned, self.turned

        def paint_leaf(g: QPainter) -> None:
            g.setOpacity(self.shown)
            gilding.gilt_leaf(g, card, self.p)
            old.paint(g, card, self.ms, old_part, name, self.revealed)
            new.paint(g, card, self.ms, new_part, name, self.revealed)
            centre = QPointF(card.center().x(), card.top() + card.height() * 0.45)
            g.setOpacity(self.shown * (1 - self.revealed))
            self._paint_wheel(g, centre)
            g.setOpacity(self.shown * self.revealed)
            self._paint_featured(g, centre, card)

        def through_new(g: QPainter) -> None:
            new.through(g, card, self.ms, new_part, name, self.revealed, paint_leaf)

        old.through(painter, card, self.ms, old_part, name, self.revealed, through_new)
        painter.end()

    def places(self) -> list[tuple[float, float, Season]]:
        """Where each season on the wheel is now: its angle (0 at the top,
        clockwise), how near the top it is (wheel_place), and the season."""
        return [
            (*wheel_place(i, self.way * self.turned), season)
            for i, (season, _year) in enumerate(self.wheel)
        ]

    def _paint_wheel(self, painter: QPainter, centre: QPointF) -> None:
        gilt = QColor(self.p["accent"])
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(gilt, 1.2))
        painter.drawEllipse(centre, self.WHEEL, self.WHEEL)
        faint = QColor(gilt)
        faint.setAlpha(110)
        painter.setPen(QPen(faint, 0.6))
        painter.drawEllipse(centre, self.WHEEL - 6, self.WHEEL - 6)
        # A notch at the top, where the season in focus comes to rest.
        top = QPointF(centre.x(), centre.y() - self.WHEEL - self.LARGE * 1.25)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gilt)
        painter.drawPolygon(
            [top + QPointF(-7, -6), top + QPointF(7, -6), top + QPointF(0, 5)]
        )
        # The farther medallions first, so the one at the top lies over them.
        for angle, near, season in sorted(self.places(), key=lambda at: at[1]):
            radius = self.SMALL + (self.LARGE - self.SMALL) * near
            spot = centre + QPointF(
                self.WHEEL * math.sin(math.radians(angle)),
                -self.WHEEL * math.cos(math.radians(angle)),
            )
            art = self._small[season]
            side = radius * ROOM
            painter.save()
            painter.setOpacity(painter.opacity() * (0.55 + 0.45 * near))
            painter.drawPixmap(
                QRectF(spot.x() - side / 2, spot.y() - side / 2, side, side),
                art,
                QRectF(art.rect()),
            )
            painter.restore()

    def _paint_featured(self, painter: QPainter, centre: QPointF, card: QRectF) -> None:
        if self.revealed <= 0:
            return
        grow = 0.85 + 0.15 * self.revealed
        side = self.FEATURED * ROOM * grow
        art = self._featured
        painter.drawPixmap(
            QRectF(centre.x() - side / 2, centre.y() - side / 2, side, side),
            art,
            QRectF(art.rect()),
        )
        box = self._name_box(card)
        painter.setPen(QColor(self.p["heading"]))
        painter.setFont(serif(24, bold=True, caps=True))
        painter.drawText(
            QRectF(box.left(), box.top(), box.width(), 40),
            Qt.AlignmentFlag.AlignCenter,
            f"{self.season} {self.year}",
        )
        painter.setPen(QColor(self.p["label"]))
        painter.setFont(serif(12.5, italic=True))
        painter.drawText(
            QRectF(box.left(), box.top() + 38, box.width(), 26),
            Qt.AlignmentFlag.AlignCenter,
            "The season turns",
        )

    @staticmethod
    def _name_box(card: QRectF) -> QRectF:
        """Where the new season's name and its line are written."""
        return QRectF(card.left(), card.bottom() - 96, card.width(), 64)


def sound_the_season(season: Season) -> None:
    """Play `season`'s own sound as the season turns to it (in silence
    for a season whose weather has none)."""
    cue = sound(season)
    if cue is not None:
        sounds.play(cue)


def turn_the_dial(
    host: QWidget,
    saga: Saga,
    p: Palette,
    done: Callable[[], None],
    back: bool = False,
) -> SeasonDial:
    """Lay the season's dial over `host` and play it; `done` once it has
    gone (at once with no motion). `back`: turning back, after Undo
    Season."""
    dial = SeasonDial(host, saga, p, done, back)
    dial.play()
    return dial
