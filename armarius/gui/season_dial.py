"""The season dial shown in the middle of the window once the season has moved
on.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Literal

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QWidget

from ..models import Saga, Season
from ..models.common import SEASONS
from ..models.seasons import next_season
from . import motion, season_weather, sounds
from .medallions import ROOM, paint_season
from .season_weather import sound, weather
from .style import gilding
from .style.paper import shade
from .style.pieces import serif
from .themes import Palette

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
        return "Winter", year - 1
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
    gone, or at once when motion is off (no dial is shown then)."""

    WHEEL = 104
    SMALL = 26
    LARGE = 40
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
        dark = QColor(p["surface"]).lightnessF() < 0.5
        on = season_weather.shown()
        self._weather = (
            weather(self.wheel[0][0], dark, scale, on=on),
            weather(self.season, dark, scale, on=on),
        )

    def _render(
        self, season: Season, year: int, radius: float, scale: float, *, now: bool
    ) -> QPixmap:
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
        if not motion.moving():
            self._finish()
            return
        self.show()
        self.raise_()
        self.setFocus()
        sound_the_season(self.saga.current_season)
        self._walk(0)

    def _walk(self, index: int) -> None:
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
        self.ms = ms
        self.turned = through("turn", ms)
        self.revealed = through("reveal", ms)
        self.shown = 1.0 - through("fade", ms)
        self.update()

    def _finish(self) -> None:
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

    def card(self) -> QRectF:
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
        top = QPointF(centre.x(), centre.y() - self.WHEEL - self.LARGE * 1.25)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gilt)
        painter.drawPolygon(
            [top + QPointF(-7, -6), top + QPointF(7, -6), top + QPointF(0, 5)]
        )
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
        return QRectF(card.left(), card.bottom() - 96, card.width(), 64)


def sound_the_season(season: Season) -> None:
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
    dial = SeasonDial(host, saga, p, done, back)
    dial.play()
    return dial
