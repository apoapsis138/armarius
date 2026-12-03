"""I'll roll it on the desktop's Faerie and mystery rolls: Ars Fabulosa
among Dealings with Faerie, Dream Working under Magic Outside the Lab,
Hubris beside a Verditius's Personality Traits and Invoke God's Aid
under Faith, each clicked as the user does, the die typed in its box and
the result marked as entered (answered without showing the dialogs,
gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication, QPushButton

from ars_magica_manager import storage
from ars_magica_manager.entered_dice import ENTER
from ars_magica_manager.forms import hubris, tmre_dreams
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga
from tests.test_entered_dice_forms import (
    _dream_saga,
    _faerie_saga,
    _hubris_saga,
    _mystic_saga,
)


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _window(saga: Saga, on: str) -> tuple[MainWindow, CharacterSheet]:
    """`saga` (entered dice allowed) saved and open on the character `on`."""
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(on)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return window, page


def _deed(page: CharacterSheet, words: str) -> QPushButton:
    """The button called `words` on the Deeds chapter."""
    page.open_chapter("Deeds")
    shown = page.codex.pages.currentWidget()
    assert shown is not None
    found = [b for b in shown.findChildren(QPushButton) if b.text().strip() == words]
    assert found, f"no {words!r} among the Deeds"
    return found[0]


def _marked(window: MainWindow) -> bool:
    return any("(entered by" in words for _title, words in window.told)


def test_ars_fabulosa_takes_the_dice_typed(app: object) -> None:
    window, page = _window(_faerie_saga(), "b")
    asked = answering(
        window, {"trait_0": True, "might": "8", "dice": ENTER}, {"face": "7"}
    )
    _deed(page, "Ars Fabulosa").click()
    assert asked[0].windowTitle().startswith("Ars Fabulosa")
    assert len(asked) == 2 and _marked(window)


def test_dream_working_takes_the_die_typed(app: object) -> None:
    window, page = _window(_dream_saga(), "m")
    page.open_chapter("Hermetic Magic")
    answers = {"roll": tmre_dreams.AWARE, "dreamer": "p", "dice": ENTER}
    asked = answering(window, answers, {"face": "7"})
    section_buttons(page, "Magic Outside the Lab")["Dream Working"].click()
    assert asked[0].windowTitle() == "Dream Working: Morphea"
    assert any("Ivan notices the travelers" in words for _t, words in window.told)
    assert len(asked) == 2 and _marked(window)


def test_resisting_a_vendetta_takes_the_die_typed(app: object) -> None:
    window, page = _window(_hubris_saga(), "m")
    page.open_chapter("Description")
    answers = {"what": hubris.RESIST, "resisting": "3", "dice": ENTER}
    asked = answering(window, answers, {"face": "7"})
    section_buttons(page, "Personality Traits")["Hubris"].click()
    assert asked[0].windowTitle().startswith("Hubris: ")
    assert len(asked) == 2 and _marked(window)


def test_gods_aid_takes_the_die_typed(app: object) -> None:
    window, page = _window(_mystic_saga(), "c")
    page.open_chapter("Religion")
    asked = answering(window, {"aim": "the fight", "dice": ENTER}, {"face": "7"})
    section_buttons(page, "Faith")["Invoke God's Aid"].click()
    assert asked[0].windowTitle().startswith("Invoke God's Aid")
    assert len(asked) == 2 and _marked(window)
