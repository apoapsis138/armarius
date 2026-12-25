"""The sheet's tables: a core Table drawn as one, the arts' heat grid, the
ledger's rows, and choosing the row a Find Spot names.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from ...arts import ARTS
from ...tables import Table
from ...tribunal_packages.rhine import gild_tree
from .. import marks
from ..markup_html import cell_style, struck
from ..style.pieces import data_font, serif
from ..style.tokens import DATA, VALUE
from ..themes import Palette
from .ledgers import art_icon, arts_heat_grid, table_style
from .rows import (
    FOOT_ROLE,
    ROW_HEIGHT,
    offer_rows,
)

__all__ = [
    "WIDEST_COLUMN",
    "arts_heat_grid",
    "choose_key",
    "offer_rows",
    "table_style",
    "table_view",
]

#: The widest a table's column (but its stretching one) grows, in pixels.
WIDEST_COLUMN = 320


def cells_table(
    columns: list[str],
    rows: list[list[str]],
    p: Palette,
    on_choose: Callable[[int], None],
) -> QTableView:
    """Rows of plain cells under their column titles (see table_view)."""
    return table_view(Table(columns, rows), p, on_choose)


def _numeric(words: str) -> bool:
    return words.lstrip("+-").isdigit() or words in ("", "-")


def _table_model(table: Table, p: Palette) -> QStandardItemModel:
    """table_view's cells: each in its markup's style, the numbers
    centred, the headings in rubric."""
    columns, rows = table.columns, table.rows

    def words(cell: str) -> tuple[str, str | None, bool, bool]:
        return cell_style(cell, p) if table.markup else (cell, None, False, False)

    def cell_of(row: list[str], c: int) -> str:
        return row[c] if c < len(row) else ""

    body = [row for r, row in enumerate(rows) if table.key(r) is not None]
    numeric = [
        bool(body) and all(_numeric(words(cell_of(row, c))[0]) for row in body)
        for c in range(len(columns))
    ]
    model = QStandardItemModel(len(rows), len(columns))
    for c, title in enumerate(columns):
        head = QStandardItem(title)
        if not numeric[c]:
            head.setTextAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
        model.setHorizontalHeaderItem(c, head)
    for r, row in enumerate(rows):
        heading = table.key(r) is None
        for c in range(len(columns)):
            shown, colour, bold, italic = words(cell_of(row, c))
            cell = QStandardItem(shown)
            cell.setEditable(False)
            font = serif(VALUE) if c == 0 else data_font(DATA)
            font.setBold(bold or heading)
            font.setItalic(italic)
            font.setStrikeOut(table.markup and struck(cell_of(row, c)))
            cell.setFont(font)
            if table.footed and r == len(rows) - 1:
                cell.setData(True, FOOT_ROLE)
            if colour is not None:
                cell.setForeground(QBrush(QColor(colour)))
            if heading:
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
                cell.setForeground(QBrush(QColor(colour or p["heading"])))
            if numeric[c] and not (heading and c == 0):
                # A heading row's numbers (a total) sit under their column
                # too; its first cell, which may span the row, stays left.
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            elif not heading and columns[c] == "Art" and shown.title() in ARTS:
                cell.setIcon(art_icon(shown, p, 18))
            elif (
                not heading
                and columns[c] == "Gild"
                and (tree := gild_tree(shown)) is not None
            ):
                cell.setIcon(QIcon(marks.gild_pixmap(tree, p["foreground"], 18)))
            model.setItem(r, c, cell)
    return model


def table_view(
    table: Table,
    p: Palette,
    on_choose: Callable[[int], None],
    on_open: Callable[[int], None] | None = None,
) -> QTableView:
    """The core's table, every row shown (the chapter scrolls, not the
    table); choosing a row calls `on_choose` with its key, and
    double-clicking one `on_open` (editing.opener: open what it names). The first
    column is set in the serif and the table's `stretch` column takes the
    spare room; a column of numbers is centred, the others start at the
    left, and an Art column shows each Art's symbol (a Gild column, each
    gild's). A markup cell takes
    its tags' colour, bold and italics; a heading row is bold in rubric
    colour, its first cell across the row when it has no others, and
    can't be chosen."""
    rows = table.rows
    view = QTableView()
    view.setModel(_table_model(table, p))
    for r, row in enumerate(rows):
        if table.key(r) is None and not any(row[1:]):
            view.setSpan(r, 0, 1, len(table.columns))
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
    view.setShowGrid(False)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    header = view.horizontalHeader()
    table_style(view, p)
    # Each column as wide as its words, up to a cap, so one long cell (a
    # gild's whole membership) can't push the table past its page: what
    # is cut ends in an ellipsis, and the inspector shows the row in full.
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    view.setTextElideMode(Qt.TextElideMode.ElideRight)
    view.resizeColumnsToContents()
    for column in range(len(table.columns)):
        if column != table.stretch and view.columnWidth(column) > WIDEST_COLUMN:
            view.setColumnWidth(column, WIDEST_COLUMN)
    header.setSectionResizeMode(table.stretch, QHeaderView.ResizeMode.Stretch)
    rows_height = (
        max(len(rows), 1) * ROW_HEIGHT
        + header.sizeHint().height()
        + 2 * view.frameWidth()
        + 2
    )
    view.setFixedHeight(rows_height)
    view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def make_room(_least: int, most: int) -> None:
        # A table wider than its page scrolls sideways: its scroll bar
        # takes room of its own instead of hiding the last row.
        scroll_bar = view.horizontalScrollBar()
        view.setFixedHeight(
            rows_height + (scroll_bar.sizeHint().height() if most else 0)
        )

    view.horizontalScrollBar().rangeChanged.connect(make_room)

    def chosen(current: QModelIndex, _previous: QModelIndex) -> None:
        key = table.key(current.row()) if current.isValid() else None
        if key is not None:
            on_choose(key)

    view.selectionModel().currentRowChanged.connect(chosen)
    if on_open is not None:
        opened = on_open

        def double_clicked(index: QModelIndex) -> None:
            key = table.key(index.row()) if index.isValid() else None
            if key is not None:
                opened(key)

        view.doubleClicked.connect(double_clicked)
    return view


