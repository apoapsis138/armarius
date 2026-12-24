"""The ruled table every part of a sheet is set in."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QFrame, QGridLayout, QWidget

from ..cards import as_written
from ..style.pieces import serif, text
from ..style.tokens import LABEL, VALUE, L, S
from ..themes import Palette


def table(
    p: Palette, columns: Sequence[str], stretches: Sequence[int]
) -> tuple[QWidget, QGridLayout]:
    """A table with its columns' names, its rows yet to come."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(L)
    grid.setVerticalSpacing(S)
    for at, (name, stretch) in enumerate(zip(columns, stretches, strict=True)):
        grid.addWidget(text(name, p["label"], serif(LABEL, caps=True)), 0, at)
        grid.setColumnStretch(at, stretch)
    return box, grid


def next_row(grid: QGridLayout, across: int) -> int:
    """Rule a line under what is there; the row after it."""
    grid.addWidget(_rule(), grid.rowCount(), 0, 1, across)
    return grid.rowCount()


def value(words: str, p: Palette, *, bold: bool = False) -> QWidget:
    label = text(words, p["foreground"], serif(VALUE, bold=bold), wrap=True)
    return as_written(label)


def none_yet(p: Palette) -> QWidget:
    return text("None yet.", p["dim"], serif(VALUE, italic=True))


def _rule() -> QFrame:
    """A line across the section, between one entry and the next, in the
    theme's rule colour (style/sheet.py)."""
    line = QFrame()
    line.setObjectName("rowRule")
    line.setFixedHeight(1)
    return line
