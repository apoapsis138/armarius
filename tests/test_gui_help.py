"""Help on the desktop: ? or F1 or the top bar's Help opens the same help
pages as the terminal's, on the page on show, with a filter and links."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from sagas import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import help_text as ht
from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.help import HelpPage
from ars_magica_manager.gui.themes import SCRIPTORUM, SCRIPTORUM_DARK
from ars_magica_manager.gui.window import _HELP_IDS, MainWindow


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window() -> MainWindow:
    saga = _sample_saga_with_covenant()
    storage.save_saga(saga)
    return MainWindow(saga_ids=[saga.id])


def _help(window: MainWindow) -> HelpPage:
    page = window.page()
    assert isinstance(page, HelpPage)
    return page


def test_help_opens_on_the_chapter_on_show_and_goes_back(app):
    window = _window()
    window.show_character("char1")
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    sheet.open_chapter("Hermetic Magic")
    window.help.click()
    page = _help(window)
    assert window.crumb_names()[-2:] == ["Leandro", "Help"]
    entries = page.entries()
    assert entries[:3] == ["THIS SCREEN", "Hermetic Magic", "Character sheet"]
    assert page.topic_id == "tab-hermetic"
    assert "Hermetic Magic" in page.shown_text()
    # The trail leads back to the sheet.
    window.go(window.trail[:-1])
    assert isinstance(window.page(), CharacterSheet)


def test_the_filter_lists_what_matches_and_links_show_their_topic(app):
    window = _window()
    window.open_help()
    page = _help(window)
    assert "HOW-TO GUIDES" in page.entries()
    page.filter.setText("vis")
    assert page.entries()[0].startswith("FOUND (")
    assert page.topic_id == ht.book().search("vis")[0].id
    page._link(QUrl("help:advance-season"))
    assert page.topic_id == "advance-season"
    assert "Advance" in page.shown_text()


def test_about_and_whats_new_come_from_the_core(app):
    window = _window()
    window.open_help()
    page = _help(window)
    page.show_topic(ht.WHATS_NEW)
    assert page.shown_text().startswith("What's New")
    page.show_topic(ht.ABOUT)
    assert "Armarius v" in page.shown_text()


def test_every_page_has_its_help():
    """Each page opens Help on a page the help has."""
    book = ht.book()
    for kind, ids in _HELP_IDS.items():
        assert ids[0] in book.pages, kind


def test_help_on_the_saga_shows_the_desktop_workspace(app):
    window = _window()
    window.open_help()
    page = _help(window)
    page.show_topic("workspace")
    assert "navigation tree" not in page.shown_text()


def test_a_chapter_named_otherwise_opens_help_on_its_tab(app):
    window = _window()
    window.open_covenant(window.saga.covenants[0].id)
    window.page().codex.rail.setCurrentRow(2)  # People
    window.help.click()
    assert _help(window).topic_id == "tab-cov-inhabitants"


def test_help_on_the_sagas_stories_opens_their_topic(app):
    window = _window()
    window.open_saga(window.saga.id)
    window.page().codex.open_chapter("Stories")
    window.help.click()
    page = _help(window)
    assert page.topic_id == "saga-stories"
    assert "Story due" in page.shown_text()


def test_a_neighbour_s_overview_opens_help_on_the_overview_tab(app):
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    for neighbour in ("gottfried", "crown"):  # a lord's and a story's
        window.open_neighbour(neighbour)
        window.page().codex.rail.setCurrentRow(0)
        window.help.click()
        assert _help(window).topic_id == "tab-nb-overview", neighbour
        window.back()


def test_the_covenants_overview_works_and_charter_open_help_on_their_tabs(app):
    window = _window()
    window.open_covenant(window.saga.covenants[0].id)
    rows = ((0, "tab-cov-overview"), (1, "tab-cov-charter"), (4, "tab-cov-projects"))
    for row, topic in rows:
        window.page().codex.rail.setCurrentRow(row)
        window.help.click()
        assert _help(window).topic_id == topic
        window.back()


def test_go_there_turns_back_to_the_chapter_the_topic_describes(app):
    window = _window()
    window.show_character("char1")
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    sheet.open_chapter("Hermetic Magic")
    window.help.click()
    page = _help(window)
    assert page.go_there.isEnabled()  # the Hermetic Magic tab
    page.show_topic("tab-vf")
    page.go_there.click()
    sheet = window.page()
    assert isinstance(sheet, CharacterSheet)
    assert sheet.codex.rail.currentItem().text() == "Virtues & Flaws"


def test_go_there_says_where_a_place_on_another_page_is(app):
    window = _window()
    window.show_character("char1")
    window.help.click()
    page = _help(window)
    page.show_topic("tab-lab-totals")
    assert not page.go_there.isEnabled()
    page._link(QUrl("go:tab-lab-totals"))
    assert isinstance(window.page(), HelpPage)
    assert page.note.text().endswith("It is on the Laboratory sheet.")


def test_help_page_sets_foreground_color_and_rubricates_headings(app):
    for palette in (SCRIPTORUM, SCRIPTORUM_DARK):
        page = HelpPage(palette, ["section-heartbeast"], "Character")
        assert f"color:{palette['foreground']};" in page.page.styleSheet()
        assert page.page.palette().color(QPalette.ColorRole.Text) == QColor(
            palette["foreground"]
        )
        doc = page.page.document()
        block = doc.begin()
        heading_block = None
        while block.isValid():
            if block.text() == "Mystery of the Epitome":
                heading_block = block
                break
            block = block.next()
        assert heading_block is not None
        assert heading_block.blockFormat().headingLevel() == 4
        fragment = heading_block.begin().fragment()
        assert fragment.charFormat().foreground().color() == QColor(palette["heading"])
