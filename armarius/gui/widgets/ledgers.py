"""The look every table shares, and the heat grid of the Techniques and Forms."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence

from PySide6.QtCore import (
    QAbstractItemModel,
    QItemSelectionModel,
    QModelIndex,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QListView,
    QStyledItemDelegate,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QTreeView,
)

from ... import artwork
from ...port import SectionView
from ...style.palettes import words_on
from .. import pictures
from ..plain_text import set_plain_tooltip
from ..style.pieces import data_font, mix, serif
from ..style.sheet import repolish
from ..style.tokens import DATA, LABEL, VALUE
from ..themes import Palette
from .rows import ROW_HEIGHT, RuledRows, Spread

#: A heat grid's row height and its Arts' symbols, in pixels.
HEAT_ROW, HEAT_SYMBOL = 34, 20


def art_icon(art: str, p: Palette, size: int) -> QIcon:
    """An Art's symbol in a table, `size` pixels square."""
    return QIcon(pictures.pixmap(artwork.art_symbol(art), p["foreground"], size, 2.0))


#: The item-data role holding the key of what a cell, or its whole row, is.
KEY = Qt.ItemDataRole.UserRole


def on_choosing(view: QAbstractItemView, choose: Callable[[str], None]) -> None:
    """Call `choose` with the key of the cell or row the keyboard comes to, and
    of one clicked or opened with Enter though it was the current one already."""
    view.setTabKeyNavigation(False)

    def come_to(index: QModelIndex) -> None:
        key = index.data(KEY) or index.siblingAtColumn(0).data(KEY)
        if key:
            choose(str(key))

    def moved(now: QModelIndex, _before: QModelIndex) -> None:
        come_to(now)

    view.selectionModel().currentChanged.connect(moved)
    view.clicked.connect(come_to)
    view.activated.connect(come_to)


def mark_key(view: QAbstractItemView, key: str) -> None:
    """Mark the cell or row with that key as the one chosen; none if `view`
    has no such row, but the keyboard stays where it was."""
    model, chosen = view.model(), view.selectionModel()
    how = Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive
    for column in range(model.columnCount() if key else 0):
        for found in model.match(model.index(0, column), KEY, key, 1, how):
            if not chosen.isSelected(found):
                view.setCurrentIndex(found)
            return
    view.clearSelection()


def show_picked(view: QAbstractItemView, key: str) -> None:
    """Mark the row with that key, if any, in a table where none can be chosen."""
    model, exact = view.model(), Qt.MatchFlag.MatchExactly
    for found in model.match(model.index(0, 0), KEY, key, 1, exact) if key else ():
        how = QItemSelectionModel.SelectionFlag
        view.selectionModel().select(found, how.ClearAndSelect | how.Rows)


def _style_header(
    header: QHeaderView,
    model: QAbstractItemModel,
    count: int,
    orientation: Qt.Orientation,
    font: QFont,
) -> None:
    repolish(header)
    header.setFont(font)
    for section in range(count):
        model.setHeaderData(section, orientation, font, Qt.ItemDataRole.FontRole)