def ledger_table(columns: list[str], p: Palette) -> QTableWidget:
    """A ledger whose rows are refilled as data changes (fill_ledger) and
    chosen one at a time by id (ledger_choice): its names in the book face
    and its figures in the data face, as a table_view's. The core's fixed
    tables are table_view's instead."""
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.verticalHeader().hide()
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    # The columns share the window's width and a long entry wraps, so a
    # narrow window never scrolls sideways.
    table.setWordWrap(True)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setFont(data_font(DATA))
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table_style(table, p)
    return table


def fill_ledger(table: QTableWidget, rows: list[tuple[str, list[str]]]) -> None:
    """Put `rows` (an id, then each column's words) in `table`, keeping the
    chosen row chosen when it is still there, else choosing the first. The
    first column names the row, in the book face; the rest are figures."""
    chosen = ledger_choice(table)
    table.setRowCount(len(rows))
    for row, (row_id, cells) in enumerate(rows):
        for column, words in enumerate(cells):
            item = QTableWidgetItem(words)
            item.setData(Qt.ItemDataRole.UserRole, row_id)
            if column == 0:
                item.setFont(serif(VALUE))
            table.setItem(row, column, item)
    ids = [row_id for row_id, _ in rows]
    if ids:
        table.selectRow(ids.index(chosen) if chosen in ids else 0)


def ledger_choice(table: QTableWidget) -> str | None:
    """The id of the row chosen, if any."""
    row = table.currentRow()
    item = table.item(row, 0) if row >= 0 else None
    return None if item is None else str(item.data(Qt.ItemDataRole.UserRole))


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
