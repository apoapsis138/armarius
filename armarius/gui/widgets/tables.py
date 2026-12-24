"""The sheet's tables: a core Table drawn as one, the arts' heat grid, the
ledger's rows, and choosing the row a Find Spot names.
"""

from __future__ import annotations

import weakref
from collections.abc import Callable, Mapping

from PySide6.QtCore import QModelIndex, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QListView,
    QStyledItemDelegate,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from ... import artwork
from ...arts import ART_ABBREVIATIONS, ARTS, FORMS, TECHNIQUES, Technique
from ...arts import Form as ArtForm
from ...style.palettes import words_on
from ...tables import Table
from ...tribunal_packages.rhine import gild_tree
from .. import marks, pictures
from ..markup_html import cell_style, struck
from ..style.pieces import data_font, mix, serif
from ..style.tokens import DATA, LABEL, VALUE
from ..themes import Palette
from .rows import FOOT_ROLE, ROW_HEIGHT, RuledRows, Spread

#: The widest a table's column (but its stretching one) grows, in pixels.
WIDEST_COLUMN = 320


def table_style(view: QAbstractItemView, p: Palette) -> None:
    """Rule `view` as a ledger: no box, fill or stripes; the column titles
    in small capitals over a gilt double rule; and its delegates wrapped
    in RuledRows, so the rows are ruled and the chosen one washed in gold.
    Called after the view's own delegates are set."""
    view.setAlternatingRowColors(False)
    view.setMouseTracking(True)
    # Its own sheet, not the app's: Qt keeps the column titles' font and the
    # rows' height only when the rules are on the table itself.
    view.setStyleSheet(
        "QAbstractItemView { background:transparent; border:none; outline:0;"
        f" selection-background-color:transparent; selection-color:{p['foreground']}; }}"
        " QHeaderView { background:transparent; border:none; }"
        f" QHeaderView::section {{ background:transparent; color:{p['label']};"
        " border:none; padding:4px 6px; }"
        f" QHeaderView::section:horizontal {{ border-bottom:3px double {p['accent']}; }}"
        " QHeaderView::section:vertical { font-weight:600; }"
        " QTableCornerButton::section { background:transparent; border:none; }"
    )
    for header in (
        getattr(view, "horizontalHeader", None),
        getattr(view, "header", None),
    ):
        if header is not None:
            header().setFont(serif(LABEL, caps=True))
    # A table chosen by the row keeps a margin for the chosen row's leaf.
    margin = view.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows
    inner = view.itemDelegate()
    assert isinstance(inner, QStyledItemDelegate)
    spread = Spread(view)
    view.setItemDelegate(RuledRows(inner, p, view, margin=margin, spread=spread))
    model = view.model()
    # A list has one column, and no delegates of its own to wrap.
    wrapped = model is not None and not isinstance(view, QListView)
    for column in range(model.columnCount() if wrapped else 0):
        own = view.itemDelegateForColumn(column)
        if isinstance(own, QStyledItemDelegate) and not isinstance(own, RuledRows):
            view.setItemDelegateForColumn(
                column, RuledRows(own, p, view, margin=margin, spread=spread)
            )


#: The heat (0 coolest, 1 hottest) above which an arts matrix total is
#: set in bold.
HOT = 0.55


def arts_heat_grid(
    totals: dict[tuple[str, str], int],
    p: Palette,
    on_choose: Callable[[Technique, ArtForm], None],
    marks: Mapping[tuple[str, str], str] | None = None,
) -> QTableView:
    """A total for every Technique (down) and Form (across) as a heat map,
    the higher the deeper its colour; choosing a cell calls `on_choose`
    with its Technique and Form. A cell's mark in `marks` (a Casting
    Score's "½") follows its total. The Casting Scores and the Lab Totals."""
    marked = marks or {}
    values = list(totals.values())
    low, high = min(values), max(values)
    model = QStandardItemModel(len(TECHNIQUES), len(FORMS))
    for column, form in enumerate(FORMS):
        head = QStandardItem(ART_ABBREVIATIONS[form])
        head.setIcon(
            QIcon(pictures.pixmap(artwork.art_symbol(form), p["foreground"], 20, 2.0))
        )
        head.setToolTip(form)
        model.setHorizontalHeaderItem(column, head)
    for row, technique in enumerate(TECHNIQUES):
        head = QStandardItem(technique)
        head.setIcon(
            QIcon(
                pictures.pixmap(artwork.art_symbol(technique), p["foreground"], 20, 2.0)
            )
        )
        model.setVerticalHeaderItem(row, head)
        for column, form in enumerate(FORMS):
            total = totals[technique, form]
            heat = (total - low) / max(high - low, 1)
            mark = marked.get((technique, form), "")
            cell = QStandardItem(f"{total}{mark}")
            cell.setEditable(False)
            cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            fill = mix(p["surface"], p["primary"], 0.08 + 0.62 * heat)
            cell.setBackground(QBrush(fill))
            cell.setForeground(QBrush(QColor(words_on(fill.name(), p))))
            font = data_font(DATA)
            font.setBold(heat > HOT)
            cell.setFont(font)
            cell.setToolTip(f"{technique} {form}: {total}{mark}")
            model.setItem(row, column, cell)
    view = QTableView()
    view.setModel(model)
    view.setIconSize(QSize(20, 20))
    view.setShowGrid(False)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    view.verticalHeader().setDefaultSectionSize(34)
    view.verticalHeader().setFont(serif(VALUE, italic=True))
    table_style(view, p)
    view.setFixedHeight(
        34 * len(TECHNIQUES) + view.horizontalHeader().sizeHint().height() + 4
    )
    view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    view.clicked.connect(
        lambda index: on_choose(TECHNIQUES[index.row()], FORMS[index.column()])
    )
    return view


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
                cell.setIcon(art_icon(shown.title(), p))
            elif (
                not heading
                and columns[c] == "Gild"
                and (tree := gild_tree(shown)) is not None
            ):
                cell.setIcon(QIcon(marks.gild_pixmap(tree, p["foreground"], 18)))
            model.setItem(r, c, cell)
    return model


def art_icon(art: str, p: Palette) -> QIcon:
    """An Art's symbol, the size of a table's text."""
    return QIcon(pictures.pixmap(artwork.art_symbol(art), p["foreground"], 18, 2.0))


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
