"""The focus ring: a 2 px outline in the theme's heading ink round the
control the keyboard is on (a button, chip, drop-down, card, or a list's
current row, as the rail's chapter), drawn over it, so no control's own
style sheet has to know of it. A card's is drawn a little outside its
edge, so a chosen card shows its outline and the ring together.

It shows once a key has been pressed and goes when the mouse is, as a
browser's focus-visible: a click leaves no ring behind. Typed fields keep
their own accent border (style/sheet.py) instead of a ring."""

from __future__ import annotations

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFocusEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QTextEdit,
    QWidget,
)

from ...style.palettes import Palette

#: The ring's width, and how round its corners are, in pixels.
WIDTH, ROUNDING = 2, 4
#: How far outside a card's edge its ring is drawn, in pixels, so the
#: chosen card's outline (drawn just inside its edge) shows with it.
OUTSET = 3
#: The property a widget sets True to wear its ring outside its edge: a
#: card (cards.ClickableCard, cards.NewCard).
OUTSIDE = "ringOutside"

#: Fields typed into, which show focus with their own border.
_TYPED = (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)


def rings(widget: QWidget) -> bool:
    """Whether `widget` wears the ring when it has the keyboard's focus."""
    if isinstance(widget, _TYPED):
        return False
    return not (isinstance(widget, QComboBox) and widget.isEditable())


def _page_of(target: QWidget) -> QWidget:
    """What a card's ring is drawn on: the page the card lies on (a scroll
    box's contents, else its window), so no box round the card cuts the
    ring off."""
    page = target
    while not page.isWindow():
        parent = page.parentWidget()
        if parent is None:
            break
        box = parent.parentWidget()
        if isinstance(box, QScrollArea) and box.widget() is page:
            break
        page = parent
    return page


class Ring(QWidget):
    """The ring over `target`: a child of it (of a list's viewport), so it
    moves, scrolls and clips with it, and lets the mouse through. A card's
    ring (OUTSIDE) is a child of the page the card lies on instead, drawn
    OUTSET outside the card's edge, following the card as it moves."""

    def __init__(self, target: QWidget, colour: QColor) -> None:
        view = target if isinstance(target, QAbstractItemView) else None
        self.outside = view is None and bool(target.property(OUTSIDE))
        if view is not None:
            host = view.viewport()
        elif self.outside:
            host = _page_of(target)
        else:
            host = target
        super().__init__(host)
        self.target, self.colour = target, colour
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(host.rect())
        host.installEventFilter(self)
        if self.outside:
            # The card, and every box between it and the page, moving or
            # resizing moves the ring; the card going goes with it.
            widget: QWidget | None = target
            while widget is not None and widget is not host:
                widget.installEventFilter(self)
                widget = widget.parentWidget()
            target.destroyed.connect(self.deleteLater)
        if view is not None:
            # A list's ring follows its current row as it moves or scrolls.
            chosen = view.selectionModel()
            # Qt answers None here, though its stubs say otherwise.
            if chosen is not None:  # pyright: ignore[reportUnnecessaryComparison]
                chosen.currentChanged.connect(self.update)
            view.verticalScrollBar().valueChanged.connect(self.update)
            view.horizontalScrollBar().valueChanged.connect(self.update)
        self.show()
        self.raise_()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        kind = event.type()
        if watched is self.parentWidget():
            if kind == QEvent.Type.Resize and isinstance(watched, QWidget):
                self.setGeometry(watched.rect())
        elif kind in (QEvent.Type.Move, QEvent.Type.Resize):
            self.update()
        elif kind in (QEvent.Type.Show, QEvent.Type.Hide):
            # The boxes round a card outlast it, and may hide before its ring goes.
            on = shiboken6.isValid(self.target) and self.target.isVisible()
            self.setVisible(on)
        return False

    def area(self) -> QRectF:
        """What the ring goes round: the whole control, a card with OUTSET
        to spare, or a list's current row (all of it, where the list
        chooses whole rows)."""
        view = self.target
        if self.outside:
            host = self.parentWidget()
            assert host is not None
            edge = OUTSET + WIDTH
            card = QRect(view.mapTo(host, QPoint(0, 0)), view.size())
            return QRectF(card.adjusted(-edge, -edge, edge, edge))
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
        rounding = ROUNDING + OUTSET if self.outside else ROUNDING
        painter.drawRoundedRect(rect, rounding, rounding)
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
                self.mouse_in_use()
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

    def mouse_in_use(self) -> None:
        """The mouse is in use now: no ring until a key is pressed."""
        self.keyboard = False
        self.drop()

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


def forget_keyboard() -> None:
    """Take the ring away and wait for a key again, as if the mouse had
    just been used; the watcher lasts as long as the application does."""
    if _rings is not None:
        _rings.mouse_in_use()
