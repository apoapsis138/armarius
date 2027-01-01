"""A form that asks the same of several things, set out as a table in its
pop-up box (`form_window.py`): a row for each thing and a column for each
question, with the headings said once."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLineEdit, QWidget

from ..port import Question
from . import form_lines
from .form_fields import FormRow, mnemonic_labels
from .quick_toggles import QUICK_HINT, QuickTick, ToggleSwitch, tick_chosen
from .sections import hint_line
from .sheet_parts import subheading
from .style.pieces import serif, text
from .style.tokens import LABEL
from .themes import Palette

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
    p: Palette,
    *,
    listing: bool,
) -> None:
    """Place every question's widgets, in a table where they are of one."""
    if any(question.quick for question in questions):
        _place_switches(grid, questions, rows, p)
        return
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


def _place_switches(
    grid: QGridLayout,
    questions: Sequence[Question],
    rows: dict[str, FormRow],
    p: Palette,
) -> None:
    """Place a switch to a line under the heading of its group, its tick in a
    column after it, and then what is asked in blocks."""
    ticks: list[QuickTick] = []
    held = {widget for row in rows.values() for widget in row.widgets()}
    for question in questions:
        row = rows[question.key]
        row.label.hide()
        if isinstance(field := row.field.widget, ToggleSwitch) and field.quick:
            ticks.append(field.quick)
    _clear(grid, held.union(ticks))
    lines: list[tuple[QWidget, ...]] = []
    group, middle = "", Qt.AlignmentFlag.AlignHCenter
    for question in questions:
        row = rows[question.key]
        heading = question.group or question.label
        if heading != group:
            group = heading
            over = ("Now", "Quick") if not lines else ()
            caps = serif(LABEL, caps=True)
            names = (text(word, p["label"], caps) for word in over)
            lines.append((subheading(heading, p), *names))
        if isinstance(field := row.field.widget, ToggleSwitch) and field.quick:
            lines.append((row.of, row.cell, field.quick))
        else:
            lines.append((row.cell,))
    lines.append((hint_line(QUICK_HINT, p),))
    for at, line in enumerate(lines):
        for column, widget in enumerate(line):
            if len(line) == 1:
                grid.addWidget(widget, at, 0, 1, 3)
            elif column:
                # The switches are in line whatever is said after each.
                left = isinstance(widget, ToggleSwitch)
                side = Qt.AlignmentFlag.AlignLeft if left else middle
                grid.addWidget(widget, at, column, side)
            else:
                grid.addWidget(widget, at, 0)
            widget.show()  # else a layout shows it only at the next event
    for column, stretch in enumerate((1, 0, 0)):
        grid.setColumnStretch(column, stretch)
    tick_chosen(ticks)


def _clear(grid: QGridLayout, held: set[QWidget]) -> None:
    """Empty `grid`, and be rid of what is in it but `held`."""
    while (item := grid.takeAt(0)) is not None:
        widget = item.widget()
        if widget is not None and widget not in held:
            widget.hide()
            widget.deleteLater()
