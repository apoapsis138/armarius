"""A table of a form's whose rows answer one of its questions: one is chosen by
its row, its menu or the keyboard, and where the port names one, by a button."""

from __future__ import annotations

from collections.abc import Callable, Collection
from functools import partial

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, Qt
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..port import SectionView
from .act_rows import HIGH, LEAST
from .acts import act_button, asks_for_menu, build_row_menu
from .places import at
from .sections import hint_line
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
    calls `pick` with its key."""

    def __init__(
        self,
        listed: SectionView,
        open_to: Collection[str],
        p: Palette,
        pick: Callable[[str], object],
    ) -> None:
        super().__init__()
        self.listed, self.open_to = listed, frozenset(open_to)
        self._pick, self._chosen = pick, ""
        self._label = listed.chosen_by or _JOIN
        named = listed.chosen_by
        columns = (*listed.columns, "") if named else listed.columns
        ends = ("",) if named else ()
        rows = [(each.key, (*each.cells, *ends)) for each in listed.entries]
        numeric = {columns.index(each) for each in listed.numeric_columns}
        self._model = rows_model(columns, rows, numeric)
        for place, entry in enumerate(listed.entries):
            if entry.key not in self.open_to:
                self._close(place, dim="" if named else p["dim"])
        last = len(listed.columns) - 1
        self.view = at(
            rows_view(
                self._model,
                p,
                lambda _: None,
                stretch=last,
                high=HIGH,
                shown=SHOWN,
            ),
            listed.key,
        )
        self.view.setAccessibleName(listed.title)
        for column in range(last):
            wide = self.view.columnWidth(column) + M
            self.view.setColumnWidth(column, max(LEAST, wide))
        if named:
            self._add_buttons(last + 1, p)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        column.addWidget(chapter_title(listed.title, p))
        column.addWidget(self.view)
        for words in listed.notes:
            column.addWidget(hint_line(words, p))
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
        wide = 0
        for place, entry in enumerate(self.listed.entries):
            if entry.key not in self.open_to:
                continue
            full = f"{self._label}: {', '.join(entry.cells[:2])}"
            does = partial(self._choose, entry.key)
            button = act_button(self._label, p, does, self.listed.key, full)
            # The row itself is chosen by the keyboard.
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            cell = QWidget()
            inside = QVBoxLayout(cell)
            inside.setContentsMargins(0, 0, 0, 0)
            inside.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            self.view.setIndexWidget(self._model.index(place, column), cell)
            wide = max(wide, button.sizeHint().width())
        self.view.setColumnWidth(column, wide + M)

    def show_chosen(self, key: str) -> None:
        """Mark that row as the one chosen; none for an empty key."""
        self._chosen = key
        mark_key(self.view, key)

    def _choose(self, key: str) -> None:
        mark_key(self.view, key)

    def _came_to(self, *_: object) -> None:
        chosen = self.view.selectionModel().selectedRows()
        key = str(chosen[0].data(KEY)) if chosen else ""
        if key and key != self._chosen:
            self._chosen = key
            self._pick(key)

    def _menu_at(self, pos: QPoint) -> None:
        self._open_menu(self.view.indexAt(pos), pos)

    def _open_menu(self, index: QModelIndex, pos: QPoint) -> None:
        key = str(index.siblingAtColumn(0).data(KEY) or "")
        if key in self.open_to:
            does = [(self._label, partial(self._choose, key))]
            menu = build_row_menu(self.view, (), does, lambda _: None)
            assert menu is not None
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
        if key in self.open_to and starts and event.key() in (*_STEPS, *_PICKS):
            self._choose(key)
            return True
        return False
