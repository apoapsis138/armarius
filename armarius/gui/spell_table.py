"""A filterable, sortable table of spells under a `FilterBar`, shared by a
character's Known Spells and Saga Content's Spells chapter."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import (
    QModelIndex,
    QPersistentModelIndex,
    QSize,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..port import SectionView
from ..port.filters import nothing_matches
from .filter_bar import FilterBar
from .picks import Picks
from .places import at
from .style.pieces import serif, text
from .style.tokens import HINT, LABEL
from .themes import Palette
from .widgets.ledgers import KEY, art_icon, mark_key, on_choosing, table_style
from .xp_table import ROW, fit_height, table_item

#: A spell's Form symbol in its row, in pixels.
SPELL_SYMBOL = 18
#: The item-data role a column is sorted by.
SORT = KEY + 1


@dataclass(slots=True)
class SpellsListing:
    """How the reader left a list of spells while the page stays open: the
    words searched for, and the column sorted by."""

    words: str = ""
    column: int = 2
    order: Qt.SortOrder = Qt.SortOrder.DescendingOrder


class _Narrowed(QSortFilterProxyModel):
    """Only the rows whose key is among those let through."""

    def __init__(self, model: QStandardItemModel) -> None:
        super().__init__()
        self._shown: set[str] = set()
        self.setSourceModel(model)
        self.setSortRole(SORT)

    def show_only(self, shown: set[str]) -> None:
        self.beginFilterChange()
        self._shown = shown
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(
        self, source_row: int, source_parent: QModelIndex | QPersistentModelIndex, /
    ) -> bool:
        index = self.sourceModel().index(source_row, 0, source_parent)
        return index.data(KEY) in self._shown


class SpellTable(QWidget):
    """Spells under a filter bar, as a table that sorts by any column. Columns
    named in `section.numeric_columns` sort numerically."""

    def __init__(
        self,
        section: SectionView,
        p: Palette,
        picks: Picks,
        listing: SpellsListing,
        *,
        kept_as: str,
        fit_to_shown: bool = False,
    ) -> None:
        super().__init__()
        self.section, self.picks, self.listing = section, picks, listing
        self._fit_to_shown = fit_to_shown
        self.rows = _Narrowed(_spell_model(section, p))
        self.view = _spell_view(self.rows, section, listing)
        table_style(self.view, p)
        if not fit_to_shown:
            fit_height(self.view, max(len(section.entries), 1))
        self.nothing = text("", p["dim"], serif(HINT, italic=True))
        self.bar = FilterBar(section, kept_as, p, self._narrow, words=listing.words)
        # Laid out first: one shown while it is on no page opens as a window.
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        for widget in (self.bar, self.nothing, self.view):
            column.addWidget(widget)
        self._narrow()
        on_choosing(self.view, picks.chooser(section.key))
        picks.listed(section.key, partial(mark_key, self.view))
        self.view.horizontalHeader().sortIndicatorChanged.connect(self._sorted)

    def _sorted(self, column: int, order: Qt.SortOrder) -> None:
        self.listing.column, self.listing.order = column, order

    def _narrow(self) -> None:
        """List what the bar lets through. The spell shown gives way to
        another listed when it is hidden, and to nothing when they all are."""
        asked = self.bar.asked
        self.listing.words = asked.words
        shown = {e.key for e in self.section.entries if asked.lets_through(e)}
        chosen = self.picks.chosen
        ours = chosen is not None and chosen.section == self.section.key
        if not ours:
            # Else the row the keyboard moves to would take the Inspector.
            self.view.selectionModel().clearCurrentIndex()
        self.rows.show_only(shown)
        # Hiding its row may have chosen another by now.
        left = self.picks.chosen
        if ours and not shown:
            self.picks.clear()
        elif ours and left is not None and left.key not in shown:
            self.picks.choose(self.section.key, self.rows.index(0, 0).data(KEY))
        self.bar.show_count(len(shown))
        if self._fit_to_shown:
            fit_height(self.view, max(len(shown), 1))
        self.nothing.setText(nothing_matches(asked))
        self.nothing.setVisible(bool(self.section.entries) and not shown)


def _spell_view(
    rows: _Narrowed, section: SectionView, listing: SpellsListing
) -> QTableView:
    view = at(QTableView(), section.key)
    view.setAccessibleName(section.title)
    view.setModel(rows)
    view.setSortingEnabled(True)
    view.sortByColumn(listing.column, listing.order)
    view.setIconSize(QSize(SPELL_SYMBOL, SPELL_SYMBOL))
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(ROW)
    view.setShowGrid(False)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    header = view.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    return view


def _spell_model(section: SectionView, p: Palette) -> QStandardItemModel:
    model = QStandardItemModel(0, len(section.columns))
    model.setHorizontalHeaderLabels(list(section.columns))
    numeric = frozenset(section.numeric_columns)
    for entry in section.entries:
        cells = [*entry.cells, *([entry.note] if entry.note else [])]
        cells += [""] * (len(section.columns) - len(cells))
        name = table_item(cells[0], font=serif(LABEL))
        name.setData(entry.key, KEY)
        name.setData(cells[0].lower(), SORT)
        if entry.art is not None:
            name.setIcon(art_icon(entry.art, p, SPELL_SYMBOL))
        row = [
            name,
            *(
                _figure(words) if title in numeric else _word(words)
                for title, words in zip(section.columns[1:], cells[1:], strict=True)
            ),
        ]
        model.appendRow(row)
    return model


def _word(words: str) -> QStandardItem:
    item = table_item(words)
    item.setData(words.lower(), SORT)
    return item


def _figure(words: str) -> QStandardItem:
    """A cell sorted as the number it starts with, whatever marks it, under
    them all if it has none."""
    item = table_item(words)
    item.setData(int(words.split()[0]) if words else -1000, SORT)
    return item
