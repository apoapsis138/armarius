"""Pre-play aging's dice on the desktop: on a grog's Creation Worksheet,
Finishing Touches, Roll pre-play aging and Use the Grogs Aging Chart
with I'll roll it show Advance Season's dice table (forms/season_dice),
a row a year or a decade, and the faces typed are the dice the aging
plays. Answered without showing the dialogs (gui_steps.answering)."""

from __future__ import annotations

import os
import random

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication, QPushButton
from test_preplay_aging_dice import MARK, _saga

from ars_magica_manager import storage
from ars_magica_manager.entered_dice import ENTER, ROLL
from ars_magica_manager.forms.season_dice import SET_ALL
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.gui.worksheet import WorksheetPage
from ars_magica_manager.models import Saga


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _finishing(saga: Saga, words: str) -> tuple[MainWindow, QPushButton]:
    """The grog's worksheet open at Finishing Touches, and its button
    `words`."""
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_worksheet("g1")
    page = window.page()
    assert isinstance(page, WorksheetPage)
    page.open_step("finish")
    chapter = page.codex.pages.currentWidget()
    assert chapter is not None
    button = next(
        b for b in chapter.findChildren(QPushButton) if b.text().strip() == words
    )
    return window, button


@pytest.mark.usefixtures("app")
def test_roll_pre_play_aging_takes_the_year_s_die_typed() -> None:
    """One roll, at 35: a stress die + 4 (DE p. 391)."""
    saga = _saga(36)
    window, button = _finishing(saga, "Roll pre-play aging")
    asked = answering(window, {"dice": ENTER}, {SET_ALL: ENTER, "face_0": "5"})
    button.click()
    assert [d.windowTitle() for d in asked][1:] == ["Pre-play Aging Dice"]
    paul = storage.load_saga(saga.id).character("g1")
    assert paul is not None and paul.creation_conditions.aged_to == 35
    assert MARK in paul.diary[-1].details


@pytest.mark.usefixtures("app")
@pytest.mark.parametrize(
    ("choice", "bonus"), [({}, 1), (None, 0)], ids=["renew", "carry-on"]
)
def test_a_crisis_in_pre_play_aging_offers_the_ritual_again(
    monkeypatch: pytest.MonkeyPatch, choice: dict[str, str] | None, bonus: int
) -> None:
    """Every die a 9: a ritual of 1 ends in a Crisis at 41. {} presses Renew
    the ritual, None Carry on without it."""
    monkeypatch.setattr(random.Random, "randrange", lambda *_a, **_k: 9)
    saga = _saga(45)
    saga.characters[0].aging.longevity_modifier = 1
    window, button = _finishing(saga, "Roll pre-play aging")
    asked = answering(window, {"dice": ROLL}, choice)
    button.click()
    assert asked[-1].windowTitle() == "Longevity Ritual"
    paul = storage.load_saga(saga.id).character("g1")
    assert paul is not None and paul.creation_conditions.aged_to == 41
    assert paul.aging.longevity_modifier == bonus


@pytest.mark.usefixtures("app")
def test_the_grogs_aging_chart_takes_the_decade_s_die_typed() -> None:
    """One decade: a die of 3, under its points, shows the whole decade
    (Grogs p. 65)."""
    saga = _saga(45)
    window, button = _finishing(saga, "Use the Grogs Aging Chart")
    asked = answering(
        window,
        {"kind": "average", "dice": ENTER},
        {SET_ALL: ENTER, "face_0": "3"},
    )
    button.click()
    assert [d.windowTitle() for d in asked][1:] == ["The Aging Chart's Dice"]
    paul = storage.load_saga(saga.id).character("g1")
    assert paul is not None and paul.aging.apparent_age == 44
    assert MARK in paul.diary[-1].details
