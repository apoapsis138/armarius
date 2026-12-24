"""A sheet's sections: each its columns' names, then a ruled line for each entry
with a cell under each column and the page it is printed on, and under an entry
with a total, the terms that make it."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from ...port import SectionView
from ...rules import Breakdown
from ..cards import as_written
from ..style.pieces import chapter_title, serif, text
from ..style.tokens import HINT, VALUE, L
from ..themes import Palette
from .table import next_row, none_yet, table

#: How much of the width the first column, each other and the page get.
NAME, CELL, PAGE = 3, 2, 4


def section_part(section: SectionView, p: Palette) -> list[QWidget]:
    """The section under its title and the number it lists."""
    title = chapter_title(f"{section.title} ({len(section.entries)})", p)
    return [title, _section(section, p)]


def _section(section: SectionView, p: Palette) -> QWidget:
    last = len(section.columns)
    right = Qt.AlignmentFlag.AlignRight
    stretches = (NAME, *(CELL,) * (last - 1), PAGE)
    box, grid = table(p, (*section.columns, "Page"), stretches)
    head = grid.itemAtPosition(0, last)
    assert head is not None
    head.setAlignment(right)
    for entry in section.entries:
        row = next_row(grid, last + 1)
        for at, cell in enumerate(entry.cells):
            words = text(cell, p["foreground"], serif(VALUE, bold=at == 0))
            grid.addWidget(as_written(words), row, at)
        if entry.note:
            note = as_written(text(entry.note, p["foreground"], serif(VALUE)))
            at = len(entry.cells)
            grid.addWidget(note, row, at, 1, last - at)
        cited = entry.citation
        page = f"{cited.book}, p. {cited.page}" if cited is not None else ""
        where = as_written(text(page, p["label"], serif(HINT, italic=True)))
        grid.addWidget(where, row, last, right)
        if (made := entry.breakdown) is not None:
            grid.addWidget(_worked(made, p), grid.rowCount(), 0, 1, last + 1)
    if not section.entries:
        grid.addWidget(none_yet(p), grid.rowCount(), 0, 1, last + 1)
    return box


def _worked(made: Breakdown, p: Palette) -> QWidget:
    """Each term that makes an entry's total, with its page."""
    terms = " + ".join(
        f"{line.label} {line.amount} (p. {line.citation.page})" for line in made.lines
    )
    words = as_written(text(terms, p["label"], serif(HINT), wrap=True))
    words.setIndent(L)
    return words
