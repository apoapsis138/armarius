"""I'll roll it on the desktop's covenant and character rolls: a ship's
Stress Check among the covenant's Ships, the Disguise Roll on a
character's Covers and Command the Beast on a hound's Personality
Traits, each clicked as the user does, the die typed in its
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

from ars_magica_manager import storage
from ars_magica_manager.entered_dice import ENTER
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.covenant import CovenantPage
from ars_magica_manager.gui.ships import ShipEntry
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    Ability,
    AnimalForm,
    Character,
    DeepCover,
    Possession,
    Saga,
    Ship,
)
from ars_magica_manager.rules import options
from ars_magica_manager.rules.xp import ability_xp


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    """The sample saga with entered dice allowed, a ship, and a deep cover
    for its magus."""
    saga = _sample_saga_with_covenant()
    saga.rule_options = {options.ENTERED_DICE_ALLOWED: True}
    saga.covenants[0].possessions.append(
        Possession(
            id="grauwal",
            kind="ship",
            name="Grauwal",
            ship=Ship(ship_type="buss", kind_name="Small cog", quality="Standard"),
        )
    )
    saga.characters[0].covers = [DeepCover("Reynard", reputation_xp=15)]
    storage.save_saga(saga)
    return saga


def _marked(window: MainWindow) -> bool:
    return any("(entered by" in words for _title, words in window.told)


def test_a_ships_stress_check_takes_the_die_typed(app: object) -> None:
    saga = _saga()
    window = MainWindow(saga_ids=[saga.id])
    window.open_covenant("cov1")
    page = window.page()
    assert isinstance(page, CovenantPage)
    page.codex.open_chapter("Inventory")
    chapter = page.codex.chapter(page.codex.chapters().index("Inventory"))
    chapter.findChildren(ShipEntry)[0].clicked()
    asked = answering(window, {"dice": ENTER}, {"face": "7"})
    section_buttons(page, "Ships")["Stress Check"].click()
    assert asked[0].windowTitle().startswith("Stress Check")
    assert _marked(window)
    diary = storage.load_saga(saga.id).covenants[0].diary[-1]
    assert diary.name == "Stress Check: Grauwal"


def test_the_disguise_roll_takes_the_die_typed(app: object) -> None:
    saga = _saga()
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Description")
    asked = answering(window, {"dice": ENTER}, {"face": "7"})
    section_buttons(page, "Covers")["Disguise Roll"].click()
    assert asked[0].windowTitle().startswith("Disguise Roll")
    assert _marked(window)


def test_command_the_beast_takes_the_die_typed(app: object) -> None:
    saga = _saga()
    handler = saga.characters[0]
    handler.abilities.append(Ability("Animal Handling", xp=ability_xp(4)))
    hound = Character(
        id="brag", name="Brag", type="companion", animal=AnimalForm("clawed", "Dog")
    )
    saga.characters.append(hound)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character("brag")
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter("Description")
    answers = {"commander": handler.id, "task": "unusual", "dice": ENTER}
    asked = answering(window, answers, {"face": "7"})
    section_buttons(page, "Personality Traits")["Command the Beast"].click()
    assert asked[0].windowTitle() == "Command the Beast: Brag"
    assert _marked(window)
