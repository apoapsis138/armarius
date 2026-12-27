"""Help on the desktop: opened over the page on show, on that page's topics,
and back to it as it was."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from gui_kit import FLAMMA, app_fixture, click_rail, saga, sagas_fixture, window_fixture
from PySide6.QtCore import QPoint, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QPushButton, QScrollArea

from armarius.gui import help_over, widgets
from armarius.gui.character_sheet import CharacterSheet
from armarius.gui.content_page import SAGA_CONTENT
from armarius.gui.help import HelpPage
from armarius.gui.places import at
from armarius.gui.window import MainWindow
from armarius.help_topics import DOCS_URL, help_book

__all__ = ["app_fixture", "sagas_fixture", "window_fixture"]

GROG = replace(FLAMMA, id="ch-grog", name="Grog", type="grog", arts=(), spells=())
VF = "The Character sheet: Virtues & Flaws"


def opened(window: MainWindow) -> HelpPage:
    page = window.page()
    assert isinstance(page, HelpPage)
    return page


def listed(page: HelpPage, heading: str) -> list[str]:
    """The titles under `heading` in the list of topics."""
    rows = [page.topics.item(row).text() for row in range(page.topics.count())]
    under = rows[rows.index(heading) + 1 :]
    ends = [at for at, row in enumerate(under) if not row.startswith(" ")]
    return [row.strip() for row in under[: ends[0] if ends else None]]


def choose(page: HelpPage, title: str) -> None:
    item = next(i for i in page.topics.topic_items() if i.text().strip() == title)
    page.topics.scrollToItem(item)
    spot = page.topics.visualItemRect(item).center()
    QTest.mouseClick(page.topics.viewport(), Qt.MouseButton.LeftButton, pos=spot)


def follow(page: HelpPage, words: str) -> None:
    """Click the link `words` in the topic on show."""
    link = page.page.document().find(words)
    assert link.charFormat().isAnchor()
    page.page.setTextCursor(link)
    spot = page.page.cursorRect(link).center() - QPoint(6, 0)
    QTest.mouseClick(page.page.viewport(), Qt.MouseButton.LeftButton, pos=spot)


def first_line(page: HelpPage) -> str:
    """The first line the topic's page shows, as far down as it is scrolled."""
    return (
        page.page.cursorForPosition(page.page.viewport().rect().topLeft())
        .block()
        .text()
    )


def on_the_sheet(window: MainWindow, folder: Path, chapter: str) -> widgets.Codex:
    window.open_saga(saga(folder, records=(FLAMMA, GROG)))
    window.open_character(FLAMMA.id)
    codex = widgets.codex_of(window.page())
    assert codex is not None
    click_rail(codex, chapter)
    return codex


