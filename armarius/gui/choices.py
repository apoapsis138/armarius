"""Every drop-down drawn as a blank in a manuscript: its choice in italic
on a dotted line, a murex-purple silk bookmark hanging at its right; and
its open list as a slip of paper ruled in ink, a purple margin rule down
its left and the chosen line washed in purple, fading to the right. A
spin box is the same blank, with two small purple steps for its arrows.
The mouse wheel never changes either: it scrolls the page they are on.

The purple is murex, the dye of royal books, and is kept apart from the
rubric's red and the gilt, which stay with headings and selections.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFocusEvent,
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QCompleter,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionSpinBox,
    QStyleOptionViewItem,
    QWidget,
)

from .style.paper import shade
from .style.pieces import serif
from .style.tokens import VALUE
from .themes import HOVER_WASH, Palette, murex

#: A row of an open list, and where its margin rule runs.
ROW_HEIGHT, MARGIN = 28, 18
#: How strongly the chosen line's wash starts.
CHOSEN_WASH = 75
#: Room at a drop-down's right for its bookmark.
RIBBON_ROOM = 26


def side_wash(colour: str, left: float, right: float, alpha: int) -> QLinearGradient:
    gradient = QLinearGradient(left, 0, right, 0)
    gradient.setColorAt(0, shade(colour, alpha))
    gradient.setColorAt(1, shade(colour, 0))
    return gradient


def paint_ribbon(
    painter: QPainter, x: float, top: float, bottom: float, colour: str
) -> None:
    """A silk bookmark 12 wide hanging from `top` to `bottom` at `x`, its
    end cut in a swallowtail, lit down its middle as silk is."""
    path = QPainterPath(QPointF(x, top))
    path.lineTo(x + 12, top)
    path.lineTo(x + 12, bottom)
    path.lineTo(x + 6, bottom - 5)
    path.lineTo(x, bottom)
    path.closeSubpath()
    silk = QLinearGradient(x, 0, x + 12, 0)
    base = QColor(colour)
    silk.setColorAt(0, base.darker(125))
    silk.setColorAt(0.5, base.lighter(115))
    silk.setColorAt(1, base.darker(125))
    painter.fillPath(path, QBrush(silk))


def _lively(widget: QWidget) -> bool:
    return widget.hasFocus() or widget.underMouse()


def paint_blank(painter: QPainter, widget: QWidget, right: float, p: Palette) -> None:
    """The dotted line a blank's words sit on, from `widget`'s left to
    `right`: solid purple while it has focus or the pointer."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    box = QRectF(widget.rect()).adjusted(1, 1, -1, -1)
    lively = _lively(widget)
    line = box.bottom() - 3
    pen = QPen(QColor(murex(p)) if lively else shade(p["label"], 200), 1.2)
    if not lively:
        pen.setStyle(Qt.PenStyle.DotLine)
    painter.setPen(pen)
    painter.drawLine(QPointF(box.left(), line), QPointF(right, line))


class OwnRows(QComboBox):
    """A drop-down whose rows its own delegate draws, in its open list and
    as its choice in the closed blank (the Settings window's themes, each
    with a sample of its page): the blank's line and bookmark stay, the
    list keeps its delegate rather than the ruled slip's."""

    def paint_choice_row(self, painter: QPainter, room: QRectF) -> None:
        """Draw the chosen row in `room`, the blank above its line."""


class BoxedPick(QComboBox):
    """A drop-down in a table's cell, boxed so it is told from the plain words
    beside it, in the ink of the page `p` it is on. It calls `come_to` as the
    keyboard comes to it."""

    def __init__(self, p: Palette, come_to: Callable[[], None]) -> None:
        super().__init__()
        self.p, self._come_to = p, come_to
        self.setFont(serif(VALUE))

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self._come_to()


def paint_boxed(painter: QPainter, widget: BoxedPick) -> None:
    """The box with its choice in it and a small arrow at its right."""
    p = widget.p
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    box = QRectF(widget.rect()).adjusted(0.5, 1.5, -0.5, -1.5)
    painter.setPen(QPen(QColor(murex(p) if _lively(widget) else p["rule-strong"]), 1))
    painter.setBrush(QColor(p["surface"]))
    painter.drawRoundedRect(box, 3, 3)
    ink = QColor(choice_ink(widget, p))
    painter.setFont(serif(VALUE))
    painter.setPen(ink)
    painter.drawText(
        box.adjusted(8, 0, -20, 0),
        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
        widget.currentText(),
    )
    _step(painter, QPointF(box.right() - 11, box.center().y()), up=False, colour=ink)


