"""A saga's own page: its name and what it is about over a Codex, whose
chapters list the characters and covenants the port hands over.

Its chapters are a Strategy kept as a plain dict (`CHAPTERS`), so another one
is another entry.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import artwork
from ..port import Act, PersonView, SagaView
from ..settings import SavedSagaSettings
from .acts import act_button
from .cards import (
    NewCard,
    PageHeader,
    card_facts,
    record_card,
    symbol_label,
)
from .day_inspector import CALENDARIUM, day_entries, day_shown
from .month_page import MonthPage
from .picks import Picks
from .pictures import PortraitSource, person_picture
from .places import at
from .places_chapter import place_entries, place_shown, places_parts
from .plain_text import plain_label
from .saga_settings import SettingsChapter
from .season_panel import SeasonPanel
from .seasons_chapter import seasons_parts
from .style.few_lines import FewLines
from .style.pieces import Card, card_grid, chapter_title, scrolling_page, serif, text
from .style.tokens import VALUE, L, M, S
from .themes import Palette
from .widgets import Codex

#: A character's picture on their card, in pixels, and the card's padding.
FIGURE, PERSON_PAD = 40, 12
#: The most lines what a saga is about takes before it scrolls.
ABOUT_LINES = 4


class SagaPage(QWidget):
    def __init__(
        self,
        view: SagaView,
        p: Palette,
        open_character: Callable[[str], None],
        ask: Callable[[Act], None],
        portrait: PortraitSource,
        open_content: Callable[[], None],
        before: QWidget | None = None,
        *,
        ask_setting: Callable[[Act], object] | None = None,
        save_settings: Callable[[], None] | None = None,
        load_settings: Callable[[SavedSagaSettings], None] | None = None,
        clear_settings: Callable[[SavedSagaSettings], None] | None = None,
        print_troupe: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.view, self.p = view, p
        self.open_character, self.ask = open_character, ask
        self.open_content, self.print_troupe = open_content, print_troupe
        self.ask_change = ask_setting or ask
        #: Turns the Calendarium to that month, as the port's `month_number` has it.
        self.turn_month: Callable[[int], None] = lambda _month: None
        #: Opens the Seasons page.
        self.open_seasons: Callable[[], None] = lambda: None
        #: Read now, as a chapter may be built once the saga can't be read.
        self.figures = {
            person.id: person_picture(
                person.portrait, person.house, p["heading"], FIGURE, portrait
            )
            for person in view.people
        }
        self.codex = Codex(p, view.summary, book_codes=view.book_codes)
        self.codex.set_foot(SeasonPanel(view, p, self.ask_change))
        self.settings_chapter = (
            SettingsChapter(
                view.settings,
                view.season,
                view.year,
                p,
                ask_setting or ask,
                self.content_card,
                save_settings=save_settings,
                load_settings=load_settings,
                clear_settings=clear_settings,
            )
            if view.settings is not None
            else None
        )
        entries = self.settings_chapter.entries() if self.settings_chapter else {}
        shown = self.settings_chapter.shown() if self.settings_chapter else {}
        days = view.calendarium.days
        entries |= day_entries(days)
        shown[CALENDARIUM] = day_shown(days, p, self.ask_change)
        if view.places is not None:
            entries |= place_entries(view.places)
            shown[view.places.listed.key] = place_shown(p, ask)
        self.picks = Picks(self.codex, entries, shown)
        if self.settings_chapter is not None:
            self.settings_chapter.bind(self.picks)
        if isinstance(before, SagaPage) and before.picks.chosen is not None:
            self.picks.choose(*before.picks.chosen, quietly=True)
        for title, chapter in CHAPTERS.items():
            if chapter.shown(view):
                self.codex.add(title, chapter.icon, partial(self._chapter, chapter))

        self.header = PageHeader(view.saga_name, view.subtitle, p, "saga")
        column = QVBoxLayout(self)
        column.setContentsMargins(L, M, M, S)
        column.setSpacing(S)
        column.addWidget(self.header)
        if view.description:
            about = text(view.description, p["foreground"], serif(VALUE), wrap=True)
            column.addWidget(FewLines(about, ABOUT_LINES))
        column.addWidget(self.codex, 1)

    def _chapter(self, chapter: Chapter) -> QWidget:
        if chapter.build is not None:
            return chapter.build(self)
        assert chapter.parts is not None
        return scrolling_page(self.p, *chapter.parts(self))

    def content_card(self) -> QWidget:
        """The card that opens Saga Content."""
        p, title = self.p, "Content in Play"
        symbol = symbol_label(artwork.icon("abilities"), p)
        name, about = "Saga Content", "The saga's own sources"
        card = record_card(name, about, p, symbol, self.open_content)
        card_facts(card, [("Saga Sources", self.view.saga_sources)], p)
        return at(card, title, name)

    def set_compact(self, compact: bool) -> None:
        """Take less height, for a short window."""
        self.header.set_compact(compact)
        self.codex.set_compact(compact)

    def people(
        self, title: str, people: Sequence[PersonView], empty: str
    ) -> list[QWidget]:
        """Characters as cards that open their sheets, under `title`; what
        `empty` says if there are none."""
        cards = [at(self._person_card(each), title, each.id) for each in people]
        return self.listed(title, cards, empty, new=self.view.new_character)

    def listed(
        self,
        title: str,
        cards: Sequence[QWidget],
        empty: str,
        across: int = 3,
        new: Act | None = None,
    ) -> list[QWidget]:
        """`cards` under `title` and how many there are, or what `empty` says,
        then the card that does `new`."""
        parts: list[QWidget] = [chapter_title(f"{title} ({len(cards)})", self.p)]
        if not cards:
            parts.append(text(empty, self.p["dim"], serif(VALUE, italic=True)))
        if new is not None:
            making = NewCard(new.label, "add", self.p, partial(self.ask, new))
            cards = [*cards, at(making, title, new.label)]
        if cards:
            parts.append(card_grid(cards, across))
        return parts

    def _person_card(self, person: PersonView) -> Card:
        figure = plain_label()
        figure.setPixmap(self.figures[person.id])
        figure.setAlignment(Qt.AlignmentFlag.AlignTop)
        opens = partial(self.open_character, person.id)
        card = record_card(
            person.name, person.subtitle, self.p, figure, opens, pad=PERSON_PAD
        )
        if person.detail:
            card.column.addWidget(text(person.detail, self.p["label"]))
        # In a row with a taller card, the room left over is at its foot.
        card.column.addStretch(1)
        return card


@dataclass(frozen=True, slots=True)
class Chapter:
    icon: artwork.Concept
    parts: Callable[[SagaPage], list[QWidget]] | None = None
    #: Whether whoever has that view has the chapter.
    shown: Callable[[SagaView], bool] = lambda _view: True
    #: Builds the chapter widget itself when it wraps its own scroll page.
    build: Callable[[SagaPage], QWidget] | None = None


def _troupe(page: SagaPage) -> list[QWidget]:
    empty, new = "No characters yet.", page.view.new_character
    if new is not None:
        empty += f" {new.label} makes the first one."
    title = "Characters"
    heading, *cards = page.people(title, page.view.people, empty)
    buttons: list[QWidget] = []
    if page.print_troupe is not None and page.view.prints_troupe:
        words, does = "Print the Troupe", page.print_troupe
        buttons.append(act_button(words, page.p, does, title, icon="export"))
    if (rest := page.view.rest_everyone) is not None:
        does = partial(page.ask, rest)
        buttons.append(
            act_button(
                rest.label, page.p, does, title, icon="in_play", why_not=rest.why_not
            )
        )
    if not buttons:
        return [heading, *cards]
    line = QWidget()
    row = QHBoxLayout(line)
    row.setContentsMargins(0, 0, 0, 0)
    for button in buttons:
        row.addWidget(button)
    row.addStretch(1)
    return [heading, line, *cards]


def _covenants(page: SagaPage) -> list[QWidget]:
    p = page.p
    # A covenant has no page of its own yet, so its card does nothing.
    covenants = [
        record_card(each.name, "", p, symbol_label(artwork.icon("covenant"), p))
        for each in page.view.covenants
    ]
    empty = "No covenants yet."
    return [
        *page.listed("Covenants", covenants, empty, across=2),
        *page.people("Unassigned Characters", page.view.unassigned, "None."),
    ]


def _seasons(page: SagaPage) -> list[QWidget]:
    return seasons_parts(
        page.view, page.p, page.open_character, page.ask_change, page.open_seasons
    )


def _calendarium(page: SagaPage) -> QWidget:
    turn = page.turn_month
    month = MonthPage(page.view, page.p, page.picks, page.ask_change, turn)
    return scrolling_page(page.p, month, fills=True)


def _places(page: SagaPage) -> list[QWidget]:
    assert page.view.places is not None
    return [places_parts(page.view.places, page.p, page.picks, page.ask)]


def _content(page: SagaPage) -> list[QWidget]:
    """The way to what the saga's pickers offer."""
    p, title = page.p, "Content in Play"
    return [chapter_title(title, p), card_grid([page.content_card()], 2)]


def _settings(page: SagaPage) -> QWidget:
    assert page.settings_chapter is not None
    return page.settings_chapter.page()


CHAPTERS: dict[str, Chapter] = {
    "The Troupe": Chapter("troupe", _troupe),
    "The Covenants": Chapter("covenant", _covenants),
    "Seasons": Chapter("calendar", _seasons),
    CALENDARIUM: Chapter("calendar", build=_calendarium),
    "Places": Chapter("saga", _places, lambda view: view.places is not None),
    "Saga Settings": Chapter(
        "edit", shown=lambda view: view.settings is not None, build=_settings
    ),
    "Compendium": Chapter("abilities", _content, lambda view: view.settings is None),
}
