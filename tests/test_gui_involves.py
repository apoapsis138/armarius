"""The desktop's Involves and In stories: a story Overview's Involves
adds a link to a place, a neighbour's Links offer Neighbour and Place, and
a story's card under a neighbour's In stories opens the story."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from gui_steps import answering, click, section_buttons
from PySide6.QtWidgets import QApplication, QLabel
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import MenuDrop
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Link, Saga


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _window(saga: Saga) -> MainWindow:
    storage.save_saga(saga)
    return MainWindow(saga_ids=[saga.id])


@pytest.mark.usefixtures("app")
def test_a_story_s_involves_add_links_a_place() -> None:
    saga = everything_saga()
    window = _window(saga)
    window.open_neighbour("crown")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    asked = answering(window, "Place", {"target_id": "drachenfels", "note": "lair"})
    click(section_buttons(page.codex.chapter(0), "Involves")["Add Link"])
    menu = asked[0]
    assert isinstance(menu, MenuDrop)
    assert {"Neighbour", "Place", "Laboratory"} <= set(menu.entries())
    crown = storage.load_saga(saga.id).neighbour("crown")
    assert crown is not None
    assert (crown.links[-1].kind, crown.links[-1].target_id) == (
        "places",
        "drachenfels",
    )
    window.close()


@pytest.mark.usefixtures("app")
def test_a_story_card_under_in_stories_opens_the_story() -> None:
    saga = everything_saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    crown.links.append(Link("places", "drachenfels"))
    window = _window(saga)
    window.show()
    window.open_neighbour("drachenfels")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    # On a neighbour's Overview, a card of its own under In stories.
    [card] = [
        card
        for card in page.codex.chapter(0).findChildren(ClickableCard)
        if any(
            label.text() == "The Hollow Crown" for label in card.findChildren(QLabel)
        )
    ]
    click(card)
    opened = window.page()
    assert isinstance(opened, NeighbourPage) and opened.neighbour.id == "crown"
    window.close()
