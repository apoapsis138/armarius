"""A form that asks the same of several things, set out as a table in its
pop-up box (`form_window.py`): a row for each thing and a column for each
question, with the headings said once."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLineEdit

from ..port import Question
from . import form_lines
from .form_fields import FormRow, mnemonic_labels

#: How wide a cell's line is, in pixels: a number and its sign.
_CELL_WIDTH = 56


def row_labels(questions: Sequence[Question], *, listing: bool) -> list[str]:
    """What each question's label says. A long list has none, and a table's
    has no shortcut letter, as it heads several fields."""
    if listing:
        return [""] * len(questions)
    if any(question.of for question in questions):
        return [question.label.replace("&", "&&") for question in questions]
    return mnemonic_labels([question.label for question in questions])


def place_rows(
    grid: QGridLayout,
    questions: Sequence[Question],
    rows: dict[str, FormRow],
    *,
    listing: bool,
) -> None:
    """Place every question's widgets, in a table where they are of one."""
    if any(question.of for question in questions):
        _place_table(grid, questions, rows)
        return
    lines = [(question, rows[question.key]) for question in questions]
    form_lines.place(grid, lines, listing=listing)


def _place_table(
    grid: QGridLayout, questions: Sequence[Question], rows: dict[str, FormRow]
) -> None:
    """Place each field in the row of what it is asked of and the column of its
    label, with the first field there giving each its heading."""
    down = list(dict.fromkeys(question.of for question in questions))
    across = list(dict.fromkeys(question.label for question in questions))
    middle = Qt.AlignmentFlag.AlignHCenter
    for question in questions:
        row = rows[question.key]
        for widget in row.widgets():
            grid.removeWidget(widget)
        row.label.hide()
        row.of.hide()
    for question in questions:
        row = rows[question.key]
        if isinstance(field := row.field.widget, QLineEdit):
            field.setFixedWidth(_CELL_WIDTH)
            field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        at, column = 2 * down.index(question.of) + 1, across.index(question.label) + 1
        grid.setColumnStretch(column, 1)
        grid.addWidget(row.cell, at, column, middle)
        grid.addWidget(row.note, at + 1, column, middle)
        # A layout shows a new widget only at the next event.
        row.cell.show()
        if grid.itemAtPosition(0, column) is None:
            grid.addWidget(row.label, 0, column, middle)
            row.label.show()
        if grid.itemAtPosition(at, 0) is None:
            grid.addWidget(row.of, at, 0)
            row.of.show()