@pytest.mark.shows("page/help")
@pytest.mark.shows("page/help | Filter topics box")
@pytest.mark.shows(
    "page/help | Topic list (this screen, reference, how-to guides, all pages)"
)
@pytest.mark.shows("page/help | Links inside a topic")
@pytest.mark.shows("page/shelf | Help button in the title bar")
def test_help_opens_on_the_chapter_on_show_and_goes_back_to_it(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    codex = on_the_sheet(window, sagas, "Virtues & Flaws")
    sheet = window.page()
    QTest.mouseClick(window.help.button, Qt.MouseButton.LeftButton)

    page = opened(window)
    assert window.crumb_names() == ["Sagas", "Durenmar", "Flamma", "Help"]
    assert page.where == "Flamma"
    assert listed(page, "THIS SCREEN") == [VF]
    assert listed(page, "REFERENCE") == ["About this App", "Keys"]
    assert first_line(page) == VF

    QTest.mouseClick(page.filter, Qt.MouseButton.LeftButton)
    QTest.keyClicks(page.filter, "no such topic?")
    assert (page.filter.text(), listed(page, "FOUND (0)")) == ("no such topic?", [])
    page.filter.clear()
    QTest.keyClicks(page.filter, "seat passcode")
    found = page.topics.topic_items()
    assert found and page.topics.currentItem() is found[0]
    page.filter.setText("seat passcode")
    page.show_topic("creation-worksheet-virtues")
    assert page.topics.topic_items() and page.topics.currentItem() is None
    page.filter.clear()
    page.show_topic("tab-virtues-flaws")

    follow(page, "Virtues and Flaws on the Worksheet")
    assert first_line(page) == "Virtues and Flaws on the Worksheet"
    chosen = page.topics.currentItem()
    assert chosen.text().strip() == "Creation Worksheet"
    choose(page, "Creation Worksheet")
    assert first_line(page) == "Creation Worksheet"
    visited: list[QUrl] = []
    monkeypatch.setattr(QDesktopServices, "openUrl", visited.append)
    page.page.anchorClicked.emit(QUrl(DOCS_URL))
    assert visited == [QUrl(DOCS_URL)]

    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.page() is sheet and sheet.isVisible() and codex.rail.hasFocus()
    assert window.crumb_names() == ["Sagas", "Durenmar", "Flamma"]
    assert widgets.chapter_of(sheet) == "Virtues & Flaws"


@pytest.mark.shows("page/shelf | ? and F1: Help on this page")
def test_the_keys_open_help_but_a_question_mark_typed_does_not(
    window: MainWindow, sagas: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delitem(help_over.CHAPTER_TOPICS[CharacterSheet], "Manage")
    on_the_sheet(window, sagas, "Manage")
    field = at(QLineEdit(window.page()), "a field")
    field.show()
    field.setFocus()
    QTest.keyClicks(field, "who?")
    assert field.text() == "who?" and window.help.page is None
    QTest.keyClick(field, Qt.Key.Key_F1)
    assert opened(window) and window.help.close()
    QTest.mouseClick(window.help.button, Qt.MouseButton.LeftButton)
    assert opened(window) and window.help.close() and field.hasFocus()

    window.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Question, Qt.KeyboardModifier.ShiftModifier)
    page = opened(window)
    # A page with no topic opens on Keys.
    assert page.topics.item(0).text() == "REFERENCE" and first_line(page) == "Keys"
    QTest.keyClick(window, Qt.Key.Key_F1)
    assert window.page() is page
    assert not page.go_there.isEnabled()


@pytest.mark.shows("page/help | Go there")
def test_go_there_turns_the_page_behind_help_to_the_topics_chapter(
    window: MainWindow, sagas: Path
):
    on_the_sheet(window, sagas, "Virtues & Flaws")
    window.help.open()
    page = opened(window)
    choose(page, "Creation Worksheet")
    assert not page.go_there.isEnabled()  # it is about another page
    choose(page, "The Character sheet: Description")
    page.page.anchorClicked.emit(QUrl("help:section-reputations"))
    QTest.mouseClick(page.go_there, Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Durenmar", "Flamma"]
    assert widgets.chapter_of(window.page()) == "Description"

    # Hermetic Magic topics apply to magi alone and return to that chapter.
    for topic in ("section-arts", "section-known-spells", "section-who-may-cast"):
        for who, there in ((GROG, False), (FLAMMA, True)):
            window.open_character(who.id)
            window.help.open()
            page = opened(window)
            page.show_topic(topic)
            assert page.go_there.isEnabled() == there
        QTest.mouseClick(page.go_there, Qt.MouseButton.LeftButton)
        assert widgets.chapter_of(window.page()) == "Hermetic Magic"


def test_what_changes_behind_help_shows_when_it_closes(window: MainWindow, sagas: Path):
    codex = on_the_sheet(window, sagas, "Description")
    window.resize(1000, 500)
    QTest.qWait(1)
    area = widgets.scroll_area_of(window.page())
    assert area is not None
    area.verticalScrollBar().setValue(40)
    assert area.verticalScrollBar().value() == 40 and codex.compact
    window.help.open()
    page = opened(window)
    page.filter.setText("the")
    page.show_topic("section-reputations")
    page.filter.setFocus()

    # A change to the saga leaves Help as it is. A theme draws it again.
    window.redraw_in_place()
    assert window.page() is page
    window.choose_theme("Flambeau", True)
    drawn = opened(window)
    assert drawn is not page and drawn.p == window.palette_
    assert (drawn.filter.text(), first_line(drawn)) == ("the", "Reputations")
    assert drawn.filter.hasFocus()

    QTest.keyClick(window, Qt.Key.Key_Escape)
    after, area = (f(window.page()) for f in (widgets.codex_of, widgets.scroll_area_of))
    assert isinstance(after, widgets.Codex) and isinstance(area, QScrollArea)
    assert after.p == window.palette_ != codex.p
    assert widgets.chapter_of(window.page()) == "Description"
    assert area.verticalScrollBar().value() == 40

    window.help.open()
    window.resize(1000, 900)
    QTest.qWait(1)
    crumb = window.crumbs.itemAt(4).widget()
    assert isinstance(crumb, QPushButton) and crumb.text() == "Flamma"
    crumb.click()
    assert widgets.codex_of(window.page()) is after and not after.compact

    # Opening any other page closes Help on the way.
    window.help.open()
    window.open_page(SAGA_CONTENT)
    assert window.help.page is None
    assert window.crumb_names() == ["Sagas", "Durenmar", "Saga Content"]


def test_every_topic_is_scrolled_to_and_every_chapters_topic_is_there(
    window: MainWindow, sagas: Path
):
    book = help_book()
    for topics in (help_over.PAGE_TOPICS, *help_over.CHAPTER_TOPICS.values()):
        assert set(topics.values()) <= book.topics.keys()

    window.resize(1000, 600)
    window.help.open()
    page = opened(window)
    assert listed(page, "THIS SCREEN") == ["The Sagas page"]
    bar = page.page.verticalScrollBar()
    for topic in book.topics.values():
        page.show_topic(topic.id)
        heading = topic.text.partition("\n")[0].lstrip("# ")
        assert first_line(page) == heading or bar.value() == bar.maximum()
        assert heading in page.page.toPlainText()
        assert (bar.value() == 0) == (topic.id == topic.page_id)
        document = page.page.document()
        last = document.documentLayout().blockBoundingRect(document.lastBlock())
        assert last.height() and last.bottom() <= bar.maximum() + bar.pageStep()

    title = "Personality Traits and Reputations on the Worksheet"
    page.filter.setText("reputations worksheet")
    tips = {item.text().strip(): item.toolTip() for item in page.topics.topic_items()}
    assert tips == {title: title}
    page.split.setSizes([700, 300])
    assert [item.toolTip() for item in page.topics.topic_items()] == [""]
