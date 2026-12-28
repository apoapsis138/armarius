"""The Traditions chapter of the Saga Content page: every magical tradition as a
card, under the book or Saga source it is from, with the switch that puts it in
play."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Final

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QWidget

from ..port import Act, Entry, SagaContentView, TraditionView
from .cards import ClickableCard, as_written, fade
from .picks import Picks, Shown, mark_among
from .places import at
from .plain_text import set_plain_tooltip
from .sections import dim_line, section
from .style.pieces import heading as heading_font
from .style.pieces import scrolling_page, serif, text
from .style.tokens import HEADING, HINT, XS, M, S
from .themes import Palette
from .widgets.switches import StateSwitch

#: What the switch stands at, and its colour there.
TONES: Final = {"Out of play": "dim", "In play": "text-success"}
ACROSS: Final = 3


class TraditionCards:
    def __init__(
        self, view: SagaContentView, p: Palette, ask: Callable[[Act], object]
    ) -> None:
        self.listed, self.p, self.ask = view.listed_traditions, p, ask
        self.views = {each.entry.key: each for each in view.traditions}
        #: How the Inspector shows one: with its switch beside its name.
        self.shown = Shown(action=self._beside)

    def chapter(self, picks: Picks) -> QWidget:
        p, listed = self.p, self.listed
        cards = {key: self._card(view, picks) for key, view in self.views.items()}
        picks.listed(listed.key, mark_among(cards))
        shown = self._grid(cards) if cards else dim_line(listed.empty, p)
        return scrolling_page(p, section(listed.title, p, shown))

    def _grid(self, cards: dict[str, ClickableCard]) -> QWidget:
        """All of them in one grid, so the columns of every group line up."""
        box, p = QWidget(), self.p
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(M)
        grid.setVerticalSpacing(S)
        for column in range(ACROSS):
            grid.setColumnStretch(column, 1)
        at_row = 0
        for group in self.listed.groups:
            title = text(group.title, p["heading"], heading_font(HEADING, p, caps=True))
            grid.addWidget(as_written(title), at_row, 0, 1, ACROSS)
            under = [each for each in self.listed.entries if each.group == group.key]
            for n, entry in enumerate(under):
                if n % ACROSS == 0:
                    at_row += 1
                grid.addWidget(cards[entry.key], at_row, n % ACROSS)
            at_row += 1
        return box

    def _card(self, view: TraditionView, picks: Picks) -> ClickableCard:
        p, key, name = self.p, view.entry.key, view.entry.cells[0]
        state = _state(view)
        tone = p["text-error" if view.problem else TONES[state]]
        card = ClickableCard(p, pad=10, edge=tone)
        card.column.setSpacing(XS)
        top = QHBoxLayout()
        top.setSpacing(XS)
        title = text(name, p["foreground"], serif(HEADING, bold=True), wrap=True)
        top.addWidget(as_written(title), 1)
        top.addWidget(self._switch(view, self.listed.key))
        card.column.addLayout(top)
        under = QHBoxLayout()
        under.setSpacing(XS)
        italic = serif(HINT, italic=True)
        under.addWidget(text(view.line, p["label"], italic, wrap=True), 1)
        under.addWidget(text(state, tone, italic))
        card.column.addLayout(under)
        said = [f"{name}: {view.line}", state]
        if view.problem:
            said.append(view.problem.removeprefix("✘ "))
            symbols = serif(HINT, symbols=True)
            problem = text(view.problem, p["text-error"], symbols, wrap=True)
            card.column.addWidget(problem)
        elif not view.in_play:
            fade(card)
        card.column.addStretch(1)
        card.setAccessibleName(". ".join(said))
        card.clicked = partial(picks.choose, self.listed.key, key)
        return at(card, self.listed.key, key)

    def _beside(self, entry: Entry) -> QWidget:
        view = self.views[entry.key]
        switch = self._switch(view, "Inspector")
        if view.held_back:
            fade(switch)
        return switch

    def _switch(self, view: TraditionView, where: str) -> StateSwitch:
        act, state = view.switch, _state(view)

        def pick(_stop: str) -> None:
            if act is not None:
                self.ask(act)

        on_pick = None if act is None else pick
        switch = StateSwitch([*TONES], state, TONES, self.p, on_pick)
        if view.held_back:
            set_plain_tooltip(switch, view.held_back)
        switch.setAccessibleName(f"{view.entry.cells[0]}: {state}")
        return at(switch, where, view.entry.key, "switch")


def _state(view: TraditionView) -> str:
    return "In play" if view.in_play else "Out of play"
