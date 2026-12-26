"""The buttons with something of their own: one that asks a menu, one that
changes the page's record, a die, and the on and off switch.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QAbstractButton, QPushButton, QToolButton, QWidget

from ... import seat
from .. import pictures
from ..cards import edit_button
from ..themes import Palette
from .switches import READ_ONLY_SWITCH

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
