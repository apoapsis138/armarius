"""A story's own actions on the desktop, clicked as the user does: Begin
This Story, Delay or Hasten, Reveal to and Hide from the Players, its
Involves' Edit and Delete; and a record that is no story offering a
Neighbour and a Place on its Links' Add."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, buttons, click, section_buttons
from PySide6.QtWidgets import QApplication, QWidget
from support import everything_saga

from ars_magica_manager import storage, stories
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import MenuDrop
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Link, Neighbour, Saga


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _crown_page(saga: Saga) -> tuple[MainWindow, NeighbourPage]:
    """The saga saved and opened on The Hollow Crown's page."""
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour("crown")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    page.codex.open_chapter("Manage")  # More's actions
    return window, page


def _saved(saga: Saga, record_id: str = "crown") -> Neighbour:
    found = storage.load_saga(saga.id).neighbour(record_id)
    assert found is not None
    return found


def _overview(page: NeighbourPage) -> QWidget:
    """The story's Overview, where its Involves is edited."""
    return page.codex.chapter(page.chapters().index("Overview"))


def _crown(saga: Saga) -> Neighbour:
    found = saga.neighbour("crown")
    assert found is not None
    return found


@pytest.mark.usefixtures("app")
def test_begin_this_story_starts_a_dormant_story() -> None:
    saga = everything_saga()
    _crown(saga).details[stories.DORMANT] = True
    window, page = _crown_page(saga)
    asked = answering(window, True)
    (begin,) = buttons(page, "Begin This Story")
    begin.click()
    assert asked[0].windowTitle() == "Begin This Story"
    assert not stories.is_dormant(_saved(saga))
    page = window.page()
    assert page is not None and buttons(page, "Begin This Story") == []
    window.close()


@pytest.mark.usefixtures("app")
def test_delay_or_hasten_delays_a_dated_story_with_its_reason() -> None:
    saga = everything_saga()
    window, page = _crown_page(saga)
    answering(window, {"by": 2, "reason": "the bridge was burned"})
    (delay,) = buttons(page, "Delay or Hasten")
    delay.click()
    saved = _saved(saga)
    assert stories.delay(saved) == 2
    assert "the bridge was burned" in saved.details["diary"][-1]["text"]
    window.close()


@pytest.mark.usefixtures("app")
def test_reveal_and_hide_from_a_story_s_page() -> None:
    saga = everything_saga()
    _crown(saga).known = False
    window, page = _crown_page(saga)
    answering(window, True)
    (reveal,) = buttons(page, "Reveal to the Players")
    reveal.click()
    assert _saved(saga).known
    page = window.page()
    assert page is not None
    answering(window, True)
    (hide,) = buttons(page, "Hide from the Players")
    hide.click()
    assert not _saved(saga).known
    window.close()


@pytest.mark.usefixtures("app")
def test_a_story_s_involves_edits_and_deletes_its_link() -> None:
    saga = everything_saga()
    _crown(saga).links = [Link("places", "drachenfels", "lair")]
    window, page = _crown_page(saga)
    answering(window, {"note": "its old lair"})
    section_buttons(_overview(page), "Involves")["Edit"].click()
    assert [(k.target_id, k.note) for k in _saved(saga).links] == [
        ("drachenfels", "its old lair")
    ]
    page = window.page()
    assert isinstance(page, NeighbourPage)
    asked = answering(window, True)
    section_buttons(_overview(page), "Involves")["Delete"].click()
    assert asked, "Delete asks first"
    assert _saved(saga).links == []
    window.close()


@pytest.mark.usefixtures("app")
def test_a_neighbour_s_links_add_offers_a_neighbour_and_a_place() -> None:
    saga = everything_saga()
    saga.neighbours.append(Neighbour(id="mark", name="Count of Mark", kind="lord"))
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour("mark")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    page.codex.open_chapter("Overview")
    asked = answering(window, "Place", {"target_id": "drachenfels"})
    click(section_buttons(page, "Links")["Add Link"])
    menu = asked[0]
    assert isinstance(menu, MenuDrop)
    assert {"Neighbour", "Place"} <= set(menu.entries())
    assert [(k.kind, k.target_id) for k in _saved(saga, "mark").links] == [
        ("places", "drachenfels")
    ]
    window.close()
