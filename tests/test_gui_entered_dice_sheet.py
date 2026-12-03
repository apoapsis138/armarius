"""I'll roll it on the desktop's war, tournament and sheet rolls: Take
Harm on a character's Health, the Roll on their Personality Traits, a
battle's Roll a Deployment Total among its Muster and Aftermath, and a
siege's Supplies Story or Spell among its Siege Actions, each clicked as
the user does, the die typed in its box and the result marked as entered
(answered without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, click, section_buttons
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from sagas import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import siege_actions, storage
from ars_magica_manager.entered_dice import ENTER
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Saga, ScoredTrait
from ars_magica_manager.rules import harm, options

FACE = {"face": "7"}


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _allowed(saga: Saga) -> MainWindow:
    saga.rule_options = {
        **saga.rule_options,
        options.ENTERED_DICE_ALLOWED: True,
    }
    storage.save_saga(saga)
    return MainWindow(saga_ids=[saga.id])


def _marked(window: MainWindow) -> bool:
    return any("(entered by" in words for _title, words in window.told)


def _button(page: QWidget, words: str) -> QPushButton:
    return next(b for b in page.findChildren(QPushButton) if b.text().strip() == words)


def _sheet(window: MainWindow, character_id: str) -> CharacterSheet:
    window.show_character(character_id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    return page


@pytest.mark.usefixtures("app")
def test_take_harm_takes_the_die_typed_and_marks_the_diary() -> None:
    """A day without food: a Stamina check against 3 (DE p. 407)."""
    saga = _sample_saga_with_covenant()
    window = _allowed(saga)
    page = _sheet(window, saga.characters[0].id)
    starving = {"kind": harm.DEPRIVATION, "deprived": "food", "periods": 1}
    asked = answering(window, {**starving, "dice": ENTER}, FACE, True)
    section_buttons(page, "Health")["Take Harm"].click()
    assert asked[0].windowTitle().startswith("Take Harm")
    diary = storage.load_saga(saga.id).characters[0].diary[-1]
    assert "(entered by" in diary.details


@pytest.mark.usefixtures("app")
def test_a_trait_roll_takes_the_die_typed() -> None:
    saga = _sample_saga_with_covenant()
    saga.characters[0].personality_traits = [ScoredTrait("Brave", 2)]
    window = _allowed(saga)
    page = _sheet(window, saga.characters[0].id)
    page.open_chapter("Description")
    asked = answering(window, {"dice": ENTER}, FACE)
    section_buttons(page, "Personality Traits")["Roll"].click()
    assert asked[0].windowTitle().startswith("Roll")
    assert _marked(window)


@pytest.mark.usefixtures("app")
def test_a_deployment_total_takes_the_die_typed() -> None:
    saga = everything_saga()
    window = _allowed(saga)
    window.go(window.trail)
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")
    who = saga.characters[0].id
    asked = answering(
        window, "Roll a Deployment Total", {"who": who, "dice": ENTER}, FACE
    )
    click(_button(page, "Muster and Aftermath"))
    assert asked[1].windowTitle() == "Roll Deployment"
    assert _marked(window)


@pytest.mark.usefixtures("app")
def test_a_spell_to_raise_the_siege_takes_the_die_typed() -> None:
    """Its resistance + a simple die against 12 (LoM p. 116)."""
    saga = everything_saga()
    window = _allowed(saga)
    window.open_siege(saga.sieges[0].id)
    page = window.page()
    assert page is not None
    raised = {"story": siege_actions.SPELL_RAISE, "resist": 3, "dice": ENTER}
    asked = answering(window, "A Supplies Story or Spell", raised, FACE)
    click(_button(page, "Siege Actions"))
    assert asked[1].windowTitle().startswith("A Supplies Story or Spell")
    assert _marked(window)