class PickerButton(QPushButton):
    """A button that opens a form's chooser and wears a dropdown's blank."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("formPicker")
        self.setCursor(Qt.CursorShape.PointingHandCursor)


def choice_ink(widget: QWidget, p: Palette) -> str:
    """The colour a closed drop-down's choice is written in: the faint
    disabled ink while it can't be changed (`dim` is helper text, which
    stays readable), the label's colour on a quiet one at rest, else the
    foreground."""
    if not widget.isEnabled():
        return p["disabled"]
    if widget.objectName() == "quiet" and not _lively(widget):
        return p["label"]
    return p["foreground"]


def paint_choice(
    painter: QPainter, widget: QComboBox | PickerButton, p: Palette
) -> None:
    """A closed drop-down or picker field: its choice on a dotted line (solid
    purple while it has focus or the pointer), its bookmark at its right."""
    box = QRectF(widget.rect()).adjusted(1, 1, -1, -1)
    purple = murex(p)
    paint_blank(painter, widget, box.right() - RIBBON_ROOM, p)
    if isinstance(widget, OwnRows):
        widget.paint_choice_row(painter, box.adjusted(0, 0, -RIBBON_ROOM - 4, -5))
    else:
        font = widget.font()
        painter.setFont(font)
        painter.setPen(QColor(choice_ink(widget, p)))
        room = box.adjusted(5, 0, -RIBBON_ROOM - 4, -5)
        value = widget.currentText() if isinstance(widget, QComboBox) else widget.text()
        words = QFontMetricsF(font).elidedText(
            value, Qt.TextElideMode.ElideRight, room.width()
        )
        painter.drawText(
            room, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, words
        )
    paint_ribbon(painter, box.right() - 17, box.top(), box.bottom() + 1, purple)


def _step(painter: QPainter, centre: QPointF, up: bool, colour: QColor) -> None:
    """A small solid triangle pointing up or down."""
    tip, base = (-3.0, 2.0) if up else (3.0, -2.0)
    path = QPainterPath(QPointF(centre.x() - 4, centre.y() + base))
    path.lineTo(centre.x() + 4, centre.y() + base)
    path.lineTo(centre.x(), centre.y() + tip)
    path.closeSubpath()
    painter.fillPath(path, colour)


def paint_spin(painter: QPainter, spin: QAbstractSpinBox, p: Palette) -> None:
    """A spin box as a blank: the dotted line under its number (which its
    own line edit draws), and its arrows as two small purple steps, faint
    at the end of its range."""
    option = QStyleOptionSpinBox()
    spin.initStyleOption(option)
    style = spin.style()
    complex_ = QStyle.ComplexControl.CC_SpinBox
    up = QRectF(
        style.subControlRect(complex_, option, QStyle.SubControl.SC_SpinBoxUp, spin)
    )
    down = QRectF(
        style.subControlRect(complex_, option, QStyle.SubControl.SC_SpinBoxDown, spin)
    )
    paint_blank(painter, spin, min(up.left(), down.left()) - 4, p)
    enabled = spin.stepEnabled()
    purple = murex(p)
    for rect, flag, pointing_up in (
        (up, QAbstractSpinBox.StepEnabledFlag.StepUpEnabled, True),
        (down, QAbstractSpinBox.StepEnabledFlag.StepDownEnabled, False),
    ):
        on = spin.isEnabled() and bool(enabled & flag)
        colour = QColor(purple) if on else shade(purple, 80)
        _step(painter, rect.center(), pointing_up, colour)


class InkSlipRows(QStyledItemDelegate):
    """Draws an open drop-down's lines: the purple margin rule down each,
    the chosen line washed in purple and the one under the pointer more
    faintly, the words in the book face."""

    def __init__(self, combo: QComboBox, choices: InkedChoices) -> None:
        super().__init__(combo)
        self.combo, self.choices = combo, choices

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        hint = super().sizeHint(option, index)
        return QSize(hint.width() + MARGIN + 16, max(hint.height(), ROW_HEIGHT))

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        p = self.choices.p
        purple = murex(p)
        row = QRectF(option.rect)
        state = option.state
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        margin = row.left() + MARGIN
        chosen = index.row() == self.combo.currentIndex()
        under = bool(
            state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        )
        if chosen or under:
            band = QRectF(margin, row.top(), row.right() - 4 - margin, row.height())
            alpha = CHOSEN_WASH if chosen else HOVER_WASH
            painter.fillRect(band, side_wash(purple, band.left(), band.right(), alpha))
        painter.setPen(QPen(QColor(purple), 0.9))
        painter.drawLine(QPointF(margin, row.top()), QPointF(margin, row.bottom() + 1))
        # Upright, though the closed drop-down's choice is italic.
        font = QFont(option.font)
        font.setItalic(False)
        painter.setFont(font)
        painter.setPen(QColor(p["foreground"]))
        painter.drawText(
            row.adjusted(MARGIN + 10, 0, -6, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            str(index.data() or ""),
        )
        painter.restore()


class InkedChoices(QObject):
    """Draws drop-downs, picker fields and spin boxes as inked blanks and
    rules a drop-down's open list. The style sheet sizes the controls and
    the palette supplies the ink, including after a theme change. It also
    keeps the wheel from any of them, new or old: one that scrolls past must
    not be changed by it, nor take the focus."""

    def __init__(self, p: Palette) -> None:
        super().__init__()
        self.p = p

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(watched, (QComboBox, QAbstractSpinBox)):
            if event.type() == QEvent.Type.Wheel:
                # Not taken by it, so Qt gives it to the page.
                event.ignore()
                return True
            if watched.focusPolicy() == Qt.FocusPolicy.WheelFocus:
                watched.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if isinstance(watched, QComboBox) and not watched.isEditable():
            widget: QWidget = watched
        elif isinstance(watched, (QAbstractSpinBox, PickerButton)):
            widget = watched
        else:
            return False
        kind = event.type()
        if kind == QEvent.Type.Paint:
            painter = QPainter(widget)
            if isinstance(widget, BoxedPick):
                paint_boxed(painter, widget)
            elif isinstance(widget, (QComboBox, PickerButton)):
                paint_choice(painter, widget, self.p)
            else:
                paint_spin(painter, widget, self.p)
            painter.end()
            return True
        if kind == QEvent.Type.Polish and isinstance(widget, QComboBox):
            self.rule(widget)
        elif kind in (
            QEvent.Type.Enter,
            QEvent.Type.Leave,
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            widget.update()
        return False

    def rule(self, combo: QComboBox) -> None:
        """Give `combo`'s open list its ruled lines, once (not a drop-down
        that draws its own rows)."""
        if isinstance(combo, OwnRows):
            combo.view().setMouseTracking(True)
            return
        if not isinstance(combo.itemDelegate(), InkSlipRows):
            combo.setItemDelegate(InkSlipRows(combo, self))
            combo.view().setMouseTracking(True)


_choices: InkedChoices | None = None


def ink_choices(app: QApplication, p: Palette) -> None:
    """Draw drop-downs, picker fields and spin boxes in palette `p`."""
    global _choices
    if _choices is None:
        _choices = InkedChoices(p)
        app.installEventFilter(_choices)
    _choices.p = p
    for widget in app.allWidgets():
        if isinstance(widget, QComboBox) and not widget.isEditable():
            _choices.rule(widget)
            widget.update()
        elif isinstance(widget, (QAbstractSpinBox, PickerButton)):
            widget.update()


class NarrowingPick(QComboBox):
    """A drop-down that narrows as it is typed in: at rest the inked blank,
    and from the first letter typed a line with the choices
    holding those letters listed under it."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("formPick")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key, typed = event.key(), event.text()
        if self.isEditable():
            # Enter and Esc end the search, not the box around it.
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
                self.settle(keep=key != Qt.Key.Key_Escape)
                return
        elif typed.strip() and typed.isprintable():
            held = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
            if not event.modifiers() & held:
                self._search(typed)
                return
        super().keyPressEvent(event)

    def _search(self, typed: str) -> None:
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        # Qt's own, which goes when the line does.
        line, completer = self.lineEdit(), self.completer()
        assert line is not None and completer is not None
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        popup = completer.popup()
        assert popup is not None  # a pop-up completer has one
        popup.setObjectName("formChoices")
        line.clear()
        line.insert(typed)
        # Qt itself holds the row that is clicked.
        completer.activated.connect(
            lambda: QTimer.singleShot(0, self, lambda: self.settle(keep=False))
        )
        # Once the line has finished with its own key or focus event.
        line.editingFinished.connect(lambda: QTimer.singleShot(0, self, self.settle))
        completer.setCompletionPrefix(typed)
        completer.complete()

    def settle(self, *, keep: bool = True) -> bool:
        """Back to a plain drop-down, holding the row marked in the list, else
        the choice typed: the only one of that name, else the only one holding
        those letters, else what it held before. False if that isn't what was
        typed."""
        line = self.lineEdit()
        if line is None:
            return True
        typed = line.text().strip().casefold()
        holding = [
            at
            for at in range(self.count())
            if self.itemData(at) and typed in self.itemText(at).casefold()
        ]
        named = [at for at in holding if self.itemText(at).casefold() == typed]
        before, focused = self.currentIndex(), line.hasFocus()
        found = named or holding
        completer = self.completer()
        if completer is not None and (popup := completer.popup()) is not None:
            marked = popup.currentIndex()
            if marked.isValid():
                found = [self.findData(marked.data(Qt.ItemDataRole.UserRole))]
            popup.hide()
        self.setEditable(False)
        if focused:
            self.setFocus()
        taken = keep and bool(typed) and len(found) == 1
        self.setCurrentIndex(found[0] if taken else before)
        return taken
