"""How the creation of a character still being made stands."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from ...catalog import DE_BOOK, Citation
from ...port import CreationView
from ..cards import as_written
from ..style.pieces import chapter_title, serif, text
from ..style.tokens import HINT, VALUE
from ..themes import Palette
from .acts import Ask, act_button, beside, in_a_row
from .table import next_row, none_yet, table, value


def creation_part(creation: CreationView, p: Palette, ask: Ask) -> list[QWidget]:
    """How each creation step stands, then the ledger of what was bought."""
    heading = chapter_title("Creation", p)
    if creation.acts:
        heading = beside(
            heading, *(act_button(each, ask, main=True) for each in creation.acts)
        )
    steps, standing = table(p, ("Step", "How It Stands", "Page"), (3, 9, 2))
    for check in creation.steps:
        row = next_row(standing, 3)
        ink = p["text-error"] if check.mark == "✘" else p["foreground"]
        stands = text(
            f"{check.mark} {check.words}",
            ink,
            serif(VALUE, symbols=True),
            wrap=True,
        )
        standing.addWidget(value(check.step, p, bold=True), row, 0)
        standing.addWidget(as_written(stands), row, 1)
        page = text(_printed(check.citation), p["label"], serif(HINT, italic=True))
        standing.addWidget(page, row, 2)
    ledger, lines = table(p, ("Bought", "From", "Experience", ""), (4, 3, 3, 3))
    for line in creation.ledger:
        row = next_row(lines, 4)
        lines.addWidget(value(line.bought, p, bold=True), row, 0)
        lines.addWidget(value(line.source, p), row, 1)
        lines.addWidget(value(line.amount, p), row, 2)
        if line.acts:
            buttons = in_a_row(*(act_button(each, ask) for each in line.acts))
            lines.addWidget(buttons, row, 3, Qt.AlignmentFlag.AlignRight)
    if not creation.ledger:
        lines.addWidget(none_yet(p), lines.rowCount(), 0, 1, 4)
    bought = chapter_title(f"Creation Ledger ({len(creation.ledger)})", p)
    return [heading, steps, bought, ledger]


def _printed(cited: Citation) -> str:
    """Where a step is printed, the core book's by its short name."""
    book = "DE" if cited.book == DE_BOOK else f"{cited.book},"
    return f"{book} p. {cited.page}"
