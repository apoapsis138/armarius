"""Wizard's Twilight on the desktop, asked after Advance Season: a botched
lab work's Disaster takes the magus to the edge of Twilight, the season
is played and kept, and the form that follows has a row for them, Resist
or Enter; choosing Enter rolls no avoidance (DE pp. 228, 275). Answered
without showing the dialogs (gui_steps.answering)."""

from __future__ import annotations

import os
from functools import partial

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication
from test_season_twilight import TWO_ZEROES, _Dice, _saga, _twilight_notes

from ars_magica_manager import storage
from ars_magica_manager.forms import advance as advance_forms
from ars_magica_manager.forms import warping_response
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.forms import FieldsDialog
from ars_magica_manager.gui.window import MainWindow


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def test_advance_season_asks_after_a_lab_botch_and_enters_twilight(app, monkeypatch):
    saga = _saga()
    storage.save_saga(saga)
    dice = _Dice(*TWO_ZEROES)
    monkeypatch.setattr(
        advance_forms,
        "advance_season",
        partial(advance_forms.advance_season, rng=lambda: dice),
    )
    window = MainWindow(saga_ids=[saga.id])
    assert window.season_panel is not None
    # Advance Time, as it opens; Interruptions left as they are; then Twilight.
    asked = answering(window, {}, {}, {"answer_0": warping_response.ENTER})
    window.season_panel.click()
    forms = [d for d in asked if isinstance(d, FieldsDialog)]
    assert forms[-1].windowTitle() == warping_response.ROLL
    saved = storage.load_saga(saga.id)
    assert saved.current_season == "Summer"
    notes = _twilight_notes(saved.characters[0])
    assert "The magus chooses to enter Twilight." in notes
    assert "Avoiding Twilight" not in notes
    window.close()
