"""The list "Advance Until…" drops: nightfall, the next thing due and each
event of the season still to come, any of which the date may be moved on to."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import (
    QModelIndex,
    QPersistentModelIndex,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import QColor, QFontMetrics, QKeyEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from .. import artwork
from ..port import Act, SagaView, UntilView
from ..port.filters import Narrowing, nothing_matches
from . import medallions, pictures
from .month_squares import mark_picture
from .season_panel import GiltPanel
from .style.paper import lift
from .style.pieces import serif, text
from .style.tokens import HINT, VALUE, L, M, S
from .themes import Palette
from .waiting import later

#: The list's width, a row's height and the most rows before it scrolls.
_WIDTH, _ROW, _ROWS = 487, 29, 12
#: The room for a row's mark, and for its days from now at the other end.
_MARK, _AWAY = 32, 66
#: How many rows each key goes along the list.
_STEPS: dict[int, int] = {
    Qt.Key.Key_Up: -1,
    Qt.Key.Key_Down: 1,
    Qt.Key.Key_PageUp: -_ROWS,
    Qt.Key.Key_PageDown: _ROWS,
}
_VIEW, _RULED = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1


class UntilList(GiltPanel):
    def __init__(
        self, view: SagaView, p: Palette, ask: Callable[[Act], object], parent: QWidget
    ) -> None:
        super().__init__(p, parent=parent, flags=Qt.WindowType.Popup)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.view, self.ask, self.page = view, ask, parent
        self.setFixedWidth(_WIDTH)
        lift(self, p, blur=24, drop=4)
        column = QVBoxLayout(self)
        column.setContentsMargins(S, M, S, M)
        column.setSpacing(S)
        self.field = QLineEdit()
        self.field.setPlaceholderText("Find a day…")
        self.field.setAccessibleName("Find a day")
        self.field.textChanged.connect(self._fill)
        self.field.returnPressed.connect(self._take)
        column.addWidget(self.field)
        self.rows = QListWidget()
        self.rows.setObjectName("untilRows")
        self.rows.setAccessibleName("Advance until")
        self.rows.viewport().setAutoFillBackground(False)
        self.rows.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rows.setItemDelegate(_UntilRow(self))
        self.rows.itemClicked.connect(self._take)
        column.addWidget(self.rows)
        self.none = text(
            nothing_matches(Narrowing()), p["dim"], serif(VALUE, italic=True)
        )
        column.addWidget(self.none)
        self._fill("")

    def _fill(self, words: str) -> None:
        self.field.setFont(serif(VALUE, italic=not words))
        self.rows.clear()
        sought, group = words.casefold().split(), ""
        for each in self.view.calendarium.until:
            said = f"{each.name}, {each.date}, {each.away}"
            if not all(word in said.casefold() for word in sought):
                continue
            row = QListWidgetItem(each.name, self.rows)
            row.setData(Qt.ItemDataRole.AccessibleTextRole, said)
            row.setData(_VIEW, each)
            row.setData(_RULED, bool(group) and group != each.group)
            row.setSizeHint(QSize(0, _ROW))
            group = each.group
        count = self.rows.count()
        self.rows.setCurrentRow(0 if count else -1)
        self.rows.setVisible(bool(count))
        self.none.setVisible(not count)
        self.rows.setFixedHeight(min(count, _ROWS) * _ROW)
        self.adjustSize()

    def _take(self) -> None:
        row = self.rows.currentItem()
        chosen = None if self.rows.currentRow() < 0 else row.data(_VIEW)
        if isinstance(chosen, UntilView):
            self.close()
            # The field or the list is still handling the key or click, and
            # asking may delete it.
            later(self.page.window(), partial(self._ask_for, chosen.act))

    def _ask_for(self, act: Act) -> None:
        self.ask(act)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """The keys that go up and down the list do so from its field."""
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif step := _STEPS.get(event.key()):
            last = self.rows.count() - 1
            self.rows.setCurrentRow(min(max(self.rows.currentRow() + step, 0), last))

    def picture(self, each: UntilView) -> QPixmap:
        """What goes before its name: its mark, the night or morning it is, or
        the medallion of the season it ends."""
        if each.mark is not None:
            return mark_picture(each.mark, self.p)
        if each.group != "end":
            sky: artwork.Concept = "sun" if self.view.panel.night else "moon"
            return pictures.pixmap(artwork.icon(sky), self.p["foreground"], 14, 2.0)
        drawn = QPixmap(36, 36)
        drawn.fill(Qt.GlobalColor.transparent)
        drawn.setDevicePixelRatio(2)
        painter, view = QPainter(drawn), self.view
        medallions.paint(
            painter, view.medallions, QPointF(9, 9), 8, view.season, view.year, self.p
        )
        painter.end()
        return drawn

    def drop_under(self, button: QWidget) -> None:
        """Show it just under `button`, their left edges in line, and put the
        keyboard in its field."""
        corner = button.mapToGlobal(QPoint(0, button.height()))
        room = button.screen().availableGeometry()
        corner.setX(max(room.left(), min(corner.x(), room.right() - self.width())))
        self.move(corner)
        self.show()
        self.field.setFocus()


class _UntilRow(QStyledItemDelegate):
    def __init__(self, listed: UntilList) -> None:
        super().__init__(listed)
        self.listed = listed

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        each, p, rect = index.data(_VIEW), self.listed.p, QRectF(option.rect)
        if not isinstance(each, UntilView):
            return
        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(p["selection"]))
        if index.data(_RULED):
            painter.setPen(QPen(QColor(p["rule-strong"]), 1))
            painter.drawLine(rect.topLeft(), rect.topRight())
        picture = self.listed.picture(each)
        side = picture.width() / picture.devicePixelRatio()
        left, top = rect.left() + (_MARK - side) / 2, rect.center().y() - side / 2
        painter.drawPixmap(QPointF(left, top), picture)
        middle, right = Qt.AlignmentFlag.AlignVCenter, Qt.AlignmentFlag.AlignRight
        painter.setFont(serif(HINT, italic=True))
        painter.setPen(QColor(p["label"]))
        painter.drawText(rect.adjusted(0, 0, -S, 0), middle | right, each.away)
        painter.setFont(serif(VALUE))
        measured = QFontMetrics(serif(VALUE))
        dated = rect.adjusted(0, 0, -_AWAY, 0)
        painter.drawText(dated, middle | right, each.date)
        room = dated.width() - _MARK - measured.horizontalAdvance(each.date) - L
        name = measured.elidedText(each.name, Qt.TextElideMode.ElideRight, round(room))
        painter.setPen(QColor(p["foreground"]))
        painter.drawText(rect.adjusted(_MARK, 0, 0, 0), middle, name)
        painter.restore()
