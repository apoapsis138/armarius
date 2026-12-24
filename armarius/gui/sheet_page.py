"""A record's sheet, drawn from what the core's port says of it (ADR 0051).

Every section is drawn the same way whatever it lists: its columns' names,
then a ruled line for each entry with a cell under each column and the page
it is printed on, and under an entry with a total, the terms that make it.
So an entry added to the catalog, or a section a feature adds to the port,
needs nothing here.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QWidget,
)

from ..artwork import Concept
from ..catalog import DE_BOOK, Citation
from ..port import Act, CreationView, SectionView, SheetView
from ..rules import Breakdown
from .cards import as_written, page_header
from .style.pieces import chapter_title, scrolling_page, serif, text
from .style.tokens import HINT, LABEL, VALUE, L, S
from .themes import Palette

#: How much of the width the first column, each other and the page get.
NAME, CELL, PAGE = 3, 2, 4


def sheet_page(
    sheet: SheetView, p: Palette, concept: Concept, ask: Callable[[Act], None]
) -> QScrollArea:
    """The sheet's sections one under another, each under its title and the
    number it lists, with how its creation stands above them; `concept` picks
    the icon beside the sheet's name. Each act the sheet holds is a button
    that has `ask` ask its form."""
    parts = [page_header(sheet.name, sheet.subtitle, p, concept)]
    if sheet.creation is not None:
        parts += _creation(sheet.creation, p, ask)
    for section in sheet.sections:
        parts.append(chapter_title(f"{section.title} ({len(section.entries)})", p))
        parts.append(_section(section, p))
    return scrolling_page(p, *parts)


def _creation(
    creation: CreationView, p: Palette, ask: Callable[[Act], None]
) -> list[QWidget]:
    """How each creation step stands, then the ledger of what was bought."""
    heading = chapter_title("Creation", p)
    if creation.acts:
        heading = _beside(
            heading, *(_act(each, ask, main=True) for each in creation.acts)
        )
    steps, table = _table(p, ("Step", "How It Stands", "Page"), (3, 9, 2))
    for check in creation.steps:
        row = _next_row(table, 3)
        ink = p["text-error"] if check.mark == "✘" else p["foreground"]
        stands = text(
            f"{check.mark} {check.words}",
            ink,
            serif(VALUE, symbols=True),
            wrap=True,
        )
        table.addWidget(_value(check.step, p, bold=True), row, 0)
        table.addWidget(as_written(stands), row, 1)
        page = text(_printed(check.citation), p["label"], serif(HINT, italic=True))
        table.addWidget(page, row, 2)
    ledger, lines = _table(p, ("Bought", "From", "Experience", ""), (4, 3, 3, 3))
    for line in creation.ledger:
        row = _next_row(lines, 4)
        lines.addWidget(_value(line.bought, p, bold=True), row, 0)
        lines.addWidget(_value(line.source, p), row, 1)
        lines.addWidget(_value(line.amount, p), row, 2)
        if line.acts:
            buttons = _in_a_row(*(_act(each, ask) for each in line.acts))
            lines.addWidget(buttons, row, 3, Qt.AlignmentFlag.AlignRight)
    if not creation.ledger:
        lines.addWidget(_none(p), lines.rowCount(), 0, 1, 4)
    bought = chapter_title(f"Creation Ledger ({len(creation.ledger)})", p)
    return [heading, steps, bought, ledger]


def _printed(cited: Citation) -> str:
    """Where a step is printed, the core book's by its short name."""
    book = "DE" if cited.book == DE_BOOK else f"{cited.book},"
    return f"{book} p. {cited.page}"


def _beside(heading: QWidget, *buttons: QPushButton) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(heading, 1)
    for button in buttons:
        row.addWidget(button, 0, Qt.AlignmentFlag.AlignBottom)
    return box


def _in_a_row(*buttons: QPushButton) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    for button in buttons:
        row.addWidget(button)
    return box


def _act(act: Act, ask: Callable[[Act], None], *, main: bool = False) -> QPushButton:
    button = QPushButton(act.label)
    button.setObjectName("edit")
    button.setProperty("main", main)
    if act.in_full:
        button.setAccessibleName(act.in_full)
    button.clicked.connect(lambda _checked=False: ask(act))
    return button


def _table(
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


def _next_row(grid: QGridLayout, across: int) -> int:
    """Rule a line under what is there; the row after it."""
    grid.addWidget(_rule(), grid.rowCount(), 0, 1, across)
    return grid.rowCount()


def _value(words: str, p: Palette, *, bold: bool = False) -> QWidget:
    label = text(words, p["foreground"], serif(VALUE, bold=bold), wrap=True)
    return as_written(label)


def _none(p: Palette) -> QWidget:
    return text("None yet.", p["dim"], serif(VALUE, italic=True))


def _section(section: SectionView, p: Palette) -> QWidget:
    last = len(section.columns)
    right = Qt.AlignmentFlag.AlignRight
    stretches = (NAME, *(CELL,) * (last - 1), PAGE)
    box, grid = _table(p, (*section.columns, "Page"), stretches)
    head = grid.itemAtPosition(0, last)
    assert head is not None
    head.setAlignment(right)
    for entry in section.entries:
        row = _next_row(grid, last + 1)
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
        grid.addWidget(_none(p), grid.rowCount(), 0, 1, last + 1)
    return box


def _rule() -> QFrame:
    """A line across the section, between one entry and the next, in the
    theme's rule colour (style/sheet.py)."""
    line = QFrame()
    line.setObjectName("rowRule")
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
