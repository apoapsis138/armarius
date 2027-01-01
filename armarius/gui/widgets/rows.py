"""How a table's and a list's rows are drawn: their height, the lines ruled
between them, their titles and the experience bar.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

from PySide6.QtCore import (
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from .. import motion
from ..style import gilding
from ..style.paper import shade
from ..style.pieces import serif
from ..style.tokens import HINT, VALUE
from ..themes import HOVER_WASH, WASH, Palette

#: The item-data role holding an experience bar's (fraction, text).
XP_BAR = Qt.ItemDataRole.UserRole + 1


#: Where an experience bar that moved since it was last drawn grows from
#: (XpBarDelegate.at of the way to its new length).
XP_FROM = Qt.ItemDataRole.UserRole + 2


#: A table row's height, in pixels.
ROW_HEIGHT = 30


#: Marks a table's total row (Table.footed), for RuledRows to rule it off.
FOOT_ROLE = Qt.ItemDataRole.UserRole + 7


#: The item-data role holding the words a cell ends in that are drawn in italic.
ENDS_APART = Qt.ItemDataRole.UserRole + 8


class TallRows(QStyledItemDelegate):
    """Draws cells as usual in rows `height` tall (ROW_HEIGHT unless the
    table's icons need more)."""

    def __init__(self, height: int = ROW_HEIGHT) -> None:
        super().__init__()
        self.height = height

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        size = super().sizeHint(option, index)
        size.setHeight(max(size.height(), self.height))
        return size


class XpBarDelegate(TallRows):
    """Draws a cell's XP_BAR data, (fraction, text), as a scribe would: a
    line inked in the mark colour along a dotted rule as far as the
    experience reaches, ending in a rubric lozenge, with the words in
    italic after it."""

    def __init__(self, p: Palette, height: int = ROW_HEIGHT) -> None:
        super().__init__(height)
        self.p = p
        #: How far a bar with an XP_FROM has grown to its new length.
        self.at = 1.0

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        bar = index.data(XP_BAR)
        if bar is None:
            super().paint(painter, option, index)
            return
        fraction, words = bar
        grown_from = index.data(XP_FROM)
        if isinstance(grown_from, float):
            fraction = grown_from + (fraction - grown_from) * self.at
        p = self.p
        cell = QRectF(option.rect).adjusted(8, 0, -8, 0)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(serif(HINT, italic=True))
        room = painter.fontMetrics().horizontalAdvance(words) + 12
        y = cell.center().y()
        start, stop = cell.left(), max(cell.left(), cell.right() - room)
        painter.setPen(QPen(QColor(p["rule"]), 1, Qt.PenStyle.DotLine))
        painter.drawLine(QPointF(start, y), QPointF(stop, y))
        reach = start + (stop - start) * min(max(fraction, 0.0), 1.0)
        if reach > start:
            ink = QPen(QColor(p["mark"]), 2.6)
            ink.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(ink)
            painter.drawLine(QPointF(start, y), QPointF(reach, y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["heading"]))
        lozenge = QPainterPath(QPointF(reach, y - 3.2))
        lozenge.lineTo(reach + 3.2, y)
        lozenge.lineTo(reach, y + 3.2)
        lozenge.lineTo(reach - 3.2, y)
        lozenge.closeSubpath()
        painter.drawPath(lozenge)
        painter.setPen(QColor(p["label"]))
        painter.drawText(
            QRectF(cell.right() - room + 8, cell.top(), room, cell.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            words,
        )
        painter.restore()


class Spread(QObject):
    """How far the gold wash has spread across a table's newly chosen row
    (0 to 1, from the left), its leaf showing once the wash is most of the
    way. Other chosen rows are washed in full."""

    #: How far the wash spreads before the leaf begins to show.
    LEAF = 0.6

    def __init__(self, view: QAbstractItemView) -> None:
        super().__init__(view)
        self.view = view
        self.chosen = QPersistentModelIndex()
        self.at = 1.0

    def reach(self, index: QModelIndex | QPersistentModelIndex) -> float:
        current = self.view.currentIndex()
        if index.row() != current.row() or index.parent() != current.parent():
            return 1.0
        chosen = QPersistentModelIndex(current.siblingAtColumn(0))
        if chosen != self.chosen:
            self.chosen = chosen
            motion.tween(self, self._spread, motion.QUICK, name="spread")
        return self.at

    def _spread(self, value: float) -> None:
        self.at = value
        self.view.viewport().update()


def _text_inset(option: QStyleOptionViewItem) -> int:
    """How much of a cell's width its style keeps clear of the words, which
    Qt's own width for a cell leaves out."""
    view = option.widget
    if not isinstance(view, QAbstractItemView):
        return 0
    cell = QStyleOptionViewItem()
    cell.initFrom(view)
    cell.rect = QRect(0, 0, 200, ROW_HEIGHT)
    part = QStyle.SubElement.SE_ItemViewItemText
    return cell.rect.width() - view.style().subElementRect(part, cell, view).width()


class _EndsApartRows(QStyledItemDelegate):
    """Draws a cell as Qt does, but what it ENDS_APART in, if anything, in
    italic."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        ending = str(index.data(ENDS_APART) or "")
        view = option.widget
        if not ending or not isinstance(view, QAbstractItemView):
            super().paint(painter, option, index)
            return
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        before = cell.text.removesuffix(ending)
        font = QFont(cell.font)
        font.setItalic(True)
        style, part = view.style(), QStyle.SubElement.SE_ItemViewItemText
        room = style.subElementRect(part, cell, view)
        # Qt keeps this much clear at each side inside that, too.
        clear = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin) + 1
        start = clear + QFontMetrics(cell.font).horizontalAdvance(before)
        painter.save()
        painter.setPen(cell.palette.color(QPalette.ColorRole.Text))
        for words, its, left in ((before, cell.font, clear), (ending, font, start)):
            painter.setFont(its)
            rect = room.adjusted(left, 0, -clear, 0)
            painter.drawText(
                rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                QFontMetrics(its).elidedText(
                    words, Qt.TextElideMode.ElideRight, max(rect.width(), 0)
                ),
            )
        painter.restore()


class RuledRows(QStyledItemDelegate):
    """A table's own delegate (`inner`) with the table ruled as a ledger:
    a hairline under every row and a gilt double rule under a heading,
    the chosen row in a gold wash fading to the right with a leaf in the
    margin before it, and no fill of the platform's own. With a `margin`
    (a table chosen by the row), the first column keeps room for the
    leaf. It belongs to `view`, and goes when the view does."""

    #: The first column's margin, which the chosen row's leaf sits in.
    MARGIN = 14

    def __init__(
        self,
        inner: QStyledItemDelegate,
        p: Palette,
        view: QAbstractItemView,
        *,
        margin: bool = True,
        spread: Spread | None = None,
    ) -> None:
        super().__init__(view)
        if type(inner) is QStyledItemDelegate:
            # Qt's own default, which the view owns and deletes with
            # itself: one of ours instead, which goes with this one, so no
            # wrapper outlives it for a later view to be handed back.
            inner = _EndsApartRows(self)
        self.inner, self.p, self.spread = inner, p, spread
        self.margin = self.MARGIN if margin else 0

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        size = self.inner.sizeHint(option, index)
        if isinstance(self.inner, _EndsApartRows):
            size.setWidth(size.width() + _text_inset(option))
        if index.column() == 0:
            size.setWidth(size.width() + self.margin)
        return size

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        p, rect = self.p, QRectF(option.rect)
        state = option.state
        chosen = bool(state & QStyle.StateFlag.State_Selected)
        under = bool(state & QStyle.StateFlag.State_MouseOver)
        heading = not index.flags() & Qt.ItemFlag.ItemIsSelectable
        view = option.widget
        width = view.viewport().width() if isinstance(view, QAbstractItemView) else 0
        reach = 1.0
        if chosen and not heading and self.spread is not None:
            reach = self.spread.reach(index)
        if (chosen or under) and not heading:
            alpha = WASH if chosen else HOVER_WASH
            washed = rect.intersected(
                QRectF(0, rect.top(), max(width, 1) * reach, rect.height())
            )
            painter.fillRect(washed, gilding.wash(p, 0, max(width, 1), alpha))
        plain = QStyleOptionViewItem(option)
        plain.state &= ~(
            QStyle.StateFlag.State_Selected
            | QStyle.StateFlag.State_HasFocus
            | QStyle.StateFlag.State_MouseOver
        )
        if index.column() == 0 and not heading:
            plain.rect = option.rect.adjusted(self.margin, 0, 0, 0)
        self.inner.paint(painter, plain, index)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        leaf = (reach - Spread.LEAF) / (1 - Spread.LEAF)
        if chosen and self.margin and index.column() == 0 and not heading and leaf > 0:
            painter.setOpacity(leaf)
            gilding.margin_leaf(
                painter, rect.left() + 7, rect.center().y(), p["heading"]
            )
            painter.setOpacity(1.0)
        if index.data(FOOT_ROLE):
            # A total: a double rule above it, as a ledger closes a column.
            painter.setPen(QPen(QColor(p["accent"]), 0.9))
            for top in (rect.top() + 0.5, rect.top() + 3.5):
                painter.drawLine(
                    QPointF(rect.left(), top), QPointF(rect.right() + 1, top)
                )
        y = rect.bottom() + 0.5
        painter.setPen(QPen(shade(p["rule"], 170), 0.8))
        painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right() + 1, y))
        if heading:
            painter.setPen(QPen(shade(p["accent"], 200), 0.8))
            painter.drawLine(
                QPointF(rect.left(), y - 2.5), QPointF(rect.right() + 1, y - 2.5)
            )
        painter.restore()


class TitledRows(QStyledItemDelegate):
    """A list's rows as a ledger's two columns: what comes before a row's
    first ": " in rubric, the rest ruled up beside it in ink. A list whose
    rows aren't all written so shows them whole. Wrap in RuledRows."""

    SEPARATOR = ": "
    #: The gap between the two columns, the height added to a row, and the
    #: space left at each side of one.
    GAP, AIR, SIDE = 14, 8, 2

    def __init__(self, view: QAbstractItemView, p: Palette) -> None:
        super().__init__(view)
        self.p = p
        #: Where the second column starts: 0 while the rows have no titles.
        self.column = 0

    def measure(self, rows: list[str]) -> None:
        """Set the second column from `rows`, as they are about to show."""
        self.column = 0
        if rows and all(self.SEPARATOR in row for row in rows):
            metrics = QFontMetrics(serif(VALUE, bold=True))
            self.column = self.GAP + max(
                metrics.horizontalAdvance(row.partition(self.SEPARATOR)[0])
                for row in rows
            )

    #: How a row's words are set: from the top, wrapping to the list's width.
    FLAGS = int(
        Qt.AlignmentFlag.AlignLeft
        | Qt.AlignmentFlag.AlignTop
        | Qt.TextFlag.TextWordWrap
    )

    def column_for(self, width: int) -> int:
        """Where the second column starts in a list `width` wide: 0, each row
        whole, where the titles would take more than half of it."""
        return self.column if self.column <= width // 2 else 0

    def _flags(self, words: str, room: int) -> int:
        """FLAGS, breaking inside words too where one is wider than `room`."""
        metrics = QFontMetrics(serif(VALUE))
        if any(metrics.horizontalAdvance(word) > room for word in words.split()):
            return self.FLAGS | int(Qt.TextFlag.TextWrapAnywhere)
        return self.FLAGS

    def sizeHint(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        size = super().sizeHint(option, index)
        metrics = QFontMetrics(serif(VALUE))
        view = self.parent()
        # A list not yet on screen has no width to wrap to.
        if not isinstance(view, QAbstractItemView) or not view.isVisible():
            return QSize(size.width(), metrics.height() + self.AIR)
        width = view.viewport().width()
        words = str(index.data())
        room = width - 2 * self.SIDE
        if column := self.column_for(width):
            words = words.partition(self.SEPARATOR)[2]
            room -= column
        room = max(1, room)
        wrapped = metrics.boundingRect(
            QRect(0, 0, room, 100_000), self._flags(words, room), words
        )
        return QSize(width, max(metrics.height(), wrapped.height()) + self.AIR)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        words = str(index.data())
        rect = option.rect.adjusted(self.SIDE, self.AIR // 2, -self.SIDE, 0)
        column = self.column_for(option.rect.width())
        painter.save()
        painter.setFont(serif(VALUE))
        painter.setPen(QColor(self.p["foreground"]))
        if column:
            title, _, rest = words.partition(self.SEPARATOR)
            beside = rect.adjusted(column, 0, 0, 0)
            painter.drawText(beside, self._flags(rest, beside.width()), rest)
            painter.setFont(serif(VALUE, bold=True))
            painter.setPen(QColor(self.p["heading"]))
            words = title
        painter.drawText(rect, self._flags(words, rect.width()), words)
        painter.restore()


#: Attribute storing a widget's Find row chooser directly on the widget, so
#: closures over the widget leave no global reference behind when it closes.
_ROW_CHOOSER = "_armarius_row_chooser"

RowChooser = tuple[str, Callable[[str], QWidget | None]]


def offer_rows[W: QWidget](
    widget: W, listed: str, choose: Callable[[str], QWidget | None]
) -> W:
    """Let Codex.choose_row choose a row of `widget`, which shows the
    `listed` list: `choose` takes a record's id, chooses its row as a click
    would, and returns what to bring into view, or None when the record
    isn't there."""
    setattr(widget, _ROW_CHOOSER, (listed, choose))
    return widget


def row_chooser(widget: QWidget) -> RowChooser | None:
    """The `(listed, choose)` registered on `widget` by `offer_rows`, or None."""
    found: object = getattr(widget, _ROW_CHOOSER, None)
    return cast(RowChooser, found) if found is not None else None
