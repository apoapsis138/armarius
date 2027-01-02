"""Help laid over the page on show: the title bar's Help button, its keys, and
which topics each page opens on.

The page Help is opened on stays as it was behind it, so closing Help gives it
back with its chapter, its scroll and the keyboard where they were. A change
to the saga while Help is open is drawn when Help closes. Heavy page and Help
modules load lazily on first Help open so starting the desktop does not import
them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QPushButton, QWidget

from ..help_topics import help_book
from . import pictures, widgets
from .style.frame import BarRule
from .themes import Palette

if TYPE_CHECKING:
    from .help import HelpPage
    from .window import MainWindow

    PAGE_TOPICS: dict[type[QWidget], str]
    CHAPTER_TOPICS: dict[type[QWidget], dict[str, str]]
    TOPIC_CHAPTERS: dict[type[QWidget], dict[str, str]]

_page_topics: dict[type[QWidget], str] = {}
_chapter_topics: dict[type[QWidget], dict[str, str]] = {}
_topic_chapters: dict[type[QWidget], dict[str, str]] = {}


def _ensure_tables() -> tuple[
    dict[type[QWidget], str],
    dict[type[QWidget], dict[str, str]],
    dict[type[QWidget], dict[str, str]],
]:
    if not _page_topics:
        # start-up: load page classes only when Help topics are inspected or opened.
        from .character_sheet import TRADITION, CharacterSheet
        from .content_page import SagaContentPage
        from .saga_page import SagaPage
        from .seasons_page import SeasonsPage
        from .worksheet import WorksheetPage

        _page_topics.update(
            {
                SagaPage: "saga",
                SagaContentPage: "saga-content",
                SeasonsPage: "seasons-page",
                WorksheetPage: "creation-worksheet",
            }
        )
        _chapter_topics.update(
            {
                SagaPage: {
                    "Saga Management": "saga-management",
                    "The Troupe": "saga-troupe",
                    "Seasons": "saga-seasons",
                    "Calendarium": "calendarium",
                    "Places": "places-and-auras",
                    "Saga Settings": "saga-settings",
                    "Compendium": "saga-compendium",
                },
                SagaContentPage: {
                    "Books": "tab-content-books",
                    "Traditions": "tab-content-traditions",
                    "House Rules": "tab-content-house-rules",
                    "Spells": "tab-content-spells",
                },
                CharacterSheet: {
                    "Description": "tab-description",
                    "Abilities": "tab-abilities",
                    "Virtues & Flaws": "tab-virtues-flaws",
                    "Hermetic Magic": "tab-hermetic",
                    TRADITION: "tradition-chapter",
                    "Inventory": "gear-and-encumbrance",
                    "Planning": "tab-planning",
                    "Diary": "tab-diary",
                    "Secrets": "tab-secrets",
                    "Known": "section-known-secrets",
                    "Manage": "tab-manage",
                },
            }
        )
        _topic_chapters.update(
            {CharacterSheet: {"section-who-may-cast": "Hermetic Magic"}}
        )
    return _page_topics, _chapter_topics, _topic_chapters


def __getattr__(name: str) -> object:
    if name == "PAGE_TOPICS":
        return _ensure_tables()[0]
    if name == "CHAPTER_TOPICS":
        return _ensure_tables()[1]
    if name == "TOPIC_CHAPTERS":
        return _ensure_tables()[2]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _chapters(page: QWidget) -> dict[str, str]:
    """The help topic of each of `page`'s chapters that has one, by its title."""
    _, chapter_topics, _ = _ensure_tables()
    # start-up: defer CharacterSheet until Help inspects a character page.
    from .character_sheet import CharacterSheet

    codex = widgets.codex_of(page)
    topics = chapter_topics.get(type(page), {})
    titles = codex.chapters() if codex is not None else []
    renamed = page.renamed if isinstance(page, CharacterSheet) else {}
    names = {title: renamed.get(title, title) for title in titles}
    return {title: topics[name] for title, name in names.items() if name in topics}


