"""The desktop Saga Content page in the Codex layout: what the saga's
pickers offer. Chapters for the books in play and the saga's own sources,
the shared catalogs and the single entries it hides, its House Rules,
every spell (sorted and filtered) and its players,
with the inspector beside them, and each section's Add, Edit and Delete.

What it says comes from the shared core (sheets/saga_content.py and the
modules behind it), and what its buttons do from forms/saga_content.py.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence

from PySide6.QtCore import QModelIndex, QSize, QSortFilterProxyModel, Qt
from PySide6.QtGui import QFont, QIcon, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidgetItem,
    QTableView,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from .. import (
    artwork,
    book_content,
    page_summary,
    seat,
    section_verbs,
    traditions,
    viewing,
    virtual_tabletop,
)
from .. import house_rules as hr
from .. import page_lists as pls
from .. import saga_content as sc
from .. import spells as spl
from ..arts import FORMS
from ..commands import Act, Choice, Confirm
from ..forms import goods as goods_forms
from ..forms import saga_content as scf
from ..markup import TODO_GLYPH
from ..models import Saga, Spell
from ..rules import options as rule_options
from ..sections import (
    CONTENT_HANDOUTS_TAB,
    GOODS_SECTION,
    HOUSE_RULES_SECTION,
    SOURCES_SECTION,
)
from ..sheets import saga_content as scs
from . import pictures
from .cards import ClickableCard, edit_button
from .character_sheet import TextBlock, section
from .editing import (
    Chooser,
    Run,
    choose_cards,
    choose_rows,
    empty_line,
    verb_buttons,
)
from .figures import fact_grid
from .filter_bar import page_list_bar
from .handouts_section import handouts_section
from .mystery_cults import CultsChapter
from .pages import card_grid, page_header
from .style.pieces import STATUS, badge, pill, scrolling_page, serif, text, tier_badge
from .style.pieces import heading as heading_font
from .style.tokens import HEADING, HINT, LABEL, VALUE, XS, L, M, S
from .themes import Palette
from .widgets.buttons import READ_ONLY_SWITCH, StateSwitch, ToggleSwitch
from .widgets.codex import Codex
from .widgets.inspector import Symbol
from .widgets.rows import ROW_HEIGHT
from .widgets.tables import cells_table, table_style, table_view

BOOKS_CHAPTER = "Books"

CHAPTERS = (
    (BOOKS_CHAPTER, "library"),
    ("Traditions", "magic"),
    ("Catalogs", "lab_text"),
    ("Goods", "silver"),
    ("House Rules", "magic"),
    ("Mystery Cults", "secrets"),
    ("Spells", "enchanted_item"),
)

BOOK_STOPS = (scs.OUT_OF_PLAY, scs.CONTENT_ONLY, scs.IN_PLAY)
SOURCE_STOPS = (scs.OUT_OF_PLAY, scs.IN_PLAY)
BOOK_TONES = {
    scs.IN_PLAY: "text-success",
    scs.CONTENT_ONLY: "text-accent",
    scs.OUT_OF_PLAY: "dim",
}

ALL_BOOKS = "All books"

#: The written Handouts' chapter, shown to the storyguide only.
HANDOUTS_CHAPTER = ("Handouts", "lab_text")

#: The spell table's columns.
SPELL_COLUMNS = ["Spell", "Arts", "Level", "Range/Duration/Target", "Ritual", "Source"]

#: The item-data role the spell table sorts by (a level sorts as a number).
SORT = Qt.ItemDataRole.UserRole + 2


# The Saga Content chapter each content list is kept in; the bestiary has none.
_CONTENT_CHAPTERS: dict[str, str | None] = {
    "virtues_flaws": "Catalogs",
    "boons_hooks": "Catalogs",
    "abilities": "Catalogs",
    "spells": "Spells",
    "lab_virtues_flaws": "Catalogs",
    "shapes_materials": "Catalogs",
    "goods": "Goods",
    book_content.BESTIARY: None,
    scs.TRADITIONS: "Traditions",
}
assert _CONTENT_CHAPTERS.keys() == {*book_content.LISTS, scs.TRADITIONS}


def _none(words: str, p: Palette) -> QLabel:
    return text(words, p["dim"], serif(VALUE, italic=True))


def _fade(widget: QWidget) -> None:
    faded = QGraphicsOpacityEffect(widget)
    faded.setOpacity(0.45)
    widget.setGraphicsEffect(faded)


class SagaContentPage(QWidget):
    """The saga's content in the Codex layout; choosing anything shows it
    in the inspector."""

    #: The tradition whose inspector switch was clicked: shown again when
    #: the page is redrawn.
    reopen = ""

    def __init__(
        self,
        saga: Saga,
        p: Palette,
        run: Run = lambda _command: None,
        *,
        book: str | None = None,
        open_book: Callable[[str], None] = lambda _book: None,
        back: Callable[[str], None] = lambda _chapter: None,
    ) -> None:
        super().__init__()
        self.saga, self.p = saga, p
        self.run = run
        sheet = scs.book_sheet(saga, book) if book is not None else None
        if sheet is None:
            book = None
        self.book, self.open_book, self.back = book, open_book, back
        outer = QVBoxLayout(self)
        outer.setContentsMargins(L, M, M, S)
        outer.setSpacing(S)
        if sheet is None or book is None:
            header = page_header(
                "Saga Content",
                f"What {saga.name}'s pickers offer: books, catalogs, House Rules"
                " and spells",
                p,
                "library",
            )
            facts = scs.header_facts(saga)
            summary = page_summary.saga_content(saga)
        else:
            self.sheet = sheet
            card = sheet.card
            header = page_header(
                card.title,
                f"{book} · The saga's own source" if card.own else scs.sheet_line(book),
                p,
                "library",
            )
            facts = scs.sheet_facts(sheet)
            summary = page_summary.book_sheet(saga, book, card.title)
        self.header = header
        top = QHBoxLayout()
        top.addWidget(header, 1)
        top.addWidget(fact_grid(facts, p, 2))
        outer.addLayout(top)
        self.codex = Codex(p, summary)
        self.inspector = self.codex.inspector
        builders: dict[str, Callable[[], QWidget]] = {
            BOOKS_CHAPTER: self._books if book is None else self._sheet,
            "Traditions": self._traditions,
            "Catalogs": self._catalogs,
            "Goods": self._goods,
            "House Rules": self._house_rules,
            "Mystery Cults": self._mystery_cults,
            "Spells": self._spells,
            "Handouts": self._handouts,
        }
        # The Players are in the saga page's Saga Management on the desktop.
        # The written Handouts are the storyguide's until Shown; with the
        # Virtual Tabletop preview on, they are in the saga page's Chronicle.
        handouts_here = (
            viewing.reads(part=CONTENT_HANDOUTS_TAB) and not virtual_tabletop.on()
        )
        shown = CHAPTERS + ((HANDOUTS_CHAPTER,) if handouts_here else ())
        for name, concept in shown:
            build = builders[name] if book is None or name == BOOKS_CHAPTER else QWidget
            self.codex.add(name, concept, build)
        if book is not None:
            self.codex.rail.currentRowChanged.connect(self._leave_sheet)
            self.codex.rail.itemClicked.connect(self._books_clicked)
        outer.addWidget(self.codex, 1)

    def _leave_sheet(self, row: int) -> None:
        item = self.codex.rail.item(row)
        if item is None or item.text() == BOOKS_CHAPTER:
            return
        rail = self.codex.rail
        rail.blockSignals(True)
        rail.setCurrentRow(0)
        rail.blockSignals(False)
        self.back(item.text())

    def _books_clicked(self, item: QListWidgetItem) -> None:
        if item.text() == BOOKS_CHAPTER:
            self.back(BOOKS_CHAPTER)

    def chapters(self) -> list[str]:
        return self.codex.chapters()

    def inspect(
        self, title: str, subtitle: str, markup: str, symbol: Symbol | None = None
    ) -> None:
        self.codex.inspect(title, subtitle, markup, symbol)

    # Chapters

    def _books(self) -> QWidget:
        """The books as cards under their book line's heading, each saying
        what it brings, then the saga's own sources."""
        p, saga = self.p, self.saga
        cards = scs.book_cards(saga)
        sheets = scs.book_sheets(saga, cards)
        self.book_groups = self._book_groups(cards, sheets, narrowed=False)
        count = scs.clash_count(saga)
        if count:
            self.clash_count = self._clash_count(count, cards, sheets)
        books = [self.clash_count] if count else []
        every = QWidget()
        line = QHBoxLayout(every)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(S)
        line.addWidget(text(ALL_BOOKS, p["label"], serif(LABEL, italic=True)))
        for widget in self._group_switch(cards):
            line.addWidget(widget)
        in_play = sum(1 for c in cards if c.state != scs.OUT_OF_PLAY)
        sources_chooser = Chooser()
        sources = scs.sources_table(saga)
        self.sources = cells_table(
            sources.columns,
            sources.rows,
            p,
            lambda row: self.inspect(
                saga.sources[row].title or saga.sources[row].abbreviation,
                "The saga's own source",
                sc.source_detail(saga, saga.sources[row]),
            ),
        )
        choose_rows(self.sources, sources_chooser)
        return scrolling_page(
            p,
            section(
                f"Books in Play ({in_play} of {len(cards)})",
                p,
                *books,
                self.book_groups,
                buttons=[every],
            ),
            section(
                f"Saga Sources ({len(saga.sources)})",
                p,
                self.sources
                if saga.sources
                else empty_line(section_verbs.ops_of(saga, saga)[SOURCES_SECTION], p),
                buttons=verb_buttons(
                    section_verbs.ops_of(saga, saga)[SOURCES_SECTION],
                    sources_chooser,
                    self.run,
                    p,
                ),
            ),
        )

    def _clash_count(
        self,
        count: str,
        cards: Sequence[scs.BookCard],
        sheets: dict[str, scs.BookSheet],
    ) -> QLabel:
        p = self.p
        line = text("", p["text-warning"], serif(VALUE, italic=True), wrap=True)
        line.setTextFormat(Qt.TextFormat.RichText)
        line.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
        )
        line.setToolTip(scs.CLASH_COUNT_TIP)

        def show(narrowed: bool) -> None:
            link = scs.SHOW_EVERY if narrowed else scs.SHOW_MARKED
            line.setText(
                f"{TODO_GLYPH} {html.escape(count)} &nbsp;·&nbsp; "
                f'<a href="{int(not narrowed)}" style="color:{p["text-warning"]}; '
                f'text-decoration:underline">{link}</a>'
            )

        def swap(href: str) -> None:
            narrowed = href == "1"
            groups = self._book_groups(cards, sheets, narrowed=narrowed)
            holder = self.book_groups.parentWidget()
            column = holder.layout() if holder is not None else None
            assert column is not None
            column.replaceWidget(self.book_groups, groups)
            self.book_groups.hide()
            self.book_groups.deleteLater()
            self.book_groups = groups
            show(narrowed)

        show(False)
        line.linkActivated.connect(swap)
        return line

    def _book_groups(
        self,
        cards: Sequence[scs.BookCard],
        sheets: dict[str, scs.BookSheet],
        *,
        narrowed: bool,
    ) -> QWidget:
        p, saga = self.p, self.saga
        groups = QWidget()
        column = QVBoxLayout(groups)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        heading = ""
        for group in scs.book_groups(saga, cards):
            switch = self._group_switch(group.cards)
            if narrowed:
                kept = tuple(c for c in group.cards if c.in_clash)
                if not kept:
                    continue
                group = scs.BookGroup(group.heading, group.subheading, kept)
            if group.heading != heading:
                heading = group.heading
                column.addWidget(
                    text(heading, p["heading"], heading_font(HEADING, p, caps=True))
                )
            if group.subheading or switch:
                row = QWidget()
                line = QHBoxLayout(row)
                line.setContentsMargins(0, 0, 0, 0)
                line.setSpacing(XS)
                if group.subheading:
                    line.addWidget(
                        text(group.subheading, p["label"], serif(LABEL, italic=True))
                    )
                line.addStretch(1)
                for widget in switch:
                    line.addWidget(widget)
                column.addWidget(row)
            column.addWidget(
                card_grid(
                    [
                        self._book_card(b, scs.options_line(sheets[b.book]))
                        for b in group.cards
                    ],
                    3,
                )
            )
        return groups

    def _state_switch(
        self, state: str, stops: Sequence[str], pick: Callable[[str], Act | Confirm]
    ) -> list[QWidget]:
        p = self.p
        word = text(
            scs.state_word(state),
            p[BOOK_TONES.get(state, "label")],
            serif(HINT, italic=True),
        )
        switch = StateSwitch(
            stops,
            state,
            BOOK_TONES,
            p,
            None if seat.read_only() else lambda chosen: self.run(pick(chosen)),
        )
        if switch.read_only:
            switch.setToolTip(READ_ONLY_SWITCH.format(scs.state_word(state)))
        return [word, switch]

    def _group_switch(self, cards: Sequence[scs.BookCard]) -> list[QWidget]:
        state = scs.group_state(cards)
        if not state:
            return []
        books = [c.book for c in scs.switched(cards)]
        whole = any(not c.own for c in scs.switched(cards))
        return self._state_switch(
            state,
            BOOK_STOPS if whole else SOURCE_STOPS,
            lambda chosen: scf.set_books_state(self.saga, books, chosen),
        )

    def _book_card(self, book: scs.BookCard, options: str) -> ClickableCard:
        p, saga = self.p, self.saga
        tone = p["mark"] if book.state == scs.ALWAYS else p[BOOK_TONES[book.state]]
        card = ClickableCard(p, pad=12, edge=tone)
        top = QHBoxLayout()
        top.setSpacing(XS)
        top.addWidget(badge(book.book, tone, p))
        top.addStretch(1)
        if book.state == scs.ALWAYS or book.pack:
            state = pill(STATUS, book.state, tone, p)
            state.setToolTip(
                (
                    scs.ALWAYS_REASON
                    if book.state == scs.ALWAYS
                    else scs.pack_reason(book.pack)
                )
                + "."
            )
            top.addWidget(state)
        else:
            for widget in self._state_switch(
                book.state,
                SOURCE_STOPS if book.own else BOOK_STOPS,
                lambda chosen: scf.set_book_state(saga, book.book, chosen),
            ):
                top.addWidget(widget)
        if book.in_clash:
            mark = text(TODO_GLYPH, p["text-warning"], serif(HEADING, bold=True))
            mark.setToolTip(scs.CLASH_COUNT_TIP)
            top.insertWidget(1, mark)
        card.column.addLayout(top)
        card.column.addWidget(
            text(book.title, p["foreground"], serif(HEADING, bold=True), wrap=True)
        )
        if book.own:
            card.column.addWidget(
                text("The saga's own source", p["label"], serif(HINT, italic=True))
            )
        card.column.addWidget(
            text(book.brings, p["label"], serif(HINT), wrap=True)
            if book.brings
            else text(
                scs.NOTHING_COUNTED, p["dim"], serif(HINT, italic=True), wrap=True
            )
        )
        if options:
            card.column.addWidget(
                text(options, p["label"], serif(HINT, italic=True), wrap=True)
            )
        if book.still_held:
            card.column.addWidget(
                text(book.still_held, p["foreground"], serif(HINT), wrap=True)
            )
        if book.in_clash:
            card.column.addWidget(
                text(
                    f"{TODO_GLYPH} {scs.CLASH_ON_CARD}",
                    p["text-warning"],
                    serif(HINT, italic=True),
                    wrap=True,
                )
            )
        card.column.addStretch(1)
        card.clicked = lambda: self.open_book(book.book)
        if book.state == scs.OUT_OF_PLAY:
            # Faded in place of the lift's shadow: a card has one effect.
            _fade(card)
        return card

    def _sheet(self) -> QWidget:
        p, sheet = self.p, self.sheet
        card = sheet.card
        state = QWidget()
        line = QHBoxLayout(state)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(XS)
        line.addStretch(1)
        if card.state == scs.ALWAYS or card.pack:
            tone = p["mark"] if card.state == scs.ALWAYS else p[BOOK_TONES[card.state]]
            reason = (
                scs.ALWAYS_REASON
                if card.state == scs.ALWAYS
                else scs.pack_reason(card.pack)
            )
            line.addWidget(text(reason, p["label"], serif(HINT, italic=True)))
            line.addWidget(pill(STATUS, card.state, tone, p))
        else:
            for widget in self._state_switch(
                card.state,
                SOURCE_STOPS if card.own else BOOK_STOPS,
                lambda chosen: scf.set_book_state(self.saga, card.book, chosen),
            ):
                line.addWidget(widget)
        rules_on = card.state in (scs.ALWAYS, scs.IN_PLAY)
        content_on = card.state != scs.OUT_OF_PLAY
        systems = [c for g in sheet.rules for c in g.cards]
        on = sum(c.on for c in systems)
        why = (
            [text(sheet.why, p["label"], serif(VALUE, italic=True), wrap=True)]
            if sheet.why
            else []
        )
        clashes = scs.book_clashes(self.saga, card.book) if rules_on else ()
        clash_section = (
            [
                section(
                    f"Rule clashes ({len(clashes)})",
                    p,
                    *(self._clash(clash) for clash in clashes),
                )
            ]
            if clashes
            else []
        )
        return scrolling_page(
            p,
            state,
            *why,
            *clash_section,
            section(
                f"Rules ({on} of {len(systems)} systems on)",
                p,
                self._rule_groups(rules_on),
            ),
            section(
                f"Content ({len(sheet.content)} lists)",
                p,
                self._content_groups(content_on),
            ),
        )

    def _clash(self, clash: scs.BookClash) -> QWidget:
        p = self.p
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        column.addWidget(
            text(
                f"{TODO_GLYPH} {clash.heading}",
                p["text-warning"],
                serif(VALUE, bold=True),
                wrap=True,
            )
        )
        column.addWidget(
            text(scs.CLASH_NOTE, p["label"], serif(HINT, italic=True), wrap=True)
        )
        sides = []
        for rule in clash.rules:
            side = ClickableCard(p, pad=10, edge=p["text-warning"])
            side.column.addWidget(
                text(rule.label, p["foreground"], serif(VALUE, bold=True), wrap=True)
            )
            side.column.addWidget(text(rule.brief, p["label"], serif(HINT), wrap=True))
            side.column.addWidget(
                text(rule.cite, p["label"], serif(HINT, italic=True), wrap=True)
            )
            sides.append(side)
        column.addWidget(card_grid(sides, 2))
        if clash.also_held:
            column.addWidget(
                text(clash.also_held, p["label"], serif(HINT, italic=True), wrap=True)
            )
        return box

    def _heading_row(self, words: str, switch: list[QWidget]) -> QWidget:
        p = self.p
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(XS)
        line.addWidget(text(words, p["heading"], heading_font(HEADING, p, caps=True)))
        line.addStretch(1)
        for widget in switch:
            line.addWidget(widget)
        return row

    def _on_off_switch(
        self, state: str, pick: Callable[[bool], Act | Confirm] | None, enabled: bool
    ) -> list[QWidget]:
        p = self.p
        word = text(state, p["label"], serif(HINT, italic=True))
        tones = {scs.ON: "text-success", scs.OFF: "dim"}
        switch = StateSwitch(
            (scs.OFF, scs.ON),
            state,
            tones,
            p,
            None
            if pick is None or seat.read_only()
            else lambda chosen: self.run(pick(chosen == scs.ON)),
        )
        switch.setEnabled(enabled)
        return [word, switch]

    def _rule_groups(self, enabled: bool) -> QWidget:
        p, sheet = self.p, self.sheet
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        if not sheet.rules:
            column.addWidget(_none(scs.RULES_NOT_SORTED, p))
            return body
        for group in sheet.rules:
            column.addWidget(
                self._heading_row(
                    group.family,
                    self._on_off_switch(
                        sheet.family_state(group),
                        (lambda on, group=group: scf.set_family(self.saga, group, on))
                        if group.switchable
                        else None,
                        enabled,
                    ),
                )
            )
            cards = card_grid(
                [self._rule_card(group, c, enabled) for c in group.cards], 2
            )
            if not enabled:
                _fade(cards)
            column.addWidget(cards)
        return body

    def _rule_card(
        self, group: scs.RuleGroup, rule: scs.RuleCard, enabled: bool
    ) -> ClickableCard:
        p, saga = self.p, self.saga
        tone = p["text-success"] if rule.on else p["dim"]
        card = ClickableCard(p, pad=12, edge=tone)
        top = QHBoxLayout()
        top.addWidget(
            text(rule.label, p["foreground"], serif(VALUE, bold=True), wrap=True), 1
        )
        if rule.switchable:
            holder: list[ToggleSwitch] = []

            def _toggle(system: str = rule.system) -> None:
                self.run(scf.toggle_rule(saga, system))
                if holder and isValid(holder[0]):
                    holder[0].setChecked(rule_options.chosen(saga, system))

            switch = ToggleSwitch(
                rule.on,
                p,
                None if seat.read_only() else _toggle,
            )
            holder.append(switch)
            switch.setEnabled(enabled)
            tip = scs.clash_tip(saga, rule.system) if enabled else ""
            if tip:
                mark = text(TODO_GLYPH, p["text-warning"], serif(VALUE, bold=True))
                mark.setToolTip(tip)
                top.addWidget(mark)
            top.addWidget(switch)
        else:
            top.addWidget(pill(STATUS, scs.ON if rule.on else scs.OFF, tone, p))
        card.column.addLayout(top)
        card.column.addWidget(text(rule.brief, p["label"], serif(HINT), wrap=True))
        if rule.either:
            card.column.addWidget(
                text(rule.either, p["label"], serif(HINT, italic=True), wrap=True)
            )
        card.column.addStretch(1)
        card.column.addWidget(
            text(rule.pages_text, p["label"], serif(HINT, italic=True))
        )
        card.clicked = lambda: self.inspect(
            rule.label,
            f"{self.sheet.card.book} · {group.family}",
            scs.rule_card_text(rule),
        )
        if enabled and not rule.on:
            _fade(card)
        return card

    def _content_groups(self, enabled: bool) -> QWidget:
        p, sheet, saga = self.p, self.sheet, self.saga
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        if not sheet.content:
            column.addWidget(_none(scs.NOTHING_COUNTED, p))
            return body
        for heading in book_content.HEADINGS:
            cards = [c for c in sheet.content if c.heading == heading]
            if not cards:
                continue
            column.addWidget(
                self._heading_row(
                    heading,
                    self._on_off_switch(
                        sheet.heading_state(heading),
                        lambda on, heading=heading: scf.set_heading(
                            saga, sheet, heading, on
                        ),
                        enabled,
                    ),
                )
            )
            grid = card_grid([self._content_card(c, enabled) for c in cards], 3)
            if not enabled:
                _fade(grid)
            column.addWidget(grid)
        return body

    def _content_card(self, content: scs.ContentCard, enabled: bool) -> ClickableCard:
        p, saga, book = self.p, self.saga, self.sheet.card.book
        tone = p["text-success"] if content.state != scs.OFF else p["dim"]
        card = ClickableCard(p, pad=12, edge=tone)
        top = QHBoxLayout()
        top.addWidget(
            text(content.label, p["foreground"], serif(VALUE, bold=True), wrap=True), 1
        )
        switch = ToggleSwitch(
            content.state == scs.ON,
            p,
            None
            if seat.read_only()
            else lambda: self.run(scf.toggle_book_list(saga, book, content.key)),
        )
        switch.setEnabled(enabled)
        top.addWidget(switch)
        card.column.addLayout(top)
        card.column.addStretch(1)
        card.column.addWidget(text(content.count_text, p["label"], serif(HINT)))
        chapter = _CONTENT_CHAPTERS[content.key]
        card.clicked = lambda: self.codex.inspect(
            content.label,
            f"{book} · {content.heading}",
            scs.content_text(saga, book, content.key),
            None,
            self._chapter_link(chapter) if chapter else None,
        )
        return card

    def _chapter_link(self, chapter: str) -> QWidget:
        return edit_button(
            f"Open {chapter}", self.p, lambda: self.back(chapter), "library"
        )

    def _traditions(self) -> QWidget:
        """Every tradition as a card under its book's heading: the
        heading's switch offers all of the book's traditions or none, each
        card's that one; a book out of play greys its cards out."""
        p, saga = self.p, self.saga
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        for group in scs.tradition_groups(saga):
            head = QHBoxLayout()
            head.addWidget(
                text(group.title, p["heading"], heading_font(HEADING, p, caps=True))
            )
            head.addStretch(1)
            head.addWidget(text(group.state, p["label"], serif(HINT, italic=True)))
            switch = ToggleSwitch(
                group.state == scs.ALL_OFFERED,
                p,
                None
                if seat.read_only()
                else lambda book=group.book: self.run(
                    scf.toggle_tradition_book(saga, book)
                ),
            )
            switch.setEnabled(group.in_play)
            # Greyed, it says why, whoever sits here; read only, it keeps
            # the tooltip saying who changes it.
            if not group.in_play:
                switch.setToolTip(
                    f"Put {group.title} in play on Books in Play to offer its"
                    " traditions."
                )
            elif not switch.read_only:
                switch.setToolTip(
                    "Click to offer none of them."
                    if group.state == scs.ALL_OFFERED
                    else "Click to offer all of them."
                )
            head.addWidget(switch)
            column.addLayout(head)
            cards = card_grid([self._tradition_card(group, r) for r in group.rows], 3)
            if not group.in_play:
                _fade(cards)
            column.addWidget(cards)
        return scrolling_page(p, section(sc.traditions_title(saga), p, body))

    def _tradition_switch(
        self, group: scs.TraditionGroup, row: scs.TraditionRow, again: bool = False
    ) -> ToggleSwitch:
        """The switch that offers a tradition or stops; greyed out while
        its book is out of play. With `again`, the inspector shows the
        tradition again once the page is redrawn."""
        saga = self.saga

        def toggle() -> None:
            if again:
                SagaContentPage.reopen = row.id
            self.run(scf.toggle_tradition(saga, row.id))

        switch = ToggleSwitch(
            row.on and group.in_play, self.p, None if seat.read_only() else toggle
        )
        switch.setEnabled(group.in_play)
        if not group.in_play:
            switch.setToolTip(
                f"Put {group.title} in play on Books in Play to offer it."
            )
        elif not switch.read_only:
            switch.setToolTip(
                "Click to stop offering it." if row.on else "Click to offer it."
            )
        return switch

    def _tradition_card(
        self, group: scs.TraditionGroup, row: scs.TraditionRow
    ) -> ClickableCard:
        """A tradition in two lines: its name and switch, then its kind.
        Clicking it shows it in the inspector, with a switch of its own."""
        p, saga = self.p, self.saga
        card = ClickableCard(
            p, pad=8, edge=p["text-success"] if row.on and group.in_play else p["dim"]
        )
        card.column.setSpacing(XS)
        top = QHBoxLayout()
        top.addWidget(
            text(row.name, p["foreground"], serif(VALUE, bold=True), wrap=True), 1
        )
        top.addWidget(self._tradition_switch(group, row))
        card.column.addLayout(top)
        card.column.addWidget(
            text(row.kind, p["label"], serif(HINT, italic=True), wrap=True)
        )
        tradition = traditions.find(row.id)
        if tradition is not None:
            card.clicked = lambda: self.codex.inspect(
                row.name,
                row.kind,
                sc.tradition_text(saga, tradition),
                None,
                self._tradition_switch(group, row, again=True),
            )
        if SagaContentPage.reopen == row.id:
            SagaContentPage.reopen = ""
            card.clicked()
        return card

    def _catalogs(self) -> QWidget:
        p, saga = self.p, self.saga
        keys = list(sc.CATALOGS)
        catalogs = scs.catalogs_table(saga)
        self.catalogs = cells_table(
            catalogs.columns,
            catalogs.rows,
            p,
            lambda row: self.inspect(
                sc.CATALOGS[keys[row]].label,
                "Shared catalog",
                sc.catalog_detail(saga, keys[row]),
            ),
        )
        catalogs_chooser = Chooser()
        choose_rows(self.catalogs, catalogs_chooser)
        hidden = sc.hidden_entries(saga)
        hidden_chooser = Chooser()
        table = scs.hidden_table(saga)
        hidden_view = cells_table(
            table.columns,
            table.rows,
            p,
            lambda row: self.inspect(
                hidden[row][1].name,
                sc.CATALOGS[hidden[row][0]].label,
                sc.hidden_detail(hidden[row]),
            ),
        )
        choose_rows(hidden_view, hidden_chooser)

        def chosen_key() -> str | None:
            row = hidden_chooser.row(len(hidden))
            if row is not None:
                return hidden[row][0]
            row = catalogs_chooser.row(len(keys))
            return keys[row] if row is not None else None

        return scrolling_page(
            p,
            section(
                f"Catalogs ({len(keys)})",
                p,
                self.catalogs,
                buttons=verb_buttons(
                    scf.catalog_ops(saga), catalogs_chooser, self.run, p
                ),
            ),
            section(
                f"Hidden Entries ({len(hidden)})",
                p,
                hidden_view if hidden else _none("The saga hides none.", p),
                buttons=verb_buttons(
                    scf.hidden_ops(saga, chosen_key),
                    hidden_chooser,
                    self.run,
                    p,
                    nouns=("Hide", "Edit", "Offer again"),
                ),
            ),
        )

    def _goods(self) -> QWidget:
        """The Goods catalog and the saga's own goods as a ledger, a
        heading over each group; Add, Edit, Hide and Add a Purity act on
        the chosen good."""
        p, saga = self.p, self.saga
        table = goods_forms.table(saga)

        def show(index: int) -> None:
            name, subtitle = goods_forms.inspector_title(saga, index)
            self.inspect(name, subtitle, goods_forms.info(saga, index))

        view = table_view(table, p, show)
        # The prices are words as printed ("1,650*", "#"), so table_view
        # doesn't take them for numbers: centre them as it does numbers.
        model = view.model()
        prices = range(len(goods_forms.COLUMNS) - 4, len(goods_forms.COLUMNS))
        if isinstance(model, QStandardItemModel):
            for column in prices:
                head = model.horizontalHeaderItem(column)
                if head is not None:
                    head.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                for row in range(model.rowCount()):
                    item = model.item(row, column)
                    if item is not None and table.key(row) is not None:
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        chooser = Chooser()
        choose_rows(view, chooser, table.key)
        more = [
            (
                "Add a Purity",
                "silver",
                lambda row: goods_forms.add_purity(saga, row),
                lambda row: goods_forms.offers_purity(saga, row),
            )
        ]
        return scrolling_page(
            p,
            section(
                goods_forms.title(saga),
                p,
                TextBlock(goods_forms.header(saga, two_lines=True), p),
                view,
                buttons=verb_buttons(
                    section_verbs.ops_of(saga, saga)[GOODS_SECTION],
                    chooser,
                    self.run,
                    p,
                    nouns=("Add", "Edit", "Hide"),
                    more=more,
                ),
            ),
        )

    def _handouts(self) -> QWidget:
        """The written Handouts (gui/handouts_section.py)."""
        p = self.p
        return scrolling_page(p, handouts_section(self.saga, p, self.run, self.inspect))

    def _house_rules(self) -> QWidget:
        """The saga's own Virtues, Flaws, Boons and Hooks as cards, edged
        green when they cost points and red when they give them."""
        p, saga = self.p, self.saga
        entries = hr.all_entries(saga)
        cards = []
        for rule in scs.house_rule_cards(saga):
            colour = p["text-error"] if rule.gives else p["text-success"]
            card = ClickableCard(p, pad=10, edge=colour)
            top = QHBoxLayout()
            top.addWidget(text(rule.name, p["foreground"], serif(HEADING, bold=True)))
            top.addStretch(1)
            top.addWidget(
                tier_badge(rule.tier, colour, p), 0, Qt.AlignmentFlag.AlignTop
            )
            card.column.addLayout(top)
            card.column.addWidget(
                text(f"{rule.kind} {rule.type}  ·  {rule.points}", p["label"])
            )
            card.column.addWidget(
                text(rule.category, p["dim"], serif(LABEL, caps=True))
            )
            card.clicked = lambda rule=rule: self.inspect(
                rule.name,
                f"{rule.kind} {rule.type}  ·  {rule.tier}",
                hr.detail_text(saga, entries[rule.index]),
            )
            cards.append(card)
        chooser = Chooser()
        choose_cards(cards, chooser)
        return scrolling_page(
            p,
            section(
                f"House Rules ({len(cards)})",
                p,
                card_grid(cards, 2)
                if cards
                else empty_line(
                    section_verbs.ops_of(saga, saga)[HOUSE_RULES_SECTION], p
                ),
                buttons=[
                    *verb_buttons(
                        section_verbs.ops_of(saga, saga)[HOUSE_RULES_SECTION],
                        chooser,
                        self.run,
                        p,
                    ),
                    *(
                        [
                            edit_button(
                                "Move to Source",
                                p,
                                lambda: self.run(scf.move_to_source(saga)),
                                "library",
                            )
                        ]
                        if saga.sources and cards
                        else []
                    ),
                ],
            ),
        )

    def _mystery_cults(self) -> QWidget:
        """The saga's own Mystery Cults, the chosen one, its degrees and
        the chosen degree's Script (gui/mystery_cults.py)."""
        return CultsChapter(self.saga, self.p, self.run, self.inspect)

    def _spells(self) -> QWidget:
        """Every spell in play in a table that sorts by any column, under
        the filter bar of the spells catalog's filters (page_lists), which
        come back as last chosen; Show everything adds the spells the saga
        leaves out, each saying why."""
        p, saga = self.p, self.saga
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(L, XS, L, M)
        self.spell_chooser = Chooser()
        self.spell_ops = scf.spell_ops(saga, lambda: self.shown_spells)
        self.shown_spells: list[Spell] = []
        column.addWidget(
            section(
                "Spells",
                p,
                buttons=verb_buttons(self.spell_ops, self.spell_chooser, self.run, p),
            )
        )
        self.all_spells = spl.all_spells(saga)
        self.spell_entries = pls.spell_entries(saga, self.all_spells)
        #: Why the saga leaves each spell out ("" for one in play).
        self.spell_left_out = pls.left_out(saga, self.all_spells)
        #: Lists the spells the saga leaves out too, each saying why.
        self.spell_everything = QCheckBox("Show everything")
        self.spell_everything.setFont(serif(LABEL))
        self.spell_everything.setToolTip(
            "Also list the spells from books not in play or hidden in this saga."
        )

        self.spell_model = QStandardItemModel(0, len(SPELL_COLUMNS))
        self.spell_model.setHorizontalHeaderLabels(SPELL_COLUMNS)
        proxy = QSortFilterProxyModel()
        proxy.setSourceModel(self.spell_model)
        proxy.setSortRole(SORT)
        view = QTableView()
        view.setModel(proxy)
        view.setSortingEnabled(True)
        view.setIconSize(QSize(18, 18))
        view.verticalHeader().hide()
        view.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        view.setShowGrid(False)
        view.setAlternatingRowColors(True)
        view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = view.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table_style(view, p)
        view.selectionModel().currentRowChanged.connect(self._show_spell)
        self.spell_view = view
        choose_rows(view, self.spell_chooser)

        self.spell_bar = page_list_bar(
            pls.SAGA_CONTENT_SPELLS,
            self._listed_spells,
            p,
            self._show_spells,
            beside=[self.spell_everything],
            everything=lambda: self.spell_entries,
        )
        self.spell_everything.toggled.connect(self._spells_everything)
        column.addWidget(self.spell_bar)
        column.addWidget(view, 1)
        view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        return box

    def _listed_spells(self) -> list[Choice]:
        """The spells' entries listed: those in play, and with Show
        everything those the saga leaves out too."""
        return pls.listed(
            self.spell_entries, self.spell_left_out, self.spell_everything.isChecked()
        )

    def _spells_everything(self, on: bool) -> None:
        self.spell_bar.show_everything(on, self._listed_spells())

    def refilter(self) -> None:
        """Show the spells listed whose name or description has every word
        typed and that pass every filter chosen."""
        self.spell_bar.refresh()

    def _show_spells(self, shown: list[Choice], _said: str) -> None:
        """Fill the table with the spells the bar lets through (`shown`);
        an empty table says nothing of its own."""
        p, saga = self.p, self.saga
        shown_at = [entry.value for entry in shown]
        self.shown_spells = [self.all_spells[at] for at in shown_at]
        model = self.spell_model
        model.removeRows(0, model.rowCount())
        self.spell_chooser.choose(None)
        for index, row in enumerate(scs.spell_rows(saga, self.shown_spells)):
            why = self.spell_left_out[shown_at[index]]
            name = _cell(row.name, row.name.lower(), font=serif(VALUE))
            name.setData(index, Qt.ItemDataRole.UserRole)
            arts = _cell(row.arts, row.arts)
            if row.form in FORMS:
                arts.setIcon(
                    QIcon(
                        pictures.pixmap(
                            artwork.art_symbol(row.form), p["foreground"], 18, 2.0
                        )
                    )
                )
            level_cell = _cell(row.level_text, -1 if row.level is None else row.level)
            level_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            model.appendRow(
                [
                    name,
                    arts,
                    level_cell,
                    _cell(row.rdt, row.rdt),
                    _cell("Ritual" if row.ritual else "", int(row.ritual)),
                    _cell(f"{row.source} ({why})" if why else row.source, row.source),
                ]
            )

    def _show_spell(self, current: QModelIndex, _previous: QModelIndex) -> None:
        index = current.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)
        if index is None:
            return
        spell = self.shown_spells[index]
        self.inspect(
            spell.name,
            f"{spl.shorthand(spell)}  ·  {spl.rdt_text(spell)}",
            spl.detail_text(self.saga, spell),
            artwork.art_symbol(spell.form) if spell.form in FORMS else None,
        )


def _cell(words: str, sort: object, *, font: QFont | None = None) -> QStandardItem:
    item = QStandardItem(words)
    item.setEditable(False)
    item.setData(sort, SORT)
    if font is not None:
        item.setFont(font)
    return item
