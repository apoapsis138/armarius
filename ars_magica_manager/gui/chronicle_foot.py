"""The Chronicle pane's foot, in two rows. On top, "As" and Speaking as
(who this person's Messages are spoken as, table_rules.speaking_as),
stretched to show whole names, and the die: a split button whose face
makes a Free roll and whose arrow opens the line's menu (Link a record…,
the storyguide's Roll Request…). Below, who the line will reach, the
Chronicle line across the whole pane, and under it why a line was refused
or the commands that fit what is typed.

The foot only holds and draws these; the pane wires them to the
Chronicle. Pattern: Composite, a widget of two rows in the pane's tree.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QRect, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeyEvent, QPainter, QPaintEvent, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QSizePolicy,
    QStyle,
    QStyleOptionToolButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..forms import free_roll
from . import pictures
from .style.pieces import own_sheet
from .style.tokens import HINT, LABEL, XS
from .themes import Palette
from .widgets import serif, text

#: What the die's menu items do, to find each by.
LINK_RECORD, ROLL_REQUEST = "link_record", "roll_request"
#: The die icon's side, in pixels.
ICON = 18
#: The width of the die's arrow, in pixels.
ARROW = 14


class ChronicleLine(QPlainTextEdit):
    """The Chronicle line: Enter sends it (`sent`), Shift+Enter breaks it,
    Up on an empty line brings back the last line sent, Esc clears it, Tab
    writes out a command's name (`complete`: the line completed, or None)
    and otherwise moves on. It grows with what is typed, to a few lines."""

    sent = Signal()
    #: The most lines it grows to before it scrolls.
    MOST_LINES = 4

    def __init__(self, complete: Callable[[str], str | None]) -> None:
        super().__init__()
        self.complete = complete
        self.setObjectName("chronicle-line")
        self.setAccessibleName("Chronicle line")
        self.setPlaceholderText("Say something, or type / for commands")
        self.setToolTip("Say something to the Table, or type / for the commands")
        self.setTabChangesFocus(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        #: The lines sent from here, oldest first (in memory only).
        self.history: list[str] = []
        self.document().contentsChanged.connect(self._fit)
        self._fit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if shift:
                self.insertPlainText("\n")
            else:
                self.sent.emit()
            return
        if key == Qt.Key.Key_Up and not self.toPlainText() and self.history:
            self.setPlainText(self.history[-1])
            self.moveCursor(QTextCursor.MoveOperation.End)
            return
        if key == Qt.Key.Key_Escape:
            self.clear()
            return
        super().keyPressEvent(event)

    def focusNextPrevChild(self, forward: bool) -> bool:
        """Tab writes out the one command that fits what is typed; with
        none, it moves on as Tab does."""
        completed = self.complete(self.toPlainText()) if forward else None
        if completed is None:
            return super().focusNextPrevChild(forward)
        self.setPlainText(completed)
        self.moveCursor(QTextCursor.MoveOperation.End)
        return True

    def event(self, event: QEvent) -> bool:
        """Fit again once the style sheet's border, padding or font land."""
        done = super().event(event)
        if event.type() in (
            QEvent.Type.Polish,
            QEvent.Type.StyleChange,
            QEvent.Type.FontChange,
            QEvent.Type.Resize,  # its lines wrap afresh at a new width
        ):
            self._fit()
        return done

    def _fit(self) -> None:
        """As tall as its lines, from one to MOST_LINES, with the border and
        padding round them (contentsMargins)."""
        typed = round(self.document().size().height())
        lines = max(1, min(self.MOST_LINES, typed))
        # A scroll bar only once there is more than fits.
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
            if typed > self.MOST_LINES
            else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        margin = round(self.document().documentMargin())
        around = self.contentsMargins()
        height = (
            lines * self.fontMetrics().lineSpacing()
            + 2 * margin
            + around.top()
            + around.bottom()
        )
        self.setFixedHeight(height)


