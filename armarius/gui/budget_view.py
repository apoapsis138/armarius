"""How the points of a step of the Creation Worksheet stand, in bars and in words."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..markup import escape
from ..port import Budget, Fact
from .points_strip import MeterBar, fit_bars
from .sections import fact_grid
from .sheet_parts import TextBlock
from .style.pieces import serif
from .style.tokens import VALUE, XS, S
from .themes import Palette


def book_text(words: str, p: Palette) -> TextBlock:
    """Markup in the book face at the value size, as a sheet's running text
    is; a mark, which the book face hasn't, from the symbol face."""
    block = TextBlock(words, p)
    block.setFont(serif(VALUE, symbols=True))
    return block


class BudgetView(QWidget):
    """How a step's points stand: its bars, its facts and its lines of words,
    shown again as they are typed in the step's table."""

    def __init__(self, p: Palette, choose: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self.p, self._choose = p, choose
        self.budget = Budget(meters=())
        self.bars: list[MeterBar] = []
        self._under: QWidget | None = None
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(S)

    def show_budget(self, budget: Budget) -> None:
        added = fit_bars(self.bars, budget.meters, partial(MeterBar, p=self.p))
        start = len(self.bars) - len(added)
        for offset, bar in enumerate(added):
            self.column.insertWidget(start + offset, bar)
        said = budget.facts, budget.phrases
        if said != (self.budget.facts, self.budget.phrases):
            self._say(*said)
        self.budget = budget

    def _say(self, facts: Sequence[Fact], phrases: Sequence[str]) -> None:
        if self._under is not None:
            self.column.removeWidget(self._under)
            self._under.hide()
            self._under.deleteLater()
        self._under = QWidget()
        column = QVBoxLayout(self._under)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        if facts:
            column.addWidget(fact_grid(facts, self.p, choose=self._choose))
        if phrases:
            column.addWidget(book_text(escape("\n".join(phrases)), self.p))
        self.column.addWidget(self._under)
