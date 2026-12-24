"""Rows of a list ruled off on the page as a ledger's entries: a mark in
the margin, a heading in small capitals with an italic line beside it,
a badge, the entry's words and a note under them. The chosen entry is
bracketed (ornaments.ledger_entry). What each says is a core
tribunal_packages.LedgerCard."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..tribunal_packages import LedgerCard
from .character_sheet import TextBlock
from .editing import Chooser
from .ruled_entry import RuledEntry
from .style.pieces import badge, serif, text
from .style.tokens import HEADING, HINT, VALUE, XS, S
from .themes import Palette


class LedgerRow(RuledEntry):
    """One entry ruled off on the page."""

    def __init__(self, card: LedgerCard, p: Palette) -> None:
        super().__init__(p)
        row = self.ruled_row()
        mark = text(card.rubric, p["heading"], serif(HEADING, bold=True))
        mark.setFixedWidth(40)
        mark.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(XS)
        top = QHBoxLayout()
        top.setSpacing(S)
        top.addWidget(
            text(card.title, p["heading"], serif(VALUE, bold=True, caps=True))
        )
        if card.meta:
            top.addWidget(text(card.meta, p["label"], serif(HINT, italic=True)))
        top.addStretch(1)
        if card.badge is not None and card.badge[0]:
            words, tone = card.badge
            top.addWidget(badge(words, p[tone], p))
        column.addLayout(top)
        if card.body:
            words = TextBlock(card.body, p)
            words.setFont(serif(VALUE))
            column.addWidget(words)
        if card.note:
            note = TextBlock(card.note, p)
            note.setFont(serif(HINT))
            column.addWidget(note)
        row.addLayout(column, 1)


def ledger_rows(
    cards: Sequence[LedgerCard],
    p: Palette,
    chooser: Chooser,
    on_choose: Callable[[int], None],
    on_open: Callable[[int], None] | None = None,
) -> QWidget:
    """`cards` stacked as ledger entries; clicking one chooses its row for
    the section's buttons, brackets it and calls `on_choose(row)`, and
    double-clicking one calls `on_open(row)` when given."""
    body = QWidget()
    stack = QVBoxLayout(body)
    stack.setContentsMargins(0, 0, 0, 0)
    stack.setSpacing(XS)
    rows = [LedgerRow(card, p) for card in cards]
    for index, row in enumerate(rows):

        def clicked(index: int = index) -> None:
            chooser.choose(index)
            on_choose(index)

        row.clicked = clicked
        if on_open is not None:
            row.double_clicked = partial(on_open, index)
        stack.addWidget(row)

    def mark(chosen: int | None) -> None:
        for index, row in enumerate(rows):
            row.set_chosen(index == chosen)

    chooser.listeners.append(mark)
    return body
