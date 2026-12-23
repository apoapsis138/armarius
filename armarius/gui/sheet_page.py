"""A record's sheet, drawn from what the core's port says of it (ADR 0051).

Every section is drawn the same way whatever it lists: a row for each entry
with its name, its value and the page it is printed on, and under a row with
a total, the terms that make it. So an entry added to the catalog, or a
section a feature adds to the port, needs nothing here.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ..artwork import Concept
from ..port import Entry, SectionView, SheetView
from ..rules import Breakdown
from .cards import as_written, page_header
from .style.pieces import Card, chapter_title, scrolling_page, serif, text
from .style.tokens import HINT, LABEL, VALUE, XS, L, M, S
from .themes import Palette


def sheet_page(sheet: SheetView, p: Palette, concept: Concept) -> QScrollArea:
    """The sheet's sections one under another, each under its title and the
    number it lists; `concept` picks the icon beside the sheet's name."""
    parts = [page_header(sheet.name, sheet.subtitle, p, concept)]
    for section in sheet.sections:
        parts.append(chapter_title(f"{section.title} ({len(section.entries)})", p))
        parts.append(_section(section, p))
    return scrolling_page(p, *parts)


def _section(section: SectionView, p: Palette) -> QWidget:
    card = Card(p, pad=M)
    card.column.setSpacing(S)
    for entry in section.entries:
        card.column.addLayout(_row(entry, p))
        if (made := entry.breakdown) is not None:
            card.column.addLayout(_worked(entry.total_name, made, p))
    if not section.entries:
        card.column.addWidget(text("None yet.", p["dim"], serif(VALUE, italic=True)))
    return card


def _row(entry: Entry, p: Palette) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(L)
    name = text(entry.label, p["foreground"], serif(VALUE, bold=True))
    row.addWidget(as_written(name), 2)
    row.addWidget(as_written(text(entry.value, p["foreground"], serif(VALUE))), 1)
    cited = entry.citation
    page = f"{cited.book}, p. {cited.page}" if cited is not None else ""
    where = as_written(text(page, p["label"], serif(HINT, italic=True)))
    row.addWidget(where, 3, Qt.AlignmentFlag.AlignRight)
    return row


def _worked(total_name: str, made: Breakdown, p: Palette) -> QVBoxLayout:
    """An entry's total, then each term that makes it with its page."""
    terms = " + ".join(
        f"{line.label} {line.amount} (p. {line.citation.page})" for line in made.lines
    )
    total = f"{total_name} {made.total}"
    inner = QVBoxLayout()
    inner.setContentsMargins(L, 0, 0, XS)
    inner.setSpacing(0)
    inner.addWidget(as_written(text(total, p["foreground"], serif(LABEL, caps=True))))
    inner.addWidget(as_written(text(terms, p["label"], serif(HINT), wrap=True)))
    return inner
