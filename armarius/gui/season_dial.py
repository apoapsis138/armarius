"""The season dial shown in the middle of the window once the season has moved
on.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Literal

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import QWidget

from ..calendarium import next_season
from ..records import SEASONS, Season, SeasonYear
from . import motion, season_weather, sounds
from .medallions import ROOM, paint
from .season_turn import SeasonTurn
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
#: The keyboard leaves the dial for these without going to what it covers:
#: another window, or a menu.
_DIAL_STAYS_FOR = (
    Qt.FocusReason.ActiveWindowFocusReason,
    Qt.FocusReason.PopupFocusReason,
)
_EASE = QEasingCurve(QEasingCurve.Type.OutCubic)


def through(step: Step, ms: float) -> float:
    """How far through `step` the dial is at `ms` into its run, easing
    out: 0 before the step, 1 once it is over."""
    part = min(1.0, max(0.0, (ms - STARTS[step]) / LENGTHS[step]))
    return _EASE.valueForProgress(part)


def seasons_from(first: SeasonYear) -> list[SeasonYear]:
    """The four seasons from `first` on, in order."""
    out = [first]
    while len(out) < len(SEASONS):
        out.append(next_season(out[-1]))
    return out


def season_before(now: SeasonYear) -> SeasonYear:
    back, at = divmod(SEASONS.index(now.season) - 1, len(SEASONS))
    return SeasonYear(SEASONS[at], now.year + back)


def wheel_place(index: int, turned: float) -> tuple[float, float]:
    """Where the `index`th season from the old one sits on the wheel once
    it has `turned` (0 to 1) of its quarter: its angle in degrees, 0 at
    the top and clockwise, and how near the top it is (1 there, 0 a
    quarter or more away)."""
    angle = 90.0 * (index - turned)
    near = max(0.0, math.cos(math.radians(angle)))
    return angle, near


class SeasonDial(QWidget):
    """The season's wheel laid over `area` of `host` (its pages), dimming
    them: it turns on from the season before to the present one (or, turning
    `back`, from the season after), then shows the present one large, and
    fades. A click, a key or Reduce motion ends it at once. `done` is called
    once, with the dial, as it goes."""

    WHEEL = 104
    SMALL = 26
    LARGE = 40
    FEATURED = 62

    def __init__(
        self,
        host: QWidget,
        area: QRect,
        turn: SeasonTurn,
        p: Palette,
        done: Callable[[SeasonDial], None],
    ) -> None:
        super().__init__(host)
        self.now, self.p, self._done = turn.now, p, done
        self._medallions = turn.medallions
        self.way = -1 if turn.back else 1
        start = (next_season if turn.back else season_before)(turn.now)
        self.wheel = seasons_from(start)
        self.ms = 0.0
        self.turned = 0.0
        self.revealed = 0.0
        self.shown = 1.0
        self._ended = False
        self.setGeometry(area)
        #: How much of the host's width and height the dial doesn't cover.
        self._left_bare = host.size() - area.size()
        host.installEventFilter(self)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        scale = max(1.0, host.devicePixelRatioF())
        self._small = {
            each.season: self._render(each, self.LARGE, scale, now=False)
            for each in self.wheel
        }
        self._featured = self._render(turn.now, self.FEATURED, scale, now=True)
        dark = QColor(p["surface"]).lightnessF() < 0.5
        on = season_weather.shown()
        self._weather = (
            weather(start.season, dark, scale, on=on),
            weather(turn.now.season, dark, scale, on=on),
        )

    def _render(
        self, each: SeasonYear, radius: float, scale: float, *, now: bool
    ) -> QPixmap:
        side = math.ceil(radius * ROOM)
        art = QPixmap(math.ceil(side * scale), math.ceil(side * scale))
        art.setDevicePixelRatio(scale)
        art.fill(Qt.GlobalColor.transparent)
        g = QPainter(art)
        paint(
            g,
            self._medallions,
            QPointF(side / 2, side / 2),
            radius,
            each.season,
            each.year,
            self.p,
            now=now,
        )
        g.end()
        return art

    def play(self) -> None:
        self.show()
        self.raise_()
        self.setFocus()
        self._walk(0)

    def _walk(self, index: int) -> None:
        if self._ended:
            return
        if index == len(STEPS):
            self.finish()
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
        if self._ended:
            return
        if not motion.moving():
            self.finish()
            return
        self.ms = ms
        self.turned = through("turn", ms)
        self.revealed = through("reveal", ms)
        self.shown = 1.0 - through("fade", ms)
        self.update()

    def finish(self) -> None:
        if self._ended:
            return
        self._ended = True
        self._done(self)
        self.hide()
        self.deleteLater()

    def event(self, event: QEvent) -> bool:
        # Accepted here, a key is no shortcut of the window's, and Tab ends the
        # dial as any other key does.
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        if event.type() == QEvent.Type.KeyPress:
            self.finish()
            return True
        return super().event(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.finish()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        """End when the keyboard goes to something else in the window, such as
        Help, so that no key acts on what the dial covers."""
        if event.reason() not in _DIAL_STAYS_FOR:
            self.finish()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Go on covering the same part of the host as it is resized."""
        if isinstance(event, QResizeEvent) and watched is self.parent():
            self.resize(event.size() - self._left_bare)
        return super().eventFilter(watched, event)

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
            (*wheel_place(i, self.way * self.turned), each.season)
            for i, each in enumerate(self.wheel)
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
            str(self.now),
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
    area: QRect,
    turn: SeasonTurn,
    p: Palette,
    done: Callable[[SeasonDial], None],
) -> SeasonDial | None:
    """Sound the season `turn` came to, and turn the dial to it over `area` of
    `host`. With no motion there is only the sound."""
    sound_the_season(turn.now.season)
    motion.choose_again()
    if not motion.moving():
        return None
    dial = SeasonDial(host, area, turn, p, done)
    dial.play()
    return dial
