"""The buttons with something of their own: one that asks a menu, one that
changes the page's record, a die, and the two switches.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractButton, QPushButton, QToolButton, QWidget

from ... import seat
from .. import pictures
from ..cards import edit_button
from ..themes import Palette

#: A roll die's side and its icon's, in pixels (roll_die).
DIE_SIDE, DIE_ICON = 22, 16


def roll_die(p: Palette, on_click: Callable[[], None], parent: QWidget) -> QToolButton:
    """A small flat d10 that rolls (Roll from the sheet), drawn on the row
    or card it rolls for: named "Roll", reached by Tab, hidden until
    shown."""
    die = QToolButton(parent)
    die.setIcon(pictures.icon("d10", p["label"], DIE_ICON))
    die.setIconSize(QSize(DIE_ICON, DIE_ICON))
    die.setAutoRaise(True)
    die.setFixedSize(DIE_SIDE, DIE_SIDE)
    die.setToolTip("Roll")
    die.setAccessibleName("Roll")
    die.setCursor(Qt.CursorShape.PointingHandCursor)
    die.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    die.clicked.connect(lambda _checked=False: on_click())
    die.hide()
    return die


#: The property a button that asks a menu carries: the menu's anchor
#: (commands.Choose.anchor), which forms.menu_drop.anchor_button finds it by.
ANCHOR = "menu-anchor"


def set_anchor[ButtonT: QAbstractButton](button: ButtonT, anchor: str) -> ButtonT:
    """Mark `button` as the one the menu with this `anchor` drops from
    ("": none); the button."""
    if anchor:
        button.setProperty(ANCHOR, anchor)
    return button


def changing_button(
    words: str, p: Palette, on_click: Callable[[], None], concept: str = "edit"
) -> QPushButton:
    """An edit_button that changes the record its page is of: not shown
    where whoever sits here may not change that record (seat.read_only)."""
    button = edit_button(words, p, on_click, concept)
    if seat.read_only():
        button.hide()
    return button


#: A read-only switch's tooltip: what it stands at, and who changes it.
READ_ONLY_SWITCH = "{}: only the storyguide changes it."


class ToggleSwitch(QAbstractButton):
    """A small drawn switch, on or off: a tradition offered or not. Greyed
    out while disabled. With no `on_click` it is read only, for a seat that
    may not change it: drawn as it stands, not greyed out, with no hand or
    Tab stop, and a click on it goes on to the card under it."""

    def __init__(
        self, on: bool, p: Palette, on_click: Callable[[], None] | None
    ) -> None:
        super().__init__()
        self.p = p
        self.read_only = on_click is None
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(34, 18)
        if on_click is None:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setToolTip(READ_ONLY_SWITCH.format("On" if on else "Off"))
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda _checked=False: on_click())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.read_only:
            event.ignore()  # on to the card under it
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self.read_only:
            event.ignore()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QColor(self.p["text-success" if self.isChecked() else "dim"])
        if not self.isEnabled():
            track.setAlpha(90)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0, 1, 34, 16), 8, 8)
        painter.setBrush(QColor(self.p["background"]))
        painter.drawEllipse(QRectF(20 if self.isChecked() else 2, 3, 12, 12))


class StateSwitch(QWidget):
    """The ToggleSwitch with more than two stops, left to right: a click on
    a stop picks it, as do the arrow keys. Its track takes the tone of the
    stop it stands at; standing at none (`state` not one of `stops`, its
    books in different states) it is an outline with a dot at each stop.
    With no `on_pick` it is read only, as a ToggleSwitch is."""

    STOP = 16

    def __init__(
        self,
        stops: Sequence[str],
        state: str,
        tones: dict[str, str],
        p: Palette,
        on_pick: Callable[[str], None] | None,
    ) -> None:
        super().__init__()
        self.stops, self.state, self.tones, self.p = list(stops), state, tones, p
        self.on_pick = on_pick
        self.read_only = on_pick is None
        self.setFixedSize(self.STOP * len(self.stops) + 2, 18)
        if self.read_only:
            self.setToolTip(READ_ONLY_SWITCH.format(state))
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _pick(self, stop: int) -> None:
        stop = max(0, min(stop, len(self.stops) - 1))
        if self.on_pick is not None and self.stops[stop] != self.state:
            self.on_pick(self.stops[stop])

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
        if self.rect().contains(event.position().toPoint()):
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
        width = self.width()
        if self.state not in self.stops:
            painter.setPen(QPen(QColor(self.p["label"]), 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(1, 1.5, width - 2, 15), 7.5, 7.5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.p["label"]))
            for stop in range(len(self.stops)):
                painter.drawEllipse(QRectF(7 + self.STOP * stop, 7, 4, 4))
            return
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.p[self.tones[self.state]]))
        painter.drawRoundedRect(QRectF(0, 1, width, 16), 8, 8)
        painter.setBrush(QColor(self.p["background"]))
        stop = self.stops.index(self.state)
        painter.drawEllipse(QRectF(2 + self.STOP * stop, 3, 12, 12))
