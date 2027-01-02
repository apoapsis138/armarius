"""The switch with a stop for each state something may be in."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Final

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QLabel, QWidget

from ..plain_text import set_plain_tooltip
from ..themes import Palette

#: A read-only switch's tooltip: what it stands at, and who changes it.
READ_ONLY_SWITCH = "{}: only the storyguide changes it."

#: The stops of a switch that is only on or off, and their tones.
ON: Final = "On"
OFF: Final = "Off"
ON_OFF_TONES: Final[Mapping[str, str]] = {OFF: "label", ON: "text-success"}


class StateSwitch(QWidget):
    """A small drawn switch with two stops or more, left to right. With two,
    a click anywhere on it or on the word `beside` it picks the other one; with
    more, or standing at none, a click on a stop picks it. So do the arrow
    keys. Its track takes the tone of the
    stop it stands at; standing at none (`state` not one of `stops`, its
    books in different states) it is an outline with a dot at each stop.
    With no `on_pick` it is read only: drawn as it stands, with no hand or
    Tab stop, and a click on it goes on to the card under it."""

    STOP = 16

    def __init__(
        self,
        stops: Sequence[str],
        state: str,
        tones: Mapping[str, str],
        p: Palette,
        on_pick: Callable[[str], None] | None,
    ) -> None:
        super().__init__()
        self.stops, self.state, self.tones, self.p = list(stops), state, tones, p
        self.on_pick = on_pick
        self.read_only = on_pick is None
        self.setFixedSize(self.STOP * len(self.stops) + 2, 18)
        if self.read_only:
            set_plain_tooltip(self, READ_ONLY_SWITCH.format(state))
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _pick(self, stop: int) -> None:
        stop = max(0, min(stop, len(self.stops) - 1))
        if self.on_pick is not None and self.stops[stop] != self.state:
            self.on_pick(self.stops[stop])

    def beside(self, word: QLabel) -> None:
        """Have a click on `word` flip this switch; nothing unless it has two
        stops and stands at one."""
        if self.read_only or not self._two_way():
            return
        word.setCursor(Qt.CursorShape.PointingHandCursor)
        word.installEventFilter(self)

    def _two_way(self) -> bool:
        return len(self.stops) == 2 and self.state in self.stops

    def _flip(self) -> None:
        self._pick(1 - self.stops.index(self.state))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not (
            self.isEnabled()
            and isinstance(watched, QLabel)
            and isinstance(event, QMouseEvent)
            and event.type()
            in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)
            and event.button() == Qt.MouseButton.LeftButton
        ):
            return False
        event.accept()
        if event.type() == QEvent.Type.MouseButtonRelease and watched.rect().contains(
            event.position().toPoint()
        ):
            self._flip()
        return True

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.read_only or event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self.read_only or event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        event.accept()
        if not self.rect().contains(event.position().toPoint()):
            return
        if self._two_way():
            self._flip()
        else:
            self._pick(int(event.position().x() * len(self.stops) / self.width()))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(Qt.Key(event.key()))
        if self.read_only or step is None:
            super().keyPressEvent(event)
            return
        at = self.stops.index(self.state) if self.state in self.stops else 1
        self._pick(at + step)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(1 if self.isEnabled() else 0.5)
        width = self.width()
        if self.state not in self.stops:
            painter.setPen(QPen(QColor(self.p["label"]), 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(1, 1.5, width - 2, 15), 7.5, 7.5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.p["label"]))
            for stop in range(len(self.stops)):
                painter.drawEllipse(QRectF(7 + self.STOP * stop, 7, 4, 4))
            painter.end()
            return
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.p[self.tones[self.state]]))
        painter.drawRoundedRect(QRectF(0, 1, width, 16), 8, 8)
        painter.setBrush(QColor(self.p["background"]))
        stop = self.stops.index(self.state)
        painter.drawEllipse(QRectF(2 + self.STOP * stop, 3, 12, 12))
        painter.end()
