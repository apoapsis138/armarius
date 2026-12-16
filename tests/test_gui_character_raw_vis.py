"""Raw Vis in a companion's Inventory, clicked on the desktop."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication, QTableView
from sagas import _sample_saga_with_covenant

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Character


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _inventory(window: MainWindow) -> CharacterSheet:
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Inventory")
    return page


def _vis(saga_id: str, character_id: str) -> dict[str, int]:
    character = storage.load_saga(saga_id).character(character_id)
    assert character is not None
    return dict(character.raw_vis)


@pytest.mark.usefixtures("app")
def test_a_companion_adds_raw_vis_and_gives_it_to_a_magus() -> None:
    saga = _sample_saga_with_covenant()
    saga.characters.append(Character(id="comp1", name="Hugo", type="companion"))
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character("comp1")

    answering(window, {"art": "vim", "pawns": "3"})
    section_buttons(_inventory(window), "Raw Vis")["Add"].click()
    assert _vis(saga.id, "comp1") == {"vim": 3}

    page = _inventory(window)
    buttons = section_buttons(page, "Raw Vis")
    view = buttons["Give"].parentWidget().parentWidget().findChild(QTableView)
    assert view is not None
    view.selectRow(0)
    answering(window, {"count": "2", "to": "character:char1"})
    buttons["Give"].click()
    assert _vis(saga.id, "comp1") == {"vim": 1}
    assert _vis(saga.id, "char1").get("vim") == 2
    window.close()
