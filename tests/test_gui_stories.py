"""A story on the desktop: Take Up the Tale and Resolve on its own page,
and a covenant Diary's Story Event line opening the story it names."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, buttons, section_buttons
from PySide6.QtWidgets import QApplication
from sagas import _sample_saga_with_covenant

from ars_magica_manager import storage, stories, story_lines
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import CHAPTER


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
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


def test_take_up_the_tale_on_a_story_s_page_writes_a_chapter(app):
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


def test_resolve_on_a_story_s_page_tells_it_and_asks_how_it_ended(app):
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


def test_a_diary_line_opens_the_story_it_names(app):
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