def table_style(view: QAbstractItemView, p: Palette) -> None:
    """Rule `view` as a ledger: no box, fill or stripes; the column titles
    in small capitals over a gilt double rule; and its delegates wrapped
    in RuledRows, so the rows are ruled and the chosen one washed in gold.
    Called after the view's own delegates are set."""
    view.setAlternatingRowColors(False)
    view.setMouseTracking(True)
    vertical_font = (
        view.verticalHeader().font()
        if isinstance(view, QTableView)
        and view.verticalHeader().testAttribute(Qt.WidgetAttribute.WA_SetFont)
        else None
    )
    view.setProperty("ledger", True)
    view.setProperty("draft", p.ruled)
    repolish(view)
    model = view.model()
    header_font = serif(LABEL, caps=True)
    if isinstance(view, QTableView):
        _style_header(
            view.horizontalHeader(),
            model,
            model.columnCount(),
            Qt.Orientation.Horizontal,
            header_font,
        )
        if vertical_font is not None:
            _style_header(
                view.verticalHeader(),
                model,
                model.rowCount(),
                Qt.Orientation.Vertical,
                vertical_font,
            )
    elif isinstance(view, QTreeView):
        _style_header(
            view.header(),
            model,
            model.columnCount(),
            Qt.Orientation.Horizontal,
            header_font,
        )
    # A table chosen by the row keeps a margin for the chosen row's leaf.
    margin = view.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows
    inner = view.itemDelegate()
    assert isinstance(inner, QStyledItemDelegate)
    spread = Spread(view)
    view.setItemDelegate(RuledRows(inner, p, view, margin=margin, spread=spread))
    model = view.model()
    # A list has one column, and no delegates of its own to wrap.
    for column in range(0 if isinstance(view, QListView) else model.columnCount()):
        own = view.itemDelegateForColumn(column)
        if isinstance(own, QStyledItemDelegate) and not isinstance(own, RuledRows):
            view.setItemDelegateForColumn(
                column, RuledRows(own, p, view, margin=margin, spread=spread)
            )


def rows_model(
    columns: Sequence[str],
    rows: Sequence[tuple[str, Sequence[str]]],
    numeric: Collection[int],
) -> QStandardItemModel:
    """Rows of plain words, each under its key, for `rows_view`: the first
    column in the book face, the rest in the data face, and the `numeric`
    ones centred."""
    model = QStandardItemModel(len(rows), len(columns))
    for column, title in enumerate(columns):
        head = QStandardItem(title)
        if column not in numeric:
            head.setTextAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
        model.setHorizontalHeaderItem(column, head)
    for place, (key, cells) in enumerate(rows):
        for column, words in enumerate(cells):
            cell = QStandardItem(words)
            cell.setEditable(False)
            cell.setFont(data_font(DATA) if column else serif(VALUE))
            if column in numeric:
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            model.setItem(place, column, cell)
        model.item(place, 0).setData(key, KEY)
    return model


def rows_view(
    model: QStandardItemModel,
    p: Palette,
    choose: Callable[[str], None] | None,
    stretch: int,
    high: int = ROW_HEIGHT,
    shown: int | None = None,
) -> QTableView:
    """A `rows_model` as a table with every row shown, each `high`, as the
    chapter scrolls and not the table unless it has more than `shown`; the
    `stretch` column takes the spare room. Choosing a row calls `choose` with
    its key; without one, none can be chosen."""
    view = QTableView()
    view.setModel(model)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(high)
    view.setShowGrid(False)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table_style(view, p)
    header = view.horizontalHeader()
    view.resizeColumnsToContents()
    header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    around = header.sizeHint().height() + 2 * view.frameWidth() + 2

    def make_room() -> None:
        # Wider than its page, it scrolls sideways: the scroll bar takes room
        # of its own instead of hiding the last row.
        rows = max(model.rowCount(), 1)
        scrolls = shown is not None and rows > shown
        policy = Qt.ScrollBarPolicy
        view.setVerticalScrollBarPolicy(
            policy.ScrollBarAsNeeded if scrolls else policy.ScrollBarAlwaysOff
        )
        bar = view.horizontalScrollBar()
        sideways = bar.sizeHint().height() if bar.maximum() else 0
        tall = min(rows, shown) * high if shown else view.verticalHeader().length()
        view.setFixedHeight(max(tall, high) + around + sideways)

    make_room()
    model.rowsInserted.connect(make_room)
    view.horizontalScrollBar().rangeChanged.connect(make_room)
    # Queued, as the header's length is the old one until it is done.
    view.verticalHeader().sectionResized.connect(
        make_room, Qt.ConnectionType.QueuedConnection
    )
    if choose is None:
        view.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    else:
        on_choosing(view, choose)
    return view


