"""The field of a question that ticks rows of a table in the form itself. The
table's first column is where the ticks go."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QKeySequence, QShortcut

from ..port import Answer, Question, Ticked
from .form_fields import Field
from .sections import dim_line
from .style.tokens import M
from .themes import Palette
from .widgets.ledgers import rows_model, rows_view

#: How many rows show before the table scrolls.
_SHOWN = 8


def ticks_field(
    question: Question, said: Callable[[Answer], None], p: Palette
) -> Field:
    """A click anywhere on a row, or Space on it, ticks it or takes the tick off."""
    listed = question.listing
    assert listed is not None
    if not listed.entries:
        return Field(dim_line(listed.empty, p), lambda _question: None)
    columns, entries = listed.columns, listed.entries
    numeric = {columns.index(each) for each in listed.numeric_columns}
    words = [place for place in range(len(columns)) if place not in numeric]
    model = rows_model(columns, [(e.key, e.cells) for e in entries], numeric)
    view = rows_view(model, p, lambda _key: None, stretch=words[-1], shown=_SHOWN)
    view.setAccessibleName(listed.title)
    for column in range(1, len(columns)):
        view.setColumnWidth(column, view.columnWidth(column) + M)
    ticked: set[str] = set()

    def show(now: Question) -> None:
        nonlocal entries
        if now.listing and now.listing.entries != entries:
            entries = now.listing.entries
            newer = rows_model(columns, [(e.key, e.cells) for e in entries], numeric)
            model.setRowCount(0)
            for _ in entries:
                model.appendRow(newer.takeRow(0))
        ticked.clear()
        if isinstance(now.now, tuple):
            ticked.update(each.value for each in now.now)
        for place, entry in enumerate(entries):
            on = entry.key in ticked
            state = Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
            model.item(place, 0).setCheckState(state)
            spoken = f"{entry.alone}, {'ticked' if on else 'not ticked'}"
            model.item(place, 0).setAccessibleText(spoken)

    def turn(index: QModelIndex) -> None:
        if index.isValid():
            ticked.symmetric_difference_update({entries[index.row()].key})
            said(tuple(Ticked(value=e.key) for e in entries if e.key in ticked))

    view.clicked.connect(turn)
    space = QShortcut(QKeySequence(Qt.Key.Key_Space), view)
    space.setContext(Qt.ShortcutContext.WidgetShortcut)
    space.activated.connect(lambda: turn(view.currentIndex()))
    return Field(view, show)
