"""A record's sheet, drawn from what the core's port says of it (ADR 0051).

Every section is drawn the same way whatever it lists: its columns' names,
then a ruled line for each entry with a cell under each column and the page
it is printed on, and under an entry with a total, the terms that make it.
So an entry added to the catalog, or a section a feature adds to the port,
needs nothing here.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QGridLayout, QLabel, QScrollArea, QWidget

from ..artwork import Concept
from ..port import SectionView, SheetView
from ..rules import Breakdown
from .cards import as_written, page_header
from .style.pieces import chapter_title, scrolling_page, serif, text
from .style.tokens import HINT, LABEL, VALUE, L, S
from .themes import Palette

#: How much of the width the first column, each other and the page get.
NAME, CELL, PAGE = 3, 2, 4


def sheet_page(sheet: SheetView, p: Palette, concept: Concept) -> QScrollArea:
    """The sheet's sections one under another, each under its title and the
    number it lists; `concept` picks the icon beside the sheet's name."""
    parts = [page_header(sheet.name, sheet.subtitle, p, concept)]
    for section in sheet.sections:
        parts.append(chapter_title(f"{section.title} ({len(section.entries)})", p))
        parts.append(_section(section, p))
    return scrolling_page(p, *parts)


def _section(section: SectionView, p: Palette) -> QWidget:
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(L)
    grid.setVerticalSpacing(S)
    last = len(section.columns)
    right = Qt.AlignmentFlag.AlignRight
    for at, name in enumerate(section.columns):
        grid.addWidget(text(name, p["label"], serif(LABEL, caps=True)), 0, at)
        grid.setColumnStretch(at, CELL if at else NAME)
    grid.addWidget(text("Page", p["label"], serif(LABEL, caps=True)), 0, last, right)
    grid.setColumnStretch(last, PAGE)
    for entry in section.entries:
        grid.addWidget(_rule(p), grid.rowCount(), 0, 1, last + 1)
        row = grid.rowCount()
        for at, cell in enumerate(entry.cells):
            words = text(cell, p["foreground"], serif(VALUE, bold=at == 0))
            grid.addWidget(as_written(words), row, at)
        cited = entry.citation
        page = f"{cited.book}, p. {cited.page}" if cited is not None else ""
        where = as_written(text(page, p["label"], serif(HINT, italic=True)))
        grid.addWidget(where, row, last, right)
        if (made := entry.breakdown) is not None:
            grid.addWidget(_worked(made, p), grid.rowCount(), 0, 1, last + 1)
    if not section.entries:
        none = text("None yet.", p["dim"], serif(VALUE, italic=True))
        grid.addWidget(none, grid.rowCount(), 0, 1, last + 1)
    return box


def _rule(p: Palette) -> QLabel:
    """A line across the section, between one entry and the next: a dot of
    the theme's rule colour stretched over the width, since the app's style
    sheet leaves a plain widget's own ground undrawn."""
    dot = QPixmap(1, 1)
    dot.fill(QColor(p["rule"]))
    line = QLabel()
    line.setPixmap(dot)
    line.setScaledContents(True)
    line.setFixedHeight(1)
    return line


def _worked(made: Breakdown, p: Palette) -> QWidget:
    """Each term that makes an entry's total, with its page."""
    terms = " + ".join(
        f"{line.label} {line.amount} (p. {line.citation.page})" for line in made.lines
    )
    words = as_written(text(terms, p["label"], serif(HINT), wrap=True))
    words.setIndent(L)
    return words