def ledger_table(columns: Sequence[str], p: Palette) -> QTableWidget:
    """A ledger whose rows are refilled as data changes (fill_ledger) and
    chosen one at a time by key (ledger_choice): its names in the book face
    and its figures in the data face, as a rows_view's."""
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


def fill_ledger(table: QTableWidget, rows: Sequence[tuple[str, Sequence[str]]]) -> None:
    """Put `rows` (a key, then each column's words) in `table`, keeping the
    chosen row chosen when it is still there, else choosing the first. The
    first column names the row, in the book face; the rest are figures."""
    chosen = ledger_choice(table)
    table.setRowCount(len(rows))
    for row, (key, cells) in enumerate(rows):
        for column, words in enumerate(cells):
            item = QTableWidgetItem(words)
            item.setData(KEY, key)
            if column == 0:
                item.setFont(serif(VALUE))
            table.setItem(row, column, item)
    keys = [key for key, _ in rows]
    if keys:
        table.selectRow(keys.index(chosen) if chosen in keys else 0)


def ledger_choice(table: QTableWidget) -> str:
    """The key of the row chosen; empty if none is."""
    row = table.currentRow()
    item = table.item(row, 0) if 0 <= row < table.rowCount() else None
    return "" if item is None else str(item.data(KEY))


#: The heat (0 coolest, 1 hottest) above which a total is set in bold.
HOT = 0.55


def arts_heat_grid(
    section: SectionView, p: Palette, choose: Callable[[str], None]
) -> QTableView:
    """A total for every Technique (down) and Form (across) as a heat map, the
    higher the deeper its colour. Each entry's cells are its Technique, its
    Form and the total, which a mark may follow, and its breakdown is of that
    total; choosing one calls `choose` with its key."""
    entries = {(entry.cells[0], entry.cells[1]): entry for entry in section.entries}
    techniques = list(dict.fromkeys(technique for technique, _form in entries))
    forms = list(dict.fromkeys(form for _technique, form in entries))
    totals = {
        pair: entry.breakdown.total
        for pair, entry in entries.items()
        if entry.breakdown is not None
    }
    low, high = min(totals.values()), max(totals.values())
    model = QStandardItemModel(len(techniques), len(forms))
    for column, form in enumerate(forms):
        head = QStandardItem(form[:2])
        head.setIcon(art_icon(form.lower(), p, HEAT_SYMBOL))
        set_plain_tooltip(head, form)
        model.setHorizontalHeaderItem(column, head)
    for row, technique in enumerate(techniques):
        head = QStandardItem(technique)
        head.setIcon(art_icon(technique.lower(), p, HEAT_SYMBOL))
        model.setVerticalHeaderItem(row, head)
        for column, form in enumerate(forms):
            total = totals[technique, form]
            heat = (total - low) / max(high - low, 1)
            shown = entries[technique, form].cells[2]
            cell = QStandardItem(shown)
            cell.setData(entries[technique, form].key, KEY)
            cell.setEditable(False)
            cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            fill = mix(p["surface"], p["primary"], 0.08 + 0.62 * heat)
            cell.setBackground(QBrush(fill))
            cell.setForeground(QBrush(QColor(words_on(fill.name(), p))))
            font = data_font(DATA)
            font.setBold(heat > HOT)
            cell.setFont(font)
            set_plain_tooltip(cell, f"{technique} {form}: {shown}")
            model.setItem(row, column, cell)
    view = QTableView()
    view.setModel(model)
    view.setAccessibleName(section.title)
    view.setIconSize(QSize(HEAT_SYMBOL, HEAT_SYMBOL))
    view.setShowGrid(False)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    view.verticalHeader().setDefaultSectionSize(HEAT_ROW)
    view.verticalHeader().setFont(serif(VALUE, italic=True))
    table_style(view, p)
    view.setFixedHeight(
        HEAT_ROW * len(techniques) + view.horizontalHeader().sizeHint().height() + 4
    )
    view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    on_choosing(view, choose)
    return view
