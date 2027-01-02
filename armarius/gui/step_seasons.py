"""A step of the Creation Worksheet planned season by season: the switch that plans
it so, and its seasons folded into their years."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Final

from PySide6.QtCore import QModelIndex
from PySide6.QtGui import QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTreeView,
    QWidget,
)

from ..port import Act, Entry, SectionView, StepSeasons
from .acts import act_switch, list_buttons, table_section, wire_listed_view
from .picks import Picks
from .places import at
from .plain_text import set_plain_tooltip
from .sections import hint_line
from .style.pieces import data_font, serif, text
from .style.tokens import DATA, HINT, VALUE, S
from .themes import Palette
from .widgets.ledgers import KEY, mark_key, on_choosing, table_style
from .widgets.rows import ROW_HEIGHT, TallRows
from .widgets.switches import OFF, ON, ON_OFF_TONES
from .xp_table import fit_height

_YEAR, _ACTIVITY, _SUBJECT = 0, 2, 3
_BROKEN: Final = "✘"
_ADVISED: Final = "☞"


def season_switch(
    step: str, seasons: StepSeasons, p: Palette, ask: Callable[[Act], object]
) -> QWidget:
    """The switch, its name, and the page of its rule or why it can't be moved."""
    act, state = seasons.switch, ON if seasons.is_on else OFF
    switch = at(act_switch(act, state, ON_OFF_TONES, p, ask), step, act.label)
    switch.setAccessibleName(f"{act.in_full or act.label}: {state}")
    switch.setAccessibleDescription(act.why_not)
    switch.setEnabled(not act.why_not)
    set_plain_tooltip(switch, "")
    name = text(act.label, p["foreground"], serif(VALUE))
    switch.beside(name)
    row = QHBoxLayout(box := QWidget())
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(S)
    row.addWidget(switch)
    row.addWidget(name)
    row.addWidget(text(seasons.cited, p["label"], serif(HINT, italic=True)))
    row.addWidget(hint_line(act.why_not, p), 1)
    return box


@dataclass(frozen=True, slots=True)
class SeasonParts:
    """What a step shows of its seasons: under its heading, the `top` and the
    `table`, with the heading's `buttons`, and the section `apart` from them that
    lists seasons the step isn't planned by."""

    top: list[QWidget]
    table: list[QWidget]
    buttons: list[QPushButton]
    apart: list[QWidget]


def season_parts(
    step: str,
    seasons: StepSeasons,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    opened: set[str],
) -> SeasonParts:
    """The switch and the seasons of the step of that key. `opened` holds the keys of
    the years that are open."""
    shown = SeasonParts([season_switch(step, seasons, p, ask)], [], [], [])
    span = [hint_line(seasons.span, p)] if seasons.span else []
    if (listed := seasons.listed) is None:
        return shown
    tree = at(SeasonsTree(listed, p, picks, ask, opened), listed.key)
    if seasons.is_on:
        shown.top.extend(span)
        shown.table.append(tree)
        shown.buttons.extend(list_buttons(listed, p, picks, ask, listed.entry_acts))
    else:
        shown.apart.append(
            table_section(
                listed, p, picks, ask, *span, tree, title=seasons.switch.label
            )
        )
    return shown


class SeasonsTree(QTreeView):
    """Each year as a row that opens on its seasons. `opened` holds the keys of the
    years that are open, and is kept so as they are opened and folded."""

    def __init__(
        self,
        listed: SectionView,
        p: Palette,
        picks: Picks,
        ask: Callable[[Act], object],
        opened: set[str],
    ) -> None:
        super().__init__()
        self._p, self._opened = p, opened
        self._model = QStandardItemModel(0, len(listed.columns))
        self._model.setHorizontalHeaderLabels(list(listed.columns))
        years: dict[str, QStandardItem] = {}
        for entry in listed.entries:
            cells = self._cells(entry)
            if entry.group:
                years[entry.group].appendRow(cells)
            else:
                years[entry.key] = cells[0]
                self._model.appendRow(cells)
        self.setModel(self._model)
        self.setItemDelegate(TallRows())
        self.setUniformRowHeights(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAccessibleName(listed.title)
        table_style(self, p)
        header = self.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        for column in (_ACTIVITY, _SUBJECT):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        for key, year in years.items():
            self.setExpanded(year.index(), key in opened)
        self.expanded.connect(partial(self._folds, True))
        self.collapsed.connect(partial(self._folds, False))
        self._fit()
        on_choosing(self, picks.chooser(listed.key))
        picks.listed(listed.key, partial(mark_key, self))
        wire_listed_view(self, listed, picks, ask)

    def _cells(self, entry: Entry) -> list[QStandardItem]:
        cells = [QStandardItem(words) for words in entry.cells]
        marked = _ACTIVITY if entry.group else _YEAR
        for column, cell in enumerate(cells):
            cell.setEditable(False)
            cell.setFont(data_font(DATA) if column else serif(VALUE))
            set_plain_tooltip(cell, cell.text())
        cells[_YEAR].setData(entry.key, KEY)
        if entry.is_broken:
            cells[_YEAR].setForeground(QColor(self._p["text-error"]))
            cells[marked].setText(f"{cells[marked].text()} {_BROKEN}")
            cells[_YEAR].setFont(serif(VALUE, symbols=True))
        elif entry.is_advised:
            cells[marked].setText(f"{cells[marked].text()} {_ADVISED}")
            cells[marked].setFont(serif(VALUE, symbols=True))
        return cells

    def _folds(self, opens: bool, index: QModelIndex) -> None:
        key = str(index.siblingAtColumn(_YEAR).data(KEY))
        if opens:
            self._opened.add(key)
        else:
            self._opened.discard(key)
        self._fit()

    def _fit(self) -> None:
        rows = self._model.rowCount()
        for row in range(rows):
            year = self._model.item(row)
            if self.isExpanded(year.index()):
                rows += year.rowCount()
        fit_height(self, rows, ROW_HEIGHT)
