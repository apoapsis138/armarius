"""Arts and Abilities as a table with an experience bar to the next score,
and an Ability's mark."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QPixmap,
    QShowEvent,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableView,
    QTreeView,
)

from ..port import Entry, Group, SectionView
from . import marks, motion
from .style.pieces import (
    data_font,
    serif,
)
from .style.pieces import heading as heading_font
from .style.tokens import DATA, HEADING, HINT, VALUE
from .themes import Palette
from .widgets.ledgers import KEY, art_icon, on_choosing, table_style
from .widgets.rows import ROW_HEIGHT, XP_BAR, XP_FROM, TallRows, XpBarDelegate

#: An Art's symbol in a table, in pixels.
ART_SYMBOL = 20
#: Row heights of the tables.
ROW = ROW_HEIGHT
#: An Ability's mark in its row, the taller row it needs, and the mark
#: drawn large, with its engraved lines, in the panel beside the chapter.
ABILITY_MARK = 24
ABILITY_ROW = 34
ABILITY_MARK_LARGE = 64


def fit_height(view: QAbstractItemView, rows: int, row: int = ROW) -> None:
    """Show every row, so the chapter scrolls rather than the table."""
    header = view.horizontalHeader() if isinstance(view, QTableView) else None
    if isinstance(view, QTreeView):
        header = view.header()
    top = header.sizeHint().height() if header is not None else 0
    view.setFixedHeight(rows * row + top + 2 * view.frameWidth() + 2)
    view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)


def table_item(words: str = "", *, font: QFont | None = None) -> QStandardItem:
    item = QStandardItem(words)
    item.setEditable(False)
    if font is not None:
        item.setFont(font)
    return item


#: How far each experience bar reached when last drawn, by its table's
#: memory and its row's key: what a bar that moved grows from.
_XP_DRAWN: dict[tuple[str, str], float] = {}


class XpTable(QTreeView):
    """Arts or Abilities as a table grouped under headings, the last column
    an experience bar to the next score. A row's key goes to `on_choose`
    when the row is chosen. Rows are `row` pixels tall, with `icon`-pixel
    symbols. Given a `memory` (whose table this is, as "character
    id:Abilities"), a bar that has moved since that table was last drawn
    grows to its new length when the table is first shown: from where it
    was, or from nothing for a score that went up."""

    def __init__(
        self,
        columns: Sequence[str],
        p: Palette,
        on_choose: Callable[[str], None],
        *,
        row: int = ROW,
        icon: int = ART_SYMBOL,
        memory: str = "",
    ) -> None:
        super().__init__()
        self.p, self.row = p, row
        self.memory = memory
        self.bars: list[tuple[str, QStandardItem, float]] = []
        self.grows = False
        self.model_ = QStandardItemModel(0, len(columns))
        self.model_.setHorizontalHeaderLabels(list(columns))
        self.setModel(self.model_)
        self.setItemDelegate(TallRows(row))
        self.xp_bars = XpBarDelegate(p, row)
        self.setItemDelegateForColumn(len(columns) - 1, self.xp_bars)
        self.setRootIsDecorated(False)
        self.setIndentation(10)
        self.setUniformRowHeights(True)
        self.setIconSize(QSize(icon, icon))
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table_style(self, p)
        self.rows = 0
        on_choosing(self, on_choose)

    def group(self, title: str) -> QStandardItem:
        head = table_item(title, font=heading_font(HEADING, self.p, caps=True))
        head.setForeground(QBrush(QColor(self.p["heading"])))
        head.setSelectable(False)
        self.model_.appendRow(head)
        self.setFirstColumnSpanned(self.model_.rowCount() - 1, self.rootIndex(), True)
        self.rows += 1
        return head

    def add(
        self,
        group: QStandardItem | None,
        key: str,
        cells: Sequence[QStandardItem],
        bar: tuple[float, str] | None,
    ) -> None:
        """Add a row to `group`, or to none; `bar` is how far its experience
        reaches and what it says, None where no experience buys it."""
        cells[0].setData(key, KEY)
        last = table_item()
        (group or self.model_).appendRow([*cells, last])
        self.rows += 1
        if bar is not None:
            last.setData(bar, XP_BAR)
            self.bars.append((key, last, bar[0]))

    def finish(self) -> None:
        if self.memory:
            for key, cell, fraction in self.bars:
                drawn = _XP_DRAWN.get((self.memory, key))
                _XP_DRAWN[(self.memory, key)] = fraction
                if drawn is not None and drawn != fraction:
                    cell.setData(drawn if fraction > drawn else 0.0, XP_FROM)
                    self.grows = True
        self.expandAll()
        header = self.header()
        for column in range(self.model_.columnCount() - 1):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(
            self.model_.columnCount() - 1, QHeaderView.ResizeMode.Stretch
        )
        header.setStretchLastSection(True)
        fit_height(self, self.rows, self.row)

    def sizeHintForRow(self, row: int) -> int:
        return self.row

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self.grows:
            self.grows = False
            motion.tween(self, self._grow, motion.SLOW, name="grow")

    def _grow(self, value: float) -> None:
        self.xp_bars.at = value
        self.viewport().update()


def score_item(score: str) -> QStandardItem:
    font = data_font(DATA)
    font.setBold(True)
    item = table_item(score, font=font)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


def _bar(entry: Entry) -> tuple[float, str] | None:
    """An entry's experience bar: how far along it is, and what it says."""
    return None if entry.progress is None else (entry.progress, entry.cells[-1])


def ability_view(
    section: SectionView, p: Palette, choose: Callable[[str], None], memory: str
) -> XpTable:
    """Abilities as a table under the section's headings, each with its mark,
    specialty, score and experience; choosing one calls `choose` with its
    key."""
    table = XpTable(
        section.columns, p, choose, row=ABILITY_ROW, icon=ABILITY_MARK, memory=memory
    )
    table.setAccessibleName(section.title)
    italic = serif(HINT, italic=True)
    for group in (*section.groups, None):
        entries = [
            e for e in section.entries if e.group == (group.key if group else "")
        ]
        head = table.group(group.title) if group and entries else None
        for entry in entries:
            name = table_item(entry.cells[0])
            if group is not None:
                name.setIcon(ability_icon(entry.cells[0], group.title, p))
            _, specialty, score, *_ = (*entry.cells, entry.note, "", "")
            told = table_item(specialty, font=italic)
            told.setForeground(QBrush(QColor(p["label"])))
            table.add(head, entry.key, [name, told, score_item(score)], _bar(entry))
    table.finish()
    return table


def grouped_names(
    section: SectionView, p: Palette, choose: Callable[[str], None]
) -> XpTable:
    """A section of one column under its headings, which no experience buys;
    choosing an entry calls `choose` with its key."""
    table = XpTable([*section.columns, ""], p, choose)
    table.setAccessibleName(section.title)
    for group in section.groups:
        head = table.group(group.title)
        for entry in section.entries:
            if entry.group == group.key:
                name = table_item(entry.cells[0], font=serif(VALUE))
                table.add(head, entry.key, [name], None)
    table.finish()
    return table


def art_view(
    section: SectionView,
    group: Group,
    p: Palette,
    choose: Callable[[str], None],
    memory: str,
) -> XpTable:
    """One group of the Arts as a table, each with its symbol, score and
    experience."""
    table = XpTable([group.title, *section.columns[1:]], p, choose, memory=memory)
    table.setAccessibleName(f"{section.title}: {group.title}")
    for entry in section.entries:
        if entry.group == group.key and entry.art is not None:
            name = table_item(entry.cells[0], font=serif(VALUE, italic=True))
            name.setIcon(art_icon(entry.art, p, ART_SYMBOL))
            table.add(None, entry.key, [name, score_item(entry.cells[1])], _bar(entry))
    table.finish()
    return table


def ability_icon(name: str, category: str, p: Palette) -> QIcon:
    """An Ability's mark as its row shows it, untinted when chosen."""
    mark = marks.pixmap(name, category, p["foreground"], ABILITY_MARK)
    icon = QIcon(mark)
    icon.addPixmap(mark, QIcon.Mode.Selected)
    return icon


def ability_mark(name: str, category: str, p: Palette) -> QPixmap:
    """An Ability's mark as the panel beside the chapter shows it."""
    return marks.pixmap(name, category, p["heading"], ABILITY_MARK_LARGE)
