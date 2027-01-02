"""Where a form's fields go in its box: a line to each question, less those that
run on from the one before, and the whole width to one asked in blocks."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QWidget

from ..port import Asked, Question
from .form_fields import FormRow
from .style.pieces import serif
from .style.titles import chapter_title
from .style.tokens import BROAD, NARROW, VALUE, WIDE, L
from .themes import Palette

type Rows = Sequence[tuple[Question, FormRow]]


def width_of(asked: Asked) -> int:
    """How wide the box that asks it is."""
    questions = asked.questions
    if not questions:
        return WIDE if asked.to_settle else NARROW
    wide = any(each.kind == "blocks" and not each.opens for each in questions)
    wide = wide or any(each.is_each_asked for each in asked.tables)
    return BROAD if wide else WIDE


def clear(grid: QGridLayout, held: set[QWidget]) -> None:
    """Empty `grid`, and be rid of what is in it but `held`."""
    while (item := grid.takeAt(0)) is not None:
        widget = item.widget()
        if widget is not None and widget not in held:
            widget.hide()
            widget.deleteLater()


def place(grid: QGridLayout, rows: Rows, p: Palette, *, listing: bool) -> None:
    """Lay `rows` out in `grid` anew, under the headings they have. A long list
    has no label."""
    # A question's own widgets stay in the box, so that what is typed in one and
    # where the keyboard is are kept.
    clear(grid, {widget for _, row in rows for widget in row.widgets()})
    lines: list[list[tuple[Question, FormRow]]] = []
    for question, row in rows:
        if question.runs_on and lines:
            lines[-1].append((question, row))
        else:
            lines.append([(question, row)])
    at = -2
    for line in lines:
        (question, row), *more = line
        at += 2
        if question.heading:
            over = chapter_title(question.heading, p)
            grid.addWidget(over, at, 0, 1, 2)
            over.show()
            at += 1
        if question.kind in {"blocks", "ticks"}:
            grid.addWidget(row.label, at, 0, 1, 2)
            grid.addWidget(row.cell, at + 1, 0, 1, 2)
        else:
            if not listing:
                grid.addWidget(row.label, at, 0)
            if more:
                grid.addLayout(_along(line), at, 1)
            else:
                beside = 0 if listing else 1
                grid.addWidget(row.cell, at, beside, 1, 2 - beside)
            grid.addWidget(row.note, at + 1, 1)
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