def _places(page: QWidget) -> dict[str, str]:
    """The chapter of `page` each help topic is about: its own, and for one with
    a page of help to itself, every topic on that page but another chapter's."""
    _, chapter_topics, topic_chapters = _ensure_tables()
    chapters = _chapters(page)
    moved = topic_chapters.get(type(page), {})
    others = {*chapter_topics.get(type(page), {}).values(), *moved}
    places = {
        topic.id: title
        for title, own in chapters.items()
        for topic in help_book().topics.values()
        if topic.page_id == own and topic.id not in others
    }
    places |= {topic: title for topic, title in moved.items() if title in chapters}
    return places | {own: title for title, own in chapters.items()}


def _topics(window: MainWindow, page: QWidget) -> list[str]:
    """The help topics for `page`: that of the chapter on show, then its own."""
    page_topics, _, _ = _ensure_tables()
    if window.saga is None and not window.in_joined:
        own = "saga-picker"
    else:
        own = page_topics.get(type(page), "")
    chapter = _chapters(page).get(widgets.chapter_of(page) or "", "")
    return [topic for topic in (chapter, own) if topic]


class HelpOver:
    """Help, over whatever page of `window` it is opened on, with its button
    and keys."""

    def __init__(
        self,
        window: MainWindow,
        *,
        button: QPushButton,
        rule: BarRule,
    ) -> None:
        self.window = window
        self.page: HelpPage | None = None
        #: The page behind it is out of date, as something changed since.
        self._stale = False
        #: What the keyboard was on when Help was opened.
        self._place = widgets.Place()
        self.button = button
        self.rule = rule

    def set_palette(self, p: Palette) -> None:
        self.button.setIcon(pictures.icon("help", p["label"]))
        self.rule.set_palette(p)

    def open(self) -> None:
        """Open Help on the page on show; nothing if it is open already, or a
        step is over the page."""
        window = self.window
        if self.page is not None or window.steps.open():
            return
        window.flush_current_page()
        below = window.page()
        where = window.crumb_names()[-1]
        self._stale, self._place = False, widgets.focused(below)
        page = self._made(_topics(window, below), where, _places(below))
        below.hide()
        self._lay(page)
        page.start()
        page.topics.setFocus()

    def _made(
        self, here: Sequence[str], where: str, places: Mapping[str, str]
    ) -> HelpPage:
        # start-up: load HelpPage only when Help is opened.
        from .help import HelpPage

        page = HelpPage(self.window.palette_, here, where, places, self._go_there)
        page.set_compact(self.window.compact)
        return page

    def _lay(self, page: HelpPage) -> None:
        """Put `page` where the page it covers was, at its full size."""
        self.page = page
        self.window.sheet_layout.addWidget(page)
        page.show()
        if (body := self.window.body.layout()) is not None:
            body.activate()
        self.window.draw_trail()

    def redraw(self) -> bool:
        """Leave the page behind Help to be drawn again when it closes, and draw
        Help again at once in a new theme. False if Help isn't open."""
        old = self.page
        if old is None:
            return False
        self._stale = True
        if old.p != self.window.palette_:
            place = widgets.focused(old)
            page = self._made(old.here, old.where, old.places)
            old.hide()
            self._lay(page)
            page.start(old)
            widgets.refocus(page, place)
            widgets.discard(old)
        return True

    def drop(self) -> None:
        """Take Help away, if it is open."""
        page, self.page = self.page, None
        if page is not None:
            widgets.discard(page)

    def close(self) -> bool:
        """Go back to the page Help was opened on, as it is now. False if Help
        isn't open."""
        if self.page is None:
            return False
        self.drop()
        window = self.window
        widgets.set_page_compact(window.page(), window.compact)
        window.page().show()
        if self._stale:
            window.redraw_in_place()
        else:
            window.draw_trail()
        if not widgets.refocus(window.page(), self._place):
            widgets.focus_rail(window.page())
        return True

    def _go_there(self, chapter: str) -> None:
        """Close Help and turn to `chapter`, if the page still has it."""
        self.close()
        codex = widgets.codex_of(self.window.page())
        if codex is not None and codex.open_chapter(chapter):
            widgets.focus_rail(self.window.page())
