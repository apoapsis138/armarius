"""I'll roll it on the desktop's magic outside Hermetic casting: a hedge
wizard's Cast a Power beside their Abilities, and Craft by Magic under
Magic Outside the Lab, each clicked as the user does, the die typed in its
box and the result marked as entered (answered without showing the
dialogs, gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication
from sagas import _sample_saga_with_covenant

from ars_magica_manager import entered_dice, storage
from ars_magica_manager.entered_dice import ENTER
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules.xp import ability_xp


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _witch() -> Character:
    """A folk witch who heals (Hedge Magic RE)."""
    witch = Character(id="w", name="Grete", type="companion")
    witch.traditions = ["trad_folk_witches"]
    witch.virtues_flaws = [VirtueFlawInstance("vf_the_gift")]
    witch.characteristics = Characteristics(stamina=2)
    witch.abilities = [Ability("Healing", xp=ability_xp(4))]
    # A Light Wound's Corpus vis (Hedge Magic RE p. 38).
    witch.raw_vis = {"corpus": 3}
    return witch


def _window(on: str = "") -> tuple[MainWindow, Saga, CharacterSheet]:
    """The sample saga with entered dice allowed and the witch in it, open
    on the character `on` (the sample magus when blank)."""
    saga = _sample_saga_with_covenant()
    saga.characters.append(_witch())
    saga.who_rolls = entered_dice.ALLOWED
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(on or saga.characters[0].id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return window, saga, page


def _marked(window: MainWindow) -> bool:
    return any("(entered by" in words for _title, words in window.told)


def test_cast_a_power_takes_the_die_typed(app: object) -> None:
    window, _saga, page = _window("w")
    page.open_chapter("Abilities")
    asked = answering(window, {"level": "6", "dice": ENTER}, {"face": "7"})
    section_buttons(page, "Abilities")["Cast a Power"].click()
    assert asked[0].windowTitle() == "Cast a Power: Grete"
    assert any("Stress die 7" in words for _title, words in window.told)
    assert _marked(window)


def test_craft_by_magic_takes_the_die_typed(app: object) -> None:
    window, saga, page = _window()
    page.open_chapter("Hermetic Magic")
    asked = answering(window, {"dice": ENTER}, {"face": "7"})
    section_buttons(page, "Magic Outside the Lab")["Craft by Magic"].click()
    name = saga.characters[0].name
    assert asked[0].windowTitle() == f"Craft by Magic: {name}"
    assert any(" + 7 = " in words for _title, words in window.told)
    assert _marked(window)
