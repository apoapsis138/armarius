"""A section listed as a table of rows: each chosen by its row, with its menu,
its Delete key and, where one of its cells may be changed there, a drop-down in
that cell."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..port import Act, CellPick, Entry, SectionView
from .acts import adds_of, wire_row_actions
from .choices import BoxedPick
from .picks import Picks
from .places import at
from .sections import dim_line
from .style.pieces import serif
from .style.tokens import VALUE, M, S
from .themes import Palette
from .widgets.ledgers import mark_key, rows_model, rows_view
from .widgets.rows import ENDS_APART

BROKEN = "✘"
#: What a row inside another opens with.
INSIDE, INDENT = "↳ ", "\u2003"


def row_table(
    listed: SectionView,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    adds: tuple[Act, ...] | None = None,
    depths: Sequence[int] = (),
    spaced: int = 0,
    stretch: int = 0,
) -> QWidget:
    """Its entries as rows, or what it says of having none. A row's menu ends
    with `adds`, which are the section's own acts unless given. `depths` is how
    many of the rows over it each is inside, `spaced` the room to add after
    each column but the first, and `stretch` the column with the spare room."""
    if not listed.entries and listed.empty:
        return dim_line(listed.empty, p)
    columns, choose = listed.columns, picks.chooser(listed.key)
    numeric = {columns.index(each) for each in listed.numeric_columns}
    rows = [(entry.key, _words(entry, columns)) for entry in listed.entries]
    model = rows_model(columns, rows, numeric)
    for place, depth in enumerate(depths):
        if depth:
            name = model.item(place, 0)
            name.setText(f"{INDENT * depth}{INSIDE}{name.text()}")
            name.setFont(serif(VALUE, symbols=True))
    for place, entry in enumerate(listed.entries):
        if entry.ends_apart:
            model.item(place, len(columns) - 1).setData(entry.ends_apart, ENDS_APART)
        if entry.is_over:
            for column in range(len(columns)):
                cell = model.item(place, column)
                font = cell.font()
                font.setItalic(True)
                cell.setFont(font)
        if entry.is_broken:
            name = model.item(place, 0)
            name.setForeground(QColor(p["text-error"]))
            name.setFont(serif(VALUE, symbols=True))
    view = rows_view(model, p, choose, stretch=stretch)
    for column in range(1, len(columns)):
        view.setColumnWidth(column, view.columnWidth(column) + spaced)
    view.setAccessibleName(listed.title)
    picks.listed(listed.key, partial(mark_key, view))
    boxes = {
        entry.key: _pick_in(view, place, entry, entry.pick, listed, choose, ask)
        for place, entry in enumerate(listed.entries)
        if entry.pick is not None
    }
    wire_row_actions(
        view,
        {entry.key: entry.acts for entry in listed.entries},
        adds_of(listed.acts if adds is None else adds, ask),
        ask,
        choose,
        boxes=boxes,
    )
    return at(view, listed.key)


def under_table(
    view: QTableView, adds: Sequence[tuple[str, Callable[[], object]]], step: str
) -> QWidget:
    """A table with the buttons that add to it under it, plain as a dialog's."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(S)
    column.addWidget(view)
    if adds:
        adding = QHBoxLayout()
        for words, on_click in adds:
            button = at(QPushButton(words), step, words)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(partial(_run, on_click))
            adding.addWidget(button)
        adding.addStretch(1)
        column.addLayout(adding)
    return box


def _run(on_click: Callable[[], object], _checked: bool = False) -> None:
    on_click()


def _words(entry: Entry, columns: tuple[str, ...]) -> tuple[str, ...]:
    """What its row says, less what its drop-down says over it."""
    name = f"{entry.cells[0]} {BROKEN}" if entry.is_broken else entry.cells[0]
    picked = columns.index(entry.pick.column) if entry.pick else None
    rest = (
        "" if place == picked else said
        for place, said in enumerate(entry.cells[1:], start=1)
    )
    return (name, *rest)


def _pick_in(
    view: QTableView,
    place: int,
    entry: Entry,
    pick: CellPick,
    listed: SectionView,
    choose: Callable[[str], None],
    ask: Callable[[Act], object],
) -> BoxedPick:
    """The drop-down in one row's cell, which shows what is saved until the
    change chosen in it is."""
    column = listed.columns.index(pick.column)
    labels = [each.label for each in pick.choices]
    now = labels.index(entry.cells[column])

    def come_to() -> None:
        mark_key(view, entry.key)
        choose(entry.key)

    def chosen(place: int) -> None:
        box.setCurrentIndex(now)
        if place != now:
            ask(pick.choices[place])

    box = BoxedPick(come_to)
    box.addItems(labels)
    box.setCurrentIndex(now)
    box.setAccessibleName(f"{pick.column}: {entry.cells[0]}")
    box.activated.connect(chosen)
    wide = box.sizeHint().width()
    box.setMaximumWidth(wide)
    view.setIndexWidget(view.model().index(place, column), box)
    view.setColumnWidth(column, max(view.columnWidth(column), wide + M))
    return at(box, listed.key, entry.key, pick.column)
