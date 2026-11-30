"""The focus ring: a 2 px outline in the theme's heading ink round the
control the keyboard is on (a button, chip, drop-down, card, or a list's
current row, as the rail's chapter), drawn over it, so no control's own
style sheet has to know of it.

It shows once a key has been pressed and goes when the mouse is, as a
browser's focus-visible: a click leaves no ring behind. Typed fields keep
their own accent border (style/sheet.py) instead of a ring."""

from __future__ import annotations

import shiboken6
from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QFocusEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

from ...style.palettes import Palette

#: The ring's width, and how round its corners are, in pixels.
WIDTH, ROUNDING = 2, 4

#: Fields typed into, which show focus with their own border.
_TYPED = (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)


def rings(widget: QWidget) -> bool:
    """Whether `widget` wears the ring when it has the keyboard's focus."""
    if isinstance(widget, _TYPED):
        return False
    return not (isinstance(widget, QComboBox) and widget.isEditable())


class Ring(QWidget):
    """The ring over `target`: a child of it (of a list's viewport), so it
    moves, scrolls and clips with it, and lets the mouse through."""

    def __init__(self, target: QWidget, colour: QColor) -> None:
        view = target if isinstance(target, QAbstractItemView) else None
        host = view.viewport() if view is not None else target
        super().__init__(host)
        self.target, self.colour = target, colour
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(host.rect())
        host.installEventFilter(self)
        if view is not None:
            # A list's ring follows its current row as it moves or scrolls.
            chosen = view.selectionModel()
            if chosen is not None:
                chosen.currentChanged.connect(self.update)
            view.verticalScrollBar().valueChanged.connect(self.update)
            view.horizontalScrollBar().valueChanged.connect(self.update)
        self.show()
        self.raise_()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize and isinstance(watched, QWidget):
            self.setGeometry(watched.rect())
        return False

    def area(self) -> QRectF:
        """What the ring goes round: the whole control, or a list's
        current row (all of it, where the list chooses whole rows)."""
        view = self.target
        if not isinstance(view, QAbstractItemView):
            return QRectF(self.rect())
        index = view.currentIndex()
        if not index.isValid():
            return QRectF(self.rect())
        row = view.visualRect(index)
        if view.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows:
            row.setLeft(0)
            row.setRight(self.width() - 1)
        return QRectF(row)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.colour, WIDTH))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        inset = WIDTH / 2
        rect = self.area().adjusted(inset, inset, -inset, -inset)
        painter.drawRoundedRect(rect, ROUNDING, ROUNDING)
        painter.end()


class FocusRings(QObject):
    """Watches the application for where the focus goes, and whether the
    keyboard or the mouse was used last, and keeps one Ring on the
    focused control while the keyboard is in use."""

    def __init__(self, p: Palette) -> None:
        super().__init__()
        self.p = p
        #: Whether a key was pressed since the mouse last was.
        self.keyboard = False
        self.ring: Ring | None = None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        kind = event.type()
        if kind == QEvent.Type.KeyPress:
            if not self.keyboard:
                self.keyboard = True
                self.place()
        elif kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            # Another filter may take the press; the release still says
            # the mouse is in use.
            if self.keyboard:
                self.keyboard = False
                self.drop()
        elif kind in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            # Qt has already moved the focus when it sends either; a click
            # moving it means the mouse is in use, whoever saw the press.
            if (
                isinstance(event, QFocusEvent)
                and event.reason() == Qt.FocusReason.MouseFocusReason
            ):
                self.keyboard = False
            self.place()
        return False

    def place(self) -> None:
        """Put the ring on the control with the focus now, if it wears one
        and the keyboard is in use; else take it away."""
        focus = QApplication.focusWidget()
        ring = self.ring
        live = ring is not None and shiboken6.isValid(ring)
        if live and ring is not None and ring.target is focus and self.keyboard:
            return
        self.drop()
        if focus is None or not self.keyboard or not rings(focus):
            return
        self.ring = Ring(focus, QColor(self.p["heading"]))

    def drop(self) -> None:
        ring, self.ring = self.ring, None
        if ring is not None and shiboken6.isValid(ring):
            ring.hide()
            ring.deleteLater()

    def repaint_in(self, p: Palette) -> None:
        """Draw the ring in palette `p` from now on."""
        self.p = p
        ring = self.ring
        if ring is not None and shiboken6.isValid(ring):
            ring.colour = QColor(p["heading"])
            ring.update()


_rings: FocusRings | None = None


def ring_application(app: QApplication, p: Palette) -> None:
    """Ring the keyboard's focus in every window of `app`, in palette `p`."""
    global _rings
    if _rings is None:
        _rings = FocusRings(p)
        app.installEventFilter(_rings)
    _rings.repaint_in(p)