class DieButton(QToolButton):
    """The die: its face makes a Free roll, its arrow (a ▾ drawn in `ink`,
    in place of the style's own) opens the line's menu, as Alt+Down or the
    menu key do from the keyboard."""

    def __init__(self, menu: QMenu) -> None:
        super().__init__()
        #: The theme colour the ▾ is drawn in (set by ChronicleFoot.draw_die).
        self.ink = ""
        self.setObjectName("line-roll")
        self.setAccessibleName("Roll")
        self.setAutoRaise(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMenu(menu)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.setIconSize(QSize(ICON, ICON))
        # Scoped by name: own_sheet's wrapper would swallow these rules.
        self.setStyleSheet(
            f"QToolButton#line-roll {{ padding-right: {ARROW}px; }}"
            f" QToolButton#line-roll::menu-button {{ width: {ARROW}px; border: none; }}"
            " QToolButton#line-roll::menu-arrow { image: none; }"
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        if event.key() == Qt.Key.Key_Menu or (alt and event.key() == Qt.Key.Key_Down):
            self.showMenu()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        arrow = self.style().subControlRect(
            QStyle.ComplexControl.CC_ToolButton,
            option,
            QStyle.SubControl.SC_ToolButtonMenu,
            self,
        )
        painter = QPainter(self)
        painter.setPen(QColor(self.ink))
        painter.drawText(QRect(arrow), Qt.AlignmentFlag.AlignCenter, "▾")
        painter.end()


class ChronicleFoot(QWidget):
    """The pane's foot: As, Speaking as and the die; then who the line
    reaches, the line, and why it was refused or the commands that fit."""

    def __init__(self, p: Palette, complete: Callable[[str], str | None]) -> None:
        super().__init__()
        self.p = p
        self.setStyleSheet(own_sheet("background:transparent"))
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        row = QHBoxLayout()
        row.setSpacing(XS)
        self.speaking_as = QComboBox()
        self.speaking_as.setAccessibleName("Speaking as")
        self.speaking_as.setToolTip(
            "Speaking as: who your Messages are spoken as; Yourself is out of character"
        )
        self.speaking_as.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.speaking_as.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.as_label = QLabel("&As")
        self.as_label.setObjectName("speaking-as-label")
        self.as_label.setFont(serif(LABEL, caps=True))
        self.as_label.setBuddy(self.speaking_as)
        row.addWidget(self.as_label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.speaking_as, 1)
        self.menu = QMenu(self)
        #: The die's menu items, by what they do (LINK_RECORD...).
        self.actions_by_key: dict[str, QAction] = {}
        for key, words in (
            (LINK_RECORD, "Link a record…"),
            (ROLL_REQUEST, "Roll Request…"),
        ):
            # Owned by the foot, so it lives as long as the foot does.
            action = QAction(words, self)
            self.menu.addAction(action)
            self.actions_by_key[key] = action
        self.die = DieButton(self.menu)
        row.addWidget(self.die, 0, Qt.AlignmentFlag.AlignVCenter)
        column.addLayout(row)
        self.to_label = text("", p["label"], serif(HINT, italic=True), wrap=True)
        self.to_label.setObjectName("line-to")
        self.to_label.setTextFormat(Qt.TextFormat.PlainText)
        column.addWidget(self.to_label)
        self.line = ChronicleLine(complete)
        column.addWidget(self.line)
        self.line_error = text("", p["text-error"], serif(HINT), wrap=True)
        self.line_error.setObjectName("line-error")
        self.line_error.setTextFormat(Qt.TextFormat.PlainText)
        self.line_error.setVisible(False)
        column.addWidget(self.line_error)
        self.command_list = text("", p["label"], serif(HINT), wrap=True)
        self.command_list.setObjectName("command-list")
        self.command_list.setVisible(False)
        column.addWidget(self.command_list)
        # Reading order, said outright: Speaking as, the die, the line.
        QWidget.setTabOrder(self.speaking_as, self.die)
        QWidget.setTabOrder(self.die, self.line)
        #: Whether whoever sits here may roll: the die is drawn dim if not.
        self.may_roll = True
        self.set_palette(p)

    def set_palette(self, p: Palette) -> None:
        """Draw the foot in a new theme."""
        self.p = p
        for label, ink in (
            (self.as_label, p["label"]),
            (self.to_label, p["label"]),
            (self.command_list, p["label"]),
            (self.line_error, p["text-error"]),
        ):
            label.setStyleSheet(own_sheet(f"color:{ink}; background:transparent"))
        self.draw_die()

    def icon_ink(self) -> str:
        """The colour the die is drawn in: dim while you may not roll."""
        return self.p["label"] if self.may_roll else self.p["dim"]

    def draw_die(self) -> None:
        """Draw the die in its ink, and its ▾ always in full ink, since its
        menu works whether or not you may roll."""
        self.die.ink = self.p["label"]
        self.die.setIcon(pictures.icon("d10", self.icon_ink(), ICON))
        self.die.update()

    def set_may_roll(self, may: bool) -> None:
        """Draw the die for whether whoever sits here may roll, with why
        not on its tooltip. It stays enabled, so its menu still opens."""
        self.may_roll = may
        self.die.setToolTip("Roll (Free roll)" if may else free_roll.NO_ROLL)
        self.draw_die()
