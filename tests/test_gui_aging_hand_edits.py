"""Aging Points typed in Edit Aging, from the sheet and the Creation
worksheet (DE p. 392)."""

from __future__ import annotations

from typing import Any

import pytest
from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QPushButton
from sagas import _sample_saga_with_covenant
from test_gui_entered_dice_sheet import _allowed, _magus, _sheet, app  # noqa: F401

from ars_magica_manager import storage
from ars_magica_manager.gui.forms import FieldsDialog


def _five_in_stamina(form: FieldsDialog, key: str) -> None:
    form.inputs[key].boxes["stamina"].setText("5")


def _saved(saga_id: str, magus_id: str) -> Any:
    magus = storage.load_saga(saga_id).character(magus_id)
    assert magus is not None
    return magus.aging


@pytest.mark.usefixtures("app")
def test_the_sheet_s_edit_saves_the_aging_points_grid() -> None:
    saga = _sample_saga_with_covenant()
    magus_id = _magus(saga)
    window = _allowed(saga)
    page = _sheet(window, magus_id)
    page.open_chapter("Description")
    answering(window, {"aging_points": _five_in_stamina})
    section_buttons(page, "Aging")["Edit"].click()
    aging = _saved(saga.id, magus_id)
    assert (aging.aging_points, aging.decrepitude) == ({"stamina": 5}, 1)


@pytest.mark.usefixtures("app")
def test_the_worksheet_s_edit_aging_saves_the_aging_points_grid() -> None:
    saga = _sample_saga_with_covenant()
    magus_id = _magus(saga)
    magus = saga.character(magus_id)
    assert magus is not None
    magus.in_creation = True
    magus.background.year_born = saga.current_year - 60
    window = _allowed(saga)
    window.open_worksheet(magus_id)
    page = window.page()
    page.open_step("gauntlet")
    chapter = page.codex.pages.currentWidget()
    button = next(
        b
        for b in chapter.findChildren(QPushButton)
        if b.text().strip().startswith("Edit Aging")
    )
    answering(window, {"aging_points": _five_in_stamina})
    button.click()
    assert _saved(saga.id, magus_id).aging_points == {"stamina": 5}
