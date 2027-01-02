"""A form's table whose rows answer one of its questions: one is chosen by its row,
its menu or the keyboard, and where the port names one, by a button. A row may have
buttons for acts of its own there too. Where each row has a question of its own, the
same asks it, but for coming to the row, which only marks it."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, Qt
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from ..port import Act, SectionView
from .act_rows import HIGH, in_cell
from .acts import act_button, asks_for_menu, build_row_menu
from .places import at
from .sections import hint_line, plain_line
from .style.titles import chapter_title
from .style.tokens import M, S
from .themes import Palette
from .ticks_field import SHOWN
from .widgets.ledgers import KEY, mark_key, rows_model, rows_view

#: What a row's menu calls choosing it where it has no button.
_JOIN = "Join"
_STEPS = (Qt.Key.Key_Up, Qt.Key.Key_Down)
_PICKS = (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)


class PickRows(QWidget):
    """`listed`, of which only the rows `open_to` choosing can be. Choosing one
    calls `pick` with its key, and pressing one of its acts `ask` with that."""

    def __init__(
        self,
        listed: SectionView,
        open_to: frozenset[str],
        p: Palette,
        pick: Callable[[str], object],
        ask: Callable[[Act], object],
    ) -> None:
        super().__init__()
        self.listed, self.open_to = listed, open_to
        self._pick, self._ask, self.chosen = pick, ask, ""
        #: The buttons that Tab comes to after the rows.
        self.asks: list[QPushButton] = []
        self._label = listed.chosen_by or _JOIN
        named = listed.chosen_by
        columns, blank = listed.columns, ("",) * len(listed.columns)
        rows = [
            (each.key, (*each.cells, *blank[len(each.cells) :]))
            for each in listed.entries
        ]
        numeric = {columns.index(each) for each in listed.numeric_columns}
        self._model = rows_model(columns, rows, numeric)
        for place, entry in enumerate(listed.entries):
            if entry.key not in self.open_to:
                self._close(place, dim="" if named else p["dim"])
        self.view = at(
            rows_view(
                self._model,
                p,
                lambda _: None,
                # A season or the like in front of what was picked for it is short.
                stretch=int(listed.is_each_asked),
                high=HIGH,
                shown=SHOWN,
            ),
            listed.key,
        )
        self.view.setAccessibleName(listed.title)
        if not self.open_to:
            self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for column in range(1, len(columns)):
            self.view.setColumnWidth(column, self.view.columnWidth(column) + M)
        if named:
            self._add_buttons(len(columns) - 1, p)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        for words in listed.advice:
            column.addWidget(plain_line(words, p["foreground"]))
        column.addSpacing(S * bool(listed.advice))
        column.addWidget(chapter_title(listed.title, p))
        column.addWidget(self.view)
        for words in listed.notes:
            plain = listed.is_each_asked
            line = plain_line(words, p["label"]) if plain else hint_line(words, p)
            column.addWidget(line)
        self.view.installEventFilter(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu_at)
        self.view.selectionModel().selectionChanged.connect(self._came_to)
        self.show_chosen(listed.chosen)

    def _close(self, place: int, dim: str) -> None:
        for column in range(self._model.columnCount()):
            cell = self._model.item(place, column)
            cell.setFlags(Qt.ItemFlag.ItemIsSelectable)
            if dim:
                cell.setForeground(QColor(dim))

    def _add_buttons(self, column: int, p: Palette) -> None:
        wide, key = self.view.columnWidth(column), self.listed.key
        for place, entry in enumerate(self.listed.entries):
            asks = [
                act_button(act.label, p, partial(self._ask, act), key, act.in_full)
                for act in entry.acts
            ]
            self.asks += asks
            buttons = [*asks]
            if entry.key in self.open_to:
                full = f"{self._label}: {', '.join(entry.cells[:2])}"
                does = partial(self._choose, entry.key)
                button = act_button(self._label, p, does, key, full)
                # The row itself is chosen by the keyboard.
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                buttons = [button, *asks]
            if buttons:
                cell = in_cell(*buttons)
                self.view.setIndexWidget(self._model.index(place, column), cell)
                wide = max(wide, cell.sizeHint().width() + M)
        self.view.setColumnWidth(column, wide)

    def show_chosen(self, key: str) -> None:
        """Mark that row as the one chosen; none for an empty key."""
        self.chosen = key
        mark_key(self.view, key)

    def _choose(self, key: str) -> None:
        mark_key(self.view, key)
        if self.listed.is_each_asked:
            self._pick(key)

    def _came_to(self, *_: object) -> None:
        chosen = self.view.selectionModel().selectedRows()
        key = str(chosen[0].data(KEY)) if chosen else ""
        if key and key != self.chosen:
            self.chosen = key
            if not self.listed.is_each_asked:
                self._pick(key)

    def _menu_at(self, pos: QPoint) -> None:
        self._open_menu(self.view.indexAt(pos), pos)

    def _open_menu(self, index: QModelIndex, pos: QPoint) -> None:
        key = str(index.siblingAtColumn(0).data(KEY) or "")
        own = [act for x in self.listed.entries if x.key == key for act in x.acts]
        does = [(self._label, partial(self._choose, key))] * (key in self.open_to)
        if menu := build_row_menu(self.view, own, does, self._ask):
            menu.popup(self.view.viewport().mapToGlobal(pos))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        pressed = event.type() == QEvent.Type.KeyPress and watched is self.view
        if pressed and isinstance(event, QKeyEvent) and self._pressed(event):
            return True
        return super().eventFilter(watched, event)

    def _pressed(self, event: QKeyEvent) -> bool:
        """Whether that key was for a row. Coming to the table chooses none, so
        the first key that would choose or move chooses the row it is at."""
        now = self.view.currentIndex()
        if not now.isValid():
            now = self._model.index(0, 0)
        if asks_for_menu(event):
            self._open_menu(now, self.view.visualRect(now).center())
            return True
        key = str(now.siblingAtColumn(0).data(KEY) or "")
        starts = not self.view.selectionModel().hasSelection()
        if self.listed.is_each_asked:
            if event.key() in _PICKS:
                self._choose(key)
            elif starts and event.key() in _STEPS:
                mark_key(self.view, key)
            return event.key() in _PICKS or (starts and event.key() in _STEPS)
        if key in self.open_to and starts and event.key() in (*_STEPS, *_PICKS):
            self._choose(key)
            return True
        return False
