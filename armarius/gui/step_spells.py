"""The starting spells on a Creation Worksheet step, each beside the highest
level it may be, with what is wrong with one in red."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..markup import escape
from ..port import Act, SectionView
from .acts import table_section, wire_row_actions
from .picks import Picks
from .places import at
from .row_tables import under_table
from .sections import dim_line
from .sheet_parts import TextBlock
from .style.pieces import serif
from .style.tokens import VALUE, S
from .themes import Palette
from .widgets.ledgers import mark_key, rows_model, rows_view

#: Where the level and the limit are, and what is wrong.
_FIGURES, _WRONG = (2, 3), 4


def spells_part(
    listed: SectionView, p: Palette, picks: Picks, ask: Callable[[Act], object]
) -> QWidget:
    """The spells under their heading, and what adds more under them."""
    adds = [(act.label, partial(ask, act)) for act in listed.acts]
    if not listed.entries and listed.empty:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        column.addWidget(dim_line(listed.empty, p))
        if adds:
            row = QHBoxLayout()
            for words, on_click in adds:
                button = at(QPushButton(words), listed.key, words)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _checked=False, fn=on_click: fn())
                row.addWidget(button)
            row.addStretch(1)
            column.addLayout(row)
        return table_section(replace(listed, acts=()), p, picks, ask, box)
    rows = [(entry.key, entry.cells) for entry in listed.entries]
    model = rows_model(listed.columns, rows, _FIGURES)
    for place, entry in enumerate(listed.entries):
        if any(cell.startswith("✘") for cell in entry.cells[_WRONG:]):
            model.item(place, _WRONG).setFont(serif(VALUE, symbols=True))
            model.item(place, _WRONG).setForeground(QColor(p["text-error"]))
    choose = picks.chooser(listed.key)
    view = at(rows_view(model, p, choose, stretch=0), listed.key)
    view.setAccessibleName(listed.title)
    picks.listed(listed.key, partial(mark_key, view))
    acts = {entry.key: entry.acts for entry in listed.entries}
    wire_row_actions(view, acts, adds, ask, choose)
    under = under_table(view, adds, listed.key)
    notes = [TextBlock(escape(note), p) for note in listed.notes]
    return table_section(replace(listed, acts=()), p, picks, ask, under, *notes)
