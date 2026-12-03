"""I'll roll it on the desktop's faith and learning: Invoke a Saint on
Faith, Perform an Exorcism on Holy Orders, a Disputatio on Deeds and
Circulate a Text on a Tribunal's Arguments, each clicked as the user does,
the dice typed in their boxes and the result marked as entered (answered
without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication, QPushButton
from sagas import _sample_saga_with_covenant

from ars_magica_manager import devotion, storage
from ars_magica_manager.entered_dice import ENTER
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.character_sheet import CharacterSheet
from ars_magica_manager.gui.ledger_rows import LedgerRow
from ars_magica_manager.gui.tribunal import TribunalPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    Ability,
    Argument,
    Book,
    Character,
    Characteristics,
    PolemicText,
    Saga,
    Tribunal,
)
from ars_magica_manager.rules import options
from ars_magica_manager.rules.xp import ability_xp

SEVEN = {"face": "7"}


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    """The sample saga with entered dice allowed, a schoolman to dispute
    with, and a polemic not yet out."""
    saga = _sample_saga_with_covenant()
    saga.rule_options = {options.ENTERED_DICE_ALLOWED: True}
    hugh = Character(id="hugh", name="Hugh", type="companion")
    hugh.covenant_id = saga.characters[0].covenant_id
    hugh.characteristics = Characteristics(communication=2, perception=1)
    hugh.abilities = [Ability("Artes Liberales", xp=ability_xp(3))]
    saga.characters.append(hugh)
    author = saga.characters[0]
    saga.books.append(
        Book(
            id="charters",
            name="On Charters",
            type="Ability Summa",
            ability="Code of Hermes",
            level=4,
            quality=11,
            author_id=author.id,
        )
    )
    argument = Argument("Covenants may hold charters", ideal="Charters")
    argument.texts.append(PolemicText(book_id="charters", author_id=author.id))
    saga.tribunals.append(Tribunal(id="rhine", name="Rhine", arguments=[argument]))
    return saga


def _sheet(saga: Saga, chapter: str) -> tuple[MainWindow, CharacterSheet]:
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show_character(saga.characters[0].id)
    page = window.page()
    assert isinstance(page, CharacterSheet)
    page.open_chapter(chapter)
    return window, page


def _marked(window: MainWindow) -> bool:
    return any("(entered by" in words for _title, words in window.told)


def test_invoke_a_saint_asks_both_dice_in_turn(app: object) -> None:
    saga = _saga()
    window, page = _sheet(saga, "Religion")
    saint = {"saint": devotion.OTHER, "other": "Saint Edmund", "dice": ENTER}
    asked = answering(window, saint, SEVEN, SEVEN)
    section_buttons(page, "Faith")["Invoke a Saint"].click()
    name = saga.characters[0].name
    assert [d.windowTitle() for d in asked[1:]] == [
        f"{name}'s invocation",
        f"The storyguide's die against {name} (15 + a simple die, in secret)",
    ]
    assert _marked(window)


def test_perform_an_exorcism_takes_the_die_typed(app: object) -> None:
    saga = _saga()
    saga.characters[0].church.grade = "Exorcist"
    window, page = _sheet(saga, "Religion")
    asked = answering(window, {"dice": ENTER}, SEVEN)
    section_buttons(page, "Holy Orders")["Perform an Exorcism"].click()
    assert len(asked) == 2
    assert _marked(window)


def test_a_disputatio_is_kept_with_its_dice_marked(app: object) -> None:
    saga = _saga()
    window, page = _sheet(saga, "Deeds")
    faces = [SEVEN] * 6
    asked = answering(
        window, {"against": "hugh", "exchanges": "1", "dice": ENTER}, *faces, "Keep"
    )
    shown = page.codex.pages.currentWidget()
    assert shown is not None
    [button] = [
        b for b in shown.findChildren(QPushButton) if b.text().strip() == "Disputatio"
    ]
    button.click()
    assert len(asked) == 8
    kept = storage.load_saga(saga.id)
    both = [kept.characters[0], kept.character("hugh")]
    assert all(c is not None and "(entered by" in c.diary[-1].details for c in both)


def test_circulate_a_text_takes_the_die_typed(app: object) -> None:
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_tribunal("rhine")
    page = window.page()
    assert isinstance(page, TribunalPage)
    page.codex.open_chapter("Arguments")
    # The arguments' rows, then the texts': the polemic is the last.
    page.findChildren(LedgerRow)[-1].clicked()
    asked = answering(window, {"dice": ENTER}, SEVEN)
    section_buttons(page, "Texts")["Circulate a Text"].click()
    assert asked[1].windowTitle() == "The Circulation Roll"
    assert any(" + 7 = " in words for _title, words in window.told)
    assert _marked(window)
