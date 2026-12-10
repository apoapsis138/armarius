"""Advance Season's dice on the desktop: with entered dice allowed, the
Advance Season button under the chapters asks "Enter any dice this
season?" and shows the season's dice table; a row entered is the die the
season plays (forms/season_dice.py). Answered without showing the dialogs
(gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication
from test_season_dice import MARK, QUESTION, _magus_diary, _vis_saga

from ars_magica_manager import storage
from ars_magica_manager.entered_dice import APP_MARK, ENTER, EVERY_DIE
from ars_magica_manager.forms.season_dice import APP_REST
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import ConfirmDialog, FieldsDialog
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.rules.xp import art_xp


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def test_advance_season_asks_for_the_dice_and_plays_the_row_entered(app):
    saga = _vis_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.season_panel is not None
    asked = answering(window, {}, True, {"dice_0": ENTER, "face_0": 6})
    window.season_panel.click()
    questions = [d.question for d in asked if isinstance(d, ConfirmDialog)]
    assert QUESTION in questions
    tables = [d for d in asked if isinstance(d, FieldsDialog)]
    assert [t.windowTitle() for t in tables] == ["Advance Time", "The Season's Dice"]
    saved = storage.load_saga(saga.id)
    assert saved.current_season == "Summer"
    assert saved.characters[0].arts["creo"].xp == art_xp(10) + 6
    assert MARK in _magus_diary(saved)
    window.close()


def test_under_every_die_entered_the_check_hands_the_rest_to_the_app(app):
    saga = _vis_saga()
    saga.who_rolls = EVERY_DIE
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    assert window.season_panel is not None
    asked = answering(window, {}, {APP_REST: True})
    window.season_panel.click()
    questions = [d.question for d in asked if isinstance(d, ConfirmDialog)]
    assert QUESTION not in questions
    tables = [d for d in asked if isinstance(d, FieldsDialog)]
    assert [t.windowTitle() for t in tables] == ["Advance Time", "The Season's Dice"]
    saved = storage.load_saga(saga.id)
    assert saved.current_season == "Summer"
    assert APP_MARK in _magus_diary(saved)
    window.close()
