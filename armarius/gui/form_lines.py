"""Where a form's fields go in its box: a line to each question, less those that
run on from the one before, and the whole width to one asked in blocks."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout

from ..port import Question
from .form_fields import FormRow
from .style.pieces import serif
from .style.tokens import BROAD, NARROW, VALUE, WIDE, L

type Rows = Sequence[tuple[Question, FormRow]]


def width_of(questions: Sequence[Question]) -> int:
    """How wide the box that asks them is."""
    if not questions:
        return NARROW
    wide = any(each.kind == "blocks" and not each.opens for each in questions)
    return BROAD if wide else WIDE


def place(grid: QGridLayout, rows: Rows, *, listing: bool) -> None:
    """Lay `rows` out in `grid` anew. A long list has no label."""
    for _, row in rows:
        for widget in row.widgets():
            grid.removeWidget(widget)
    # The widgets of a line stay in the box, and are laid out again.
    for at in reversed(range(grid.count())):
        item = grid.itemAt(at)
        if item is not None and item.layout() is not None:
            grid.takeAt(at)
    lines: list[list[tuple[Question, FormRow]]] = []
    for question, row in rows:
        if question.runs_on and lines:
            lines[-1].append((question, row))
        else:
            lines.append([(question, row)])
    for at, line in enumerate(lines):
        (question, row), *more = line
        if question.kind == "blocks":
            grid.addWidget(row.label, 2 * at, 0, 1, 2)
            grid.addWidget(row.cell, 2 * at + 1, 0, 1, 2)
        else:
            if not listing:
                grid.addWidget(row.label, 2 * at, 0)
            if more:
                grid.addLayout(_along(line), 2 * at, 1)
            else:
                beside = 0 if listing else 1
                grid.addWidget(row.cell, 2 * at, beside, 1, 2 - beside)
            grid.addWidget(row.note, 2 * at + 1, 1)
        # A layout shows a new widget only at the next event.
        row.label.setVisible(not listing and not (more and _is_tick(row)))
        for _, each in line:
            each.cell.show()


def _is_tick(row: FormRow) -> bool:
    return isinstance(row.field.widget, QCheckBox)


def _along(line: Rows) -> QHBoxLayout:
    """The fields of one line, each tick with its label after it. What else
    runs on says what it is only to a screen reader."""
    across = QHBoxLayout()
    across.setSpacing(L)
    for place, (question, row) in enumerate(line):
        tick = row.field.widget
        if isinstance(tick, QCheckBox):
            tick.setText(row.label.text())
            tick.setFont(serif(VALUE))
        elif place:
            row.field.widget.setAccessibleName(question.label)
        across.addWidget(row.cell, 0 if _is_tick(row) else 1 if place else 3)
        if place:
            for unseen in (row.label, row.note):
                unseen.setParent(row.cell)
                unseen.hide()
    if all(_is_tick(row) for _, row in line):
        across.addStretch(1)
    return across
