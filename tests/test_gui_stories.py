"""A story on the desktop: its page opening on its Overview (the records
it Involves as cards that open them, its latest chapter's link to its
Diary), Take Up the Tale and Resolve on its own page, and a covenant
Diary's Story Event line opening the story it names."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, buttons, section_buttons
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget
from sagas import _sample_saga_with_covenant, everything_saga

from ars_magica_manager import storage, stories, story_lines, viewing
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import CHAPTER, Link


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _window() -> tuple[MainWindow, str]:
    """The sample saga, its covenant played, with a Tale begun by a Story
    Event line in its Diary; the Tale's id."""
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    covenant.played = True
    story, _line = story_lines.make(saga, covenant, "The Miller's Daughter")
    storage.save_saga(saga)
    return MainWindow(saga_ids=[saga.id]), story.id


def _saved_story(window: MainWindow, story_id: str):
    assert window.saga is not None
    found = storage.load_saga(window.saga.id).neighbour(story_id)
    assert found is not None
    return found


def test_take_up_the_tale_on_a_story_s_page_writes_a_chapter(app: QApplication) -> None:
    window, story_id = _window()
    window.open_neighbour(story_id)
    page = window.page()
    assert isinstance(page, NeighbourPage)
    answering(window, {"words": "We met the miller."})
    (take_up,) = buttons(page, "Take Up the Tale")
    take_up.click()
    saved = _saved_story(window, story_id)
    assert saved.details["diary"][-1]["text"] == "We met the miller."
    assert window.saga is not None
    chapter = storage.load_saga(window.saga.id).covenants[0].diary[-1]
    assert (chapter.category, chapter.story_id) == (CHAPTER, story_id)


def test_resolve_on_a_story_s_page_tells_it_and_asks_how_it_ended(
    app: QApplication,
) -> None:
    window, story_id = _window()
    window.open_neighbour(story_id)
    page = window.page()
    assert isinstance(page, NeighbourPage)
    asked = answering(window, True, {"words": "She wed the miller."})
    (resolve,) = buttons(page, "Resolve")
    resolve.click()
    assert [d.windowTitle() for d in asked][1].startswith("How the Tale Ended")
    saved = _saved_story(window, story_id)
    assert stories.is_told(saved)
    assert saved.details["diary"][-1]["text"] == "She wed the miller."
    # A told story is resolved no more.
    page = window.page()
    assert page is not None and buttons(page, "Resolve") == []


def _crown_window() -> MainWindow:
    """The Hollow Crown of everything_saga, led by the archbishop and
    involving Soest too, with a chapter written, open on its page."""
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links += [Link("neighbours", "soest"), Link("neighbours", "cologne")]
    crown.details["lead"] = "neighbours:cologne"
    crown.details["diary"] = [
        {"year": 1219, "season": "Spring", "text": "They met the king."}
        | {"chapter": True}
    ]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour("crown")
    return window


def _card(page: QWidget, name: str) -> ClickableCard:
    return next(
        card
        for card in page.findChildren(ClickableCard)
        if any(label.text() == name for label in card.findChildren(QLabel))
    )


def _texts(widget: QWidget) -> list[str]:
    return [label.text() for label in widget.findChildren(QLabel)]


def test_a_story_opens_on_its_overview_and_stages_has_no_facts_head(
    app: QApplication,
) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    assert page.chapters()[0] == "Overview"
    assert page.codex.rail.currentRow() == 0
    overview = page.codex.chapter(0)
    assert "Where it stands" in _texts(overview)
    assert "Antagonist" in _texts(overview)
    stages = page.codex.chapter(page.chapters().index("Stages"))
    assert "Antagonist" not in _texts(stages)
    assert "Movement" not in _texts(stages)


def test_open_on_involves_opens_the_chosen_card_s_record(app: QApplication) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    # The Overview's Involves, not the Links chapter's table.
    open_button = section_buttons(page.codex.chapter(0), "Involves")["Open"]
    assert not open_button.isEnabled()
    _card(page, "Soest").clicked()
    assert open_button.isEnabled()
    open_button.click()
    assert window.crumb_names()[-1] == "Soest"


def test_a_double_click_on_a_card_opens_its_record(app: QApplication) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    card = _card(page, "Archbishop of Cologne")
    QTest.mouseDClick(card, Qt.MouseButton.LeftButton)
    assert window.crumb_names()[-1] == "Archbishop of Cologne"


def test_the_latest_chapter_s_link_opens_the_diary(app: QApplication) -> None:
    window = _crown_window()
    page = window.page()
    assert isinstance(page, NeighbourPage)
    [line] = [
        label
        for label in page.codex.chapter(0).findChildren(QLabel)
        if "They met the king." in label.text()
    ]
    line.linkActivated.emit("diary")
    assert page.chapters()[page.codex.rail.currentRow()] == "Diary"


def test_a_player_s_overview_has_no_clock_nor_lead_marker(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.known = True
    crown.links.append(Link("neighbours", "soest"))
    crown.details["lead"] = "neighbours:soest"
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        page = NeighbourPage(saga, crown, PALETTES[0])
        words = " ".join(_texts(page.codex.chapter(0)))
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert "Stage reached" in words
    assert "Soest" in words
    assert "Clock" not in words and "■" not in words
    assert "Next" not in words
    assert "lead" not in words.lower()


def test_a_card_s_note_shows_as_typed(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links = [Link("neighbours", "soest", "<old lair> by the river")]
    page = NeighbourPage(saga, crown, PALETTES[0])
    [note] = [
        label
        for label in _card(page, "Soest").findChildren(QLabel)
        if "by the river" in label.text()
    ]
    assert note.textFormat() == Qt.TextFormat.PlainText


def test_an_undated_latest_chapter_still_opens_the_diary(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.details["diary"] = [{"text": "They met the king.", "chapter": True}]
    page = NeighbourPage(saga, crown, PALETTES[0])
    [line] = [
        label
        for label in page.codex.chapter(0).findChildren(QLabel)
        if "met the king." in label.text()
    ]
    assert 'href="diary"' in line.text()


def test_a_story_involving_no_one_says_so_at_any_width(app: QApplication) -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links = []
    page = NeighbourPage(saga, crown, PALETTES[0])
    page.resize(1600, 900)
    page.show()
    QApplication.processEvents()
    page.resize(900, 700)
    QApplication.processEvents()
    assert "Involves no one yet: Add Link names a person, place or covenant." in _texts(
        page.codex.chapter(0)
    )
    page.close()


def test_a_diary_line_opens_the_story_it_names(app: QApplication) -> None:
    window, _story_id = _window()
    assert window.saga is not None
    window.open_covenant(window.saga.covenants[0].id)
    page = window.page()
    assert isinstance(page, CovenantPage)
    line = next(
        card
        for card in page.findChildren(ClickableCard)
        if any(
            "The Miller's Daughter" in label.text()
            for label in card.findChildren(type(page.inspector.title))
        )
    )
    line.clicked()
    section_buttons(page, "Diary")["Open the Story"].click()
    assert isinstance(window.page(), NeighbourPage)
    assert window.crumb_names()[-1] == "The Miller's Daughter"
