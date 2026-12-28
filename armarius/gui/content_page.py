"""The Saga Content page: the saga's own sources as cards, each with the switch
that puts it in play, and the buttons that make one, bring one in, edit one and
take one out."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Final

from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QVBoxLayout, QWidget

from ..port import Act, SagaContentView, SourceView
from .acts import act_button, list_buttons
from .cards import ClickableCard, PageHeader, as_written
from .picks import Pick, Picks, mark_among
from .places import at
from .season_panel import SeasonPanel
from .sections import dim_line, section
from .style.pieces import badge, card_grid, scrolling_page, serif, text
from .style.tokens import HEADING, HINT, XS, L, M, S
from .themes import Palette
from .widgets import Codex
from .widgets.switches import StateSwitch

#: The page's key (`MainWindow.open_page`).
SAGA_CONTENT: Final = "saga-content"
#: What the switch stands at, and its colour there.
TONES: Final = {"Disabled": "dim", "In play": "text-success"}
#: How much of a disabled source's card shows.
FADED = 0.45


class SagaContentPage(QWidget):
    """Drawn again after a change, it is given the page `before` it, and starts
    with the same source chosen."""

    def __init__(
        self,
        view: SagaContentView,
        p: Palette,
        ask: Callable[[Act], object],
        bring_in: Callable[[], None],
        before: QWidget | None = None,
    ) -> None:
        """`ask` makes a change a source was handed, and `bring_in` has a
        Content pack copied into the saga."""
        super().__init__()
        self.view, self.p = view, p
        self.ask, self.bring_in = ask, bring_in
        self.codex = Codex(p, view.summary)
        self.codex.set_foot(SeasonPanel(view.season, view.year, p))
        listed = view.listed
        entries = {Pick(listed.key, entry.key): entry for entry in listed.entries}
        self.picks = Picks(self.codex, entries, {})
        if isinstance(before, SagaContentPage) and before.picks.chosen is not None:
            self.picks.choose(*before.picks.chosen, quietly=True)
        self.codex.add("Books", "abilities", self._books)

        header = PageHeader(view.summary.title, view.subtitle, p, "abilities")
        header.set_compact(True)
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        column.addWidget(header)
        column.addWidget(self.codex, 1)

    def set_compact(self, compact: bool) -> None:
        """Take less height, for a short window."""
        self.codex.set_compact(compact)

    def _books(self) -> QWidget:
        p, listed = self.p, self.view.listed
        cards = {source.entry.key: self._card(source) for source in self.view.sources}
        self.picks.listed(listed.key, mark_among(cards))
        buttons = list_buttons(
            listed, p, self.picks, self.ask, labels=listed.entry_acts
        )
        if self.view.may_add:
            bring_in = act_button("Import Pack", p, self.bring_in, listed.key)
            buttons.insert(len(listed.acts), bring_in)
        shown = card_grid([*cards.values()], 3) if cards else dim_line(listed.empty, p)
        return scrolling_page(p, section(listed.title, p, shown, buttons=buttons))

    def _card(self, source: SourceView) -> ClickableCard:
        p, key = self.p, self.view.listed.key
        state = "In play" if source.in_play else "Disabled"
        tone = p["text-error" if source.problem else TONES[state]]
        card = ClickableCard(p, pad=12, edge=tone)
        card.setAccessibleName(f"{source.title}: {state}")
        top = QHBoxLayout()
        top.setSpacing(XS)
        top.addWidget(as_written(badge(source.abbreviation, tone, p)))
        top.addStretch(1)
        top.addWidget(text(state, p[TONES[state]], serif(HINT, italic=True)))
        top.addWidget(self._switch(source, state))
        card.column.addLayout(top)
        title = text(
            source.title, p["foreground"], serif(HEADING, bold=True), wrap=True
        )
        own = text(source.subtitle, p["label"], serif(HINT, italic=True))
        for line in (as_written(title), own):
            card.column.addWidget(line)
        for words, ink in (
            (source.holds, "label"),
            (source.problem, "text-error"),
            (source.still_held, "foreground"),
        ):
            if words:
                line = text(words, p[ink], serif(HINT, symbols=True), wrap=True)
                card.column.addWidget(line)
        card.column.addStretch(1)
        if not source.in_play and not source.problem:
            faded = QGraphicsOpacityEffect(card)
            faded.setOpacity(FADED)
            card.setGraphicsEffect(faded)
        card.clicked = partial(self.picks.choose, key, source.entry.key)
        return at(card, key, source.entry.key)

    def _switch(self, source: SourceView, state: str) -> StateSwitch:
        act = source.switch

        def pick(_stop: str) -> None:
            if act is not None:
                self.ask(act)

        on_pick = None if act is None else pick
        switch = StateSwitch([*TONES], state, TONES, self.p, on_pick)
        switch.setAccessibleName(f"{source.title}: {state}")
        return at(switch, self.view.listed.key, source.entry.key, "switch")
