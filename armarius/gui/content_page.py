"""The Saga Content page: the saga's own sources as cards, each with the switch
that puts it in play, and the buttons that make one, bring one in, edit one and
take one out; the magical traditions (`tradition_cards.py`); the House rules in
all of them, as cards too; and every spell in play, as a filterable table."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial
from typing import Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..port import Act, HouseRuleView, RuleKind, SagaContentView, SourceView
from ..port.description import OUT_OF_PLAY
from .acts import (
    act_button,
    act_switch,
    list_buttons,
    table_section,
    waiting_button,
    wire_listed_view,
    wire_listed_widgets,
)
from .cards import ClickableCard, PageHeader
from .open_saga import SAGA_CONTENT
from .pack_files import EXPORT, PackActs
from .picks import Pick, Picks, mark_among
from .places import at
from .season_panel import SeasonPanel
from .sections import dim_line, fact_grid, section
from .spell_table import SpellsListing, SpellTable
from .style.pieces import badge, card_grid, scrolling_page, serif, text, tier_badge
from .style.tokens import HEADING, HINT, LABEL, XS, L, M, S
from .themes import Palette
from .tradition_cards import TraditionCards
from .widgets import Codex
from .widgets.switches import StateSwitch

__all__ = ["RULE_TONES", "SAGA_CONTENT", "TONES", "SagaContentPage"]

#: What the switch stands at, and its colour there.
TONES: Final = {"Disabled": "dim", "In play": "text-success"}
#: The colour of a House rule's card and of its badge, by its kind.
RULE_TONES: Final[Mapping[RuleKind, tuple[str, str]]] = {
    "virtue": ("text-success", "text-success"),
    "flaw": ("text-error", "text-error"),
    "ability": ("mark", "label"),
    "spell": ("mark", "label"),
    "weapon": ("mark", "label"),
    "armor": ("mark", "label"),
}


class SagaContentPage(QWidget):
    """Drawn again after a change, it is given the page `before` it, and starts
    with the same card chosen."""

    def __init__(
        self,
        view: SagaContentView,
        p: Palette,
        ask: Callable[[Act], object],
        packs: PackActs,
        before: QWidget | None = None,
    ) -> None:
        """`ask` makes a change something on the page was handed, and
        `packs` brings Content packs in and shares a source as one."""
        super().__init__()
        self.view, self.p = view, p
        self.ask, self.packs = ask, packs
        self.codex = Codex(p, view.summary, book_codes=view.book_codes)
        self.codex.set_foot(
            SeasonPanel(view.season, view.year, p, drawn_as=view.medallions)
        )
        entries = {
            Pick(listed.key, entry.key): entry
            for listed in (
                view.listed,
                view.listed_traditions,
                view.listed_rules,
                view.listed_spells,
            )
            for entry in listed.entries
        }
        traditions = TraditionCards(view, p, ask)
        shown = {view.listed_traditions.key: traditions.shown}
        self.picks = Picks(self.codex, entries, shown)
        self.spells_listing = SpellsListing(column=0, order=Qt.SortOrder.AscendingOrder)
        if isinstance(before, SagaContentPage):
            self.spells_listing = before.spells_listing
            if before.picks.chosen is not None:
                self.picks.choose(*before.picks.chosen, quietly=True)
        self.codex.add("Books", "abilities", self._books)
        self.codex.add("Traditions", "spells", lambda: traditions.chapter(self.picks))
        self.codex.add("House Rules", "virtues_and_flaws", self._house_rules)
        self.codex.add("Spells", "spells", self._spells)

        header = PageHeader(view.summary.title, view.subtitle, p, "abilities")
        header.set_compact(True)
        top = QHBoxLayout()
        top.setSpacing(M)
        top.addWidget(header, 1)
        top.addWidget(fact_grid(view.header_facts, p, 2, wrap=False))
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        column.addLayout(top)
        column.addWidget(self.codex, 1)

    def set_compact(self, compact: bool) -> None:
        """Take less height, for a short window."""
        self.codex.set_compact(compact)

    def _books(self) -> QWidget:
        p, listed = self.p, self.view.listed
        cards = {source.entry.key: self._card(source) for source in self.view.sources}
        self.picks.listed(listed.key, mark_among(cards))
        wire_listed_widgets(cards, listed, self.picks, self.ask)
        buttons = list_buttons(
            listed, p, self.picks, self.ask, labels=listed.entry_acts
        )
        if self.view.may_add:
            imports = {
                "Import Pack": self.packs.import_file,
                "Import Folder": self.packs.import_folder,
                "Import Events": self.packs.import_events,
                "Suggest Events": self.packs.suggest_events,
            }
            after = len(listed.acts)
            buttons[after:after] = [
                act_button(label, p, run, listed.key) for label, run in imports.items()
            ]
        if self.view.may_add and cards:
            named = {source.entry.key: source.title for source in self.view.sources}
            own = {key: key for key in cards}
            export = waiting_button(
                EXPORT, own, named, p, self.picks, self.packs.export, listed.key
            )
            before = len(listed.entry_acts) - listed.entry_acts.index("Remove")
            buttons.insert(-before, export)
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
        top.addWidget(badge(source.abbreviation, tone, p))
        top.addStretch(1)
        word = text(state, p[TONES[state]], serif(HINT, italic=True))
        switch = self._switch(source, state)
        switch.beside(word)
        top.addWidget(word)
        top.addWidget(switch)
        card.column.addLayout(top)
        title = text(
            source.title, p["foreground"], serif(HEADING, bold=True), wrap=True
        )
        own = text(source.subtitle, p["label"], serif(HINT, italic=True))
        for line in (title, own):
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
            card.fade()
        card.clicked = partial(self.picks.choose, key, source.entry.key)
        return at(card, key, source.entry.key)

    def _house_rules(self) -> QWidget:
        p, listed = self.p, self.view.listed_rules
        cards = {rule.entry.key: self._rule(rule) for rule in self.view.rules}
        self.picks.listed(listed.key, mark_among(cards))
        wire_listed_widgets(cards, listed, self.picks, self.ask)
        buttons = list_buttons(
            listed, p, self.picks, self.ask, labels=listed.entry_acts
        )
        shown = card_grid([*cards.values()], 2) if cards else dim_line(listed.empty, p)
        return scrolling_page(p, section(listed.title, p, shown, buttons=buttons))

    def _rule(self, rule: HouseRuleView) -> ClickableCard:
        p, name = self.p, rule.entry.cells[0]
        edge, of_badge = RULE_TONES[rule.kind]
        card = ClickableCard(p, pad=10, edge=p["text-error" if rule.problem else edge])
        said = [f"{name}: {rule.line}"]
        above = Qt.AlignmentFlag.AlignTop
        top = QHBoxLayout()
        title = text(name, p["foreground"], serif(HEADING, bold=True), wrap=True)
        top.addWidget(title, 1)
        if not rule.in_play:
            said.append(OUT_OF_PLAY)
            ink = p["text-error" if rule.problem else "dim"]
            top.addWidget(text(OUT_OF_PLAY, ink, serif(HINT, italic=True)), 0, above)
        if rule.badge:
            top.addWidget(tier_badge(rule.badge, p[of_badge], p), 0, above)
        card.column.addLayout(top)
        card.column.addWidget(text(rule.line, p["label"], wrap=True))
        if rule.problem:
            said.append(rule.problem.removeprefix("✘ "))
            line = text(rule.problem, p["text-error"], serif(HINT, symbols=True))
            card.column.addWidget(line)
        filed = text(rule.filed, p["dim"], serif(LABEL, caps=True))
        card.column.addWidget(filed)
        card.column.addStretch(1)
        card.setAccessibleName(". ".join(said))
        if not rule.in_play and not rule.problem:
            card.fade()
        key = self.view.listed_rules.key
        card.clicked = partial(self.picks.choose, key, rule.entry.key)
        return at(card, key, rule.entry.key)

    def _spells(self) -> QWidget:
        p, listed = self.p, self.view.listed_spells
        table = SpellTable(
            listed,
            p,
            self.picks,
            self.spells_listing,
            kept_as="saga_content_spells",
            fit_to_shown=True,
        )
        wire_listed_view(table.view, listed, self.picks, self.ask)
        return scrolling_page(p, table_section(listed, p, self.picks, self.ask, table))

    def _switch(self, source: SourceView, state: str) -> StateSwitch:
        switch = act_switch(source.switch, state, TONES, self.p, self.ask)
        switch.setAccessibleName(f"{source.title}: {state}")
        return at(switch, self.view.listed.key, source.entry.key, "switch")
