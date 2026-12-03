"""Cast a Ritual through a Wizard's Vigil from the character sheet: the
Known Spells button, the Vigil tick and a choice for each member."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication

from ars_magica_manager import storage
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.window import MainWindow
from tests.test_cast_ritual_vigil import _saga


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_a_ritual_cast_through_a_vigil_goes_in_every_member_s_diary(app: object):
    saga, magus = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(magus.id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Hermetic Magic")
    asked = answering(
        window,
        {
            cast_ritual.VIGIL: True,
            cast_ritual.vigil_key("b"): cast_ritual.CASTS,
            cast_ritual.vigil_key("k"): cast_ritual.CASTS,
        },
    )
    section_buttons(page, "Known Spells")["Cast a Ritual"].click()
    assert asked[0].windowTitle().startswith("Cast a Ritual")
    saved = storage.load_saga(saga.id)
    for member_id in ("m", "b", "k"):
        member = saved.character(member_id)
        assert member is not None
        entry = member.diary[-1]
        assert entry.name == "Cast a Ritual: The Stone Wall"
        assert "Wizard's Vigil" in entry.details
