"""The rail of a Codex: the list down its side that chooses the page."""

from __future__ import annotations

import weakref
from collections.abc import Callable

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRectF, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QListWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QWidget,
)

from ...tables import Table
from ..style import gilding
from ..style.pieces import serif
from ..style.tokens import VALUE, XS, S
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


#: A widget that shows a list a Find Spot names, and how to choose a
#: record's row in it (offer_rows).
ROW_CHOOSERS: weakref.WeakKeyDictionary[
    QWidget, tuple[str, Callable[[str], QWidget | None]]
] = weakref.WeakKeyDictionary()


def offer_rows[W: QWidget](
    widget: W, listed: str, choose: Callable[[str], QWidget | None]
) -> W:
    """Let Codex.choose_row choose a row of `widget`, which shows the
    `listed` list (saga_index.BOOKS, DEVICES, SPELLS): `choose` takes a
    record's id, chooses its row as a click would, and returns what to
    bring into view, or None when the record isn't there."""
    ROW_CHOOSERS[widget] = (listed, choose)
    return widget


def choose_key(view: QTableView, table: Table, key: int | None) -> QWidget | None:
    """Choose the row of a table_view whose key is `key`; the view, or
    None when no row has it."""
    row = next(
        (r for r in range(len(table.rows)) if key is not None and table.key(r) == key),
        None,
    )
    if row is None:
        return None
    view.selectRow(row)
    return view


#: The room between the rail's foot (the season's panel) and the rule
#: beside the rail.
FOOT_GAP = 14


def row_padding(short: bool) -> int:
    """The padding above and below each of the rail's rows."""
    return XS if short else S


def rail_sheet(p: Palette, padding: int) -> str:
    """The style sheet of a rail of chapters (QListWidget#rail), and of the
    pinned row at its foot, which looks like one of its rows."""
    return (
        "QListWidget#rail { background:transparent; border:none; }"
        f" QListWidget#rail::item {{ padding:{padding}px 6px; color:{p['label']};"
        " border:none; }"
        " QListWidget#rail::item:selected { background:transparent;"
        f" color:{p['heading']}; border-left:3px solid {p['heading']}; }}"
    )


def rail_list(p: Palette) -> QListWidget:
    """A list drawn as a rail of chapters: the rail, or the pinned row at
    its foot."""
    rows = QListWidget()
    rows.setObjectName("rail")
    rows.setIconSize(QSize(20, 20))
    rows.setFont(serif(VALUE))
    rows.setTextElideMode(Qt.TextElideMode.ElideRight)
    # A long chapter name beside the rail's scroll bar (when the season's
    # panel leaves it too short for every chapter) is cut short, never
    # scrolled sideways.
    rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    rows.setItemDelegate(RailRows(rows, p))
    return rows
