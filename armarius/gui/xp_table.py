"""Arts and Abilities as a table with an experience bar to the next score,
and an Ability's mark."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QModelIndex, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QPixmap,
    QResizeEvent,
    QShowEvent,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableView,
    QToolButton,
    QTreeView,
)

from ..sheets import character as cs
from . import marks, motion
from .style.pieces import (
    data_font,
    serif,
)
from .style.pieces import heading as heading_font
from .style.tokens import DATA, HEADING, HINT, XS
from .themes import Palette
from .widgets.buttons import roll_die
from .widgets.rows import ROW_HEIGHT, XP_BAR, XP_FROM, TallRows, XpBarDelegate
from .widgets.tables import table_style as _table_style

#: An Art's symbol in a table, in pixels.
ART_SYMBOL = 20
#: Row heights of the tables.
ROW = ROW_HEIGHT
#: An Ability's mark in its row, the taller row it needs, and the mark
#: drawn large, with its engraved lines, in the panel beside the chapter.
ABILITY_MARK = 24
ABILITY_ROW = 34
ABILITY_MARK_LARGE = 64
#: An Ability table's Score column, which a chosen row's d10 sits beside.
ABILITY_SCORE = 2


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
#: memory and its row's name: what a bar that moved grows from.
_XP_DRAWN: dict[tuple[str, str], float] = {}


class XpTable(QTreeView):
    """Arts or Abilities as a table grouped under headings, the last column
    an experience bar to the next score. A row's `key` (an Art's name or
    an Ability's index) goes to `on_choose` when the row is chosen. Rows
    are `row` pixels tall, with `icon`-pixel symbols. Given a `memory`
    (whose table this is, as "character id:Abilities"), a bar that has
    moved since that table was last drawn grows to its new length when
    the table is first shown: from where it was, or from nothing for a
    score that went up."""

    def __init__(
        self,
        columns: Sequence[str],
        p: Palette,
        on_choose: Callable[[object], None],
        *,
        row: int = ROW,
        icon: int = ART_SYMBOL,
        memory: str = "",
    ) -> None:
        super().__init__()
        self.p, self.on_choose, self.row = p, on_choose, row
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
        _table_style(self, p)
        self.rows = 0
        self.selectionModel().currentRowChanged.connect(self._chosen)
        #: The chosen row's d10, if the table rolls (die_on_chosen).
        self.row_die: QToolButton | None = None
        self._die_column = 0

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
        key: object,
        cells: Sequence[QStandardItem],
        fraction: float,
        bar: str,
    ) -> None:
        cells[0].setData(key, Qt.ItemDataRole.UserRole)
        last = table_item()
        last.setData((fraction, bar), XP_BAR)
        (group or self.model_).appendRow([*cells, last])
        self.rows += 1
        self.bars.append((cells[0].text(), last, fraction))

    def finish(self) -> None:
        if self.memory:
            for name, cell, fraction in self.bars:
                drawn = _XP_DRAWN.get((self.memory, name))
                _XP_DRAWN[(self.memory, name)] = fraction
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

    def _chosen(self, current: QModelIndex, _previous: QModelIndex) -> None:
        key = current.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)
        if key is not None:
            self.on_choose(key)

    def die_on_chosen(self, roll: Callable[[object], None], column: int) -> None:
        """A d10 (roll_die) just after the chosen row's text in `column`,
        on that row only, rolling its key."""

        def press() -> None:
            key = self._chosen_key()
            if key is not None:
                roll(key)

        self.row_die = roll_die(self.p, press, self.viewport())
        self._die_column = column
        # The column keeps room for the die after its text.
        header = self.header()
        width = max(header.sectionSizeHint(column), self.sizeHintForColumn(column))
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(column, width + self.row_die.width() + XS)
        self.selectionModel().currentRowChanged.connect(self._place_die)
        header.sectionResized.connect(self._place_die)
        # Folding a group moves the rows under it, or hides the chosen one.
        self.expanded.connect(self._place_die)
        self.collapsed.connect(self._place_die)

    def _chosen_key(self) -> object:
        return self.currentIndex().siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)

    def _place_die(self, *_args: object) -> None:
        die = self.row_die
        if die is None:
            return
        cell = self.currentIndex().siblingAtColumn(self._die_column)
        rect = self.visualRect(cell)
        if self._chosen_key() is None or not rect.isValid():
            # No row chosen, or its group folded away.
            die.hide()
            return
        font = cell.data(Qt.ItemDataRole.FontRole)
        words = QFontMetrics(font if isinstance(font, QFont) else self.font())
        # The score is centred in its cell: the die goes just after it.
        after = rect.center().x() + words.horizontalAdvance(str(cell.data() or "")) // 2
        die.move(after + XS, rect.top() + (rect.height() - die.height()) // 2)
        die.show()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._place_die()


def score_item(score: str) -> QStandardItem:
    font = data_font(DATA)
    font.setBold(True)
    item = table_item(score, font=font)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


def xp_words(xp: int, next_xp: int) -> str:
    return f"{xp} / {next_xp} xp"


def ability_view(
    rows: Sequence[cs.AbilityRow],
    p: Palette,
    show: Callable[[object], None],
    *,
    category: Callable[[cs.AbilityRow], str] | None = None,
    memory: str = "",
    roll: Callable[[object], None] | None = None,
) -> XpTable:
    """Abilities as a table grouped by category, each with its mark,
    specialty, score and experience; choosing one calls `show` with its
    index. `category` gives the Ability category a row's mark falls back
    to, when rows are grouped under other headings (a tradition's Arts).
    With a `roll`, the chosen row has a d10 beside its score, rolling
    its index."""
    table = XpTable(
        ["Ability", "Specialty", "Score", "Experience"],
        p,
        show,
        row=ABILITY_ROW,
        icon=ABILITY_MARK,
        memory=memory,
    )
    groups: dict[str, QStandardItem] = {}
    for row in rows:
        if row.category not in groups:
            groups[row.category] = table.group(row.category)
        specialty = table_item(row.specialty, font=serif(HINT, italic=True))
        specialty.setForeground(QBrush(QColor(p["label"])))
        name = table_item(row.name)
        kind = category(row) if category is not None else row.category
        name.setIcon(ability_icon(row.name, kind, p))
        table.add(
            groups[row.category],
            row.index,
            [name, specialty, score_item(row.score)],
            row.fraction,
            xp_words(row.xp, row.next_xp),
        )
    table.finish()
    if roll is not None:
        table.die_on_chosen(roll, ABILITY_SCORE)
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
