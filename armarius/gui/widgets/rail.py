"""The rail of a Codex: the list down its side that chooses the page."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRectF, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QListWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from ..style import gilding
from ..style.pieces import serif
from ..style.sheet import styled
from ..style.tokens import RAIL_ROW, SHORT_RAIL_ROW, VALUE
from ..themes import WASH, Palette
from .rows import Spread


class RailRows(QStyledItemDelegate):
    """The chapter rail's rows, the chosen chapter's gold wash spreading
    from the left (its border and colour come from the rail's style); a
    switched-off rail lays no wash."""

    def __init__(self, rail: QAbstractItemView, p: Palette) -> None:
        super().__init__(rail)
        self.p, self.spread = p, Spread(rail)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        lit = QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_Enabled
        if option.state & lit == lit:
            rect = QRectF(option.rect)
            reach = self.spread.reach(index)
            washed = QRectF(
                rect.left(), rect.top(), rect.width() * reach, rect.height()
            )
            painter.fillRect(
                washed, gilding.wash(self.p, rect.left(), rect.right(), WASH)
            )
        super().paint(painter, option, index)


#: The room between the rail's foot (the season's panel) and the rule
#: beside the rail.
FOOT_GAP = 14


def row_padding(short: bool) -> int:
    """The padding above and below each of the rail's rows."""
    return SHORT_RAIL_ROW if short else RAIL_ROW


def shorten_rows(rail: QListWidget, short: bool) -> None:
    """Draw the rows of a rail_list short, or at their full height."""
    rail.setProperty("short", short)
    # Qt reads a property its style sheet names only when it polishes.
    rail.style().unpolish(rail)
    rail.style().polish(rail)
    rail.doItemsLayout()


def rail_list(p: Palette) -> QListWidget:
    """A list drawn as a rail of chapters: the rail, or the pinned row at
    its foot."""
    rows = QListWidget()
    styled(rows, p, "rail")
    rows.setIconSize(QSize(20, 20))
    rows.setFont(serif(VALUE))
    rows.setTextElideMode(Qt.TextElideMode.ElideRight)
    # A long chapter name beside the rail's scroll bar (when the season's
    # panel leaves it too short for every chapter) is cut short, never
    # scrolled sideways.
    rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    rows.setItemDelegate(RailRows(rows, p))
    return rows
