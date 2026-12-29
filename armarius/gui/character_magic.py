"""The Character sheet's Hermetic Magic chapter: the Arts, the Casting
Scores and the spells known."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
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

from ..port import Act, SectionView
from ..port.filters import nothing_matches
from .acts import table_section
from .filter_bar import FilterBar
from .picks import Picks
from .places import at
from .sheet_parts import side_by_side
from .style.pieces import chapter_title, serif, text
from .style.tokens import HINT, LABEL
from .themes import Palette
from .widgets.ledgers import (
    KEY,
    art_icon,
    arts_heat_grid,
    mark_key,
    on_choosing,
    table_style,
)
from .xp_table import ROW, art_view, fit_height, table_item

#: A spell's Form's symbol in its row, in pixels.
SPELL_SYMBOL = 18
#: The item-data role a column is sorted by.
SORT = KEY + 1


@dataclass(slots=True)
class SpellsListing:
    """How the reader left the list of spells, for as long as the sheet is
    open: the words searched for, and the column sorted by."""

    words: str = ""
    column: int = 2
    order: Qt.SortOrder = Qt.SortOrder.DescendingOrder


def magic_parts(
    sections: Mapping[str, SectionView],
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    memory: str,
    listing: SpellsListing,
) -> list[QWidget]:
    """The chapter's parts, for those of its `sections` handed over."""
    parts: list[QWidget] = []
    if (arts := sections.get("arts")) is not None:
        tables: list[QWidget] = []
        for group in arts.groups:
            table = art_view(
                arts, group, p, picks.chooser(arts.key), f"{memory}:{group.title}"
            )
            picks.listed(arts.key, partial(mark_key, table))
            tables.append(at(table, arts.key, group.key))
        parts += [chapter_title(arts.title, p), side_by_side(*tables, spacing=14)]
    if (scores := sections.get("casting_scores")) is not None:
        grid = arts_heat_grid(scores, p, picks.chooser(scores.key))
        picks.listed(scores.key, partial(mark_key, grid))
        parts += [chapter_title(scores.title, p), at(grid, scores.key)]
    if (spells := sections.get("spells")) is not None:
        title = f"{spells.title} ({len(spells.entries)})"
        known = KnownSpells(spells, p, picks, listing)
        parts.append(table_section(spells, p, picks, ask, known, title=title))
    return parts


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


class KnownSpells(QWidget):
    """The spells under a filter bar, as a table that sorts by any column."""

    def __init__(
        self,
        section: SectionView,
        p: Palette,
        picks: Picks,
        listing: SpellsListing,
        *,
        kept_as: str = "character_spells",
        numeric: Collection[int] = (2, 3),
    ) -> None:
        super().__init__()
        self.section, self.picks, self.listing = section, picks, listing
        self.rows = _Narrowed(_spell_model(section, p, numeric))
        self.view = _spell_view(self.rows, section, listing)
        table_style(self.view, p)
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


def _spell_model(
    section: SectionView, p: Palette, numeric: Collection[int] = (2, 3)
) -> QStandardItemModel:
    model = QStandardItemModel(0, len(section.columns))
    model.setHorizontalHeaderLabels(list(section.columns))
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
                _figure(words) if col in numeric else _word(words)
                for col, words in enumerate(cells[1:], 1)
            ),
        ]
        model.appendRow(row)
    return model


def _word(words: str) -> QStandardItem:
    item = table_item(words)
    item.setData(words.lower(), SORT)
    return item


def _figure(words: str) -> QStandardItem:
    """A cell sorted as the number it is, under them all if it is none."""
    item = table_item(words)
    item.setData(int(words) if words else -1000, SORT)
    return item
