"""The desktop's Conditions section: Edit keeps a spell's aid to Recovery
up past its Duration (DE p. 406), and End takes a Condition off (answered
without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication
from sagas import _sample_saga_with_covenant

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Condition, Modifier
from ars_magica_manager.rules import conditions


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def test_edit_ticks_kept_up_on_a_spells_aid(app):
    saga = _sample_saga_with_covenant()
    character = saga.characters[0]
    character.conditions = [
        Condition(
            "Magical aid",
            spell_id="purification",
            spell_name="Purification of the Festering Wounds",
            modifiers=[Modifier(conditions.MAGICAL_AID, amount=9)],
            duration="Moon",
        )
    ]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(character.id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Description")
    buttons = section_buttons(page, "Conditions")
    assert list(buttons) == ["Edit", "End"]
    asked = answering(window, {"kept_up": True})
    buttons["Edit"].click()
    assert len(asked) == 1
    [held] = storage.load_saga(saga.id).characters[0].conditions
    assert held.kept_up
