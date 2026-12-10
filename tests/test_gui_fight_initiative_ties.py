"""Initiative on the desktop: Next Blow clicked as the user does with
I'll roll it, Initiative asked first in a new fight, a tie's re-roll asked
for in the fight's own entered-dice window like the first roll (DE p.
394), each face typed in its box (answered without showing the dialogs,
gui_steps.answering), then the blow's window named for whose blow it is."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtWidgets import QApplication, QPushButton

from ars_magica_manager import storage
from ars_magica_manager.entered_dice import ALLOWED, ENTER
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.conflicts import FightPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Combatant, Fight, FightSide, Saga


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _page() -> tuple[MainWindow, Saga, FightPage]:
    fight = Fight(
        "Test fray",
        id="fray",
        sides=[
            FightSide("Ours", combatants=[Combatant("Quick", id="quick", init=10)]),
            FightSide(
                "Theirs", combatants=[Combatant("Slow", id="slow", init=10, soak=4)]
            ),
        ],
    )
    saga = Saga(id="ties", name="Ties", fights=[fight], who_rolls=ALLOWED)
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_fight("fray")
    page = window.page()
    assert isinstance(page, FightPage)
    assert window.saga is not None
    return window, window.saga, page


def test_a_ties_re_roll_is_entered_in_the_fights_dice_window(app: object) -> None:
    window, saga, page = _page()
    initiative = ({"face": str(f)} for f in (5, 5, 2, 7))
    blow = ({"face": str(f)} for f in (6, 3))
    asked = answering(window, {"dice": ENTER}, *initiative, {"dice": ENTER}, *blow)
    _click_next_blow(page)
    titles = [dialog.windowTitle() for dialog in asked]
    assert titles[3:5] == [
        "Quick's Initiative re-roll: stress die",
        "Slow's Initiative re-roll: stress die",
    ]
    assert saga.fights[0].order == ["slow", "quick"]


def _click_next_blow(page: FightPage) -> None:
    next(
        b for b in page.findChildren(QPushButton) if b.text().strip() == "Next Blow"
    ).click()


def test_next_blow_rolls_initiative_then_names_whose_blow_it_is(app: object) -> None:
    """Initiative is asked first, then the blow's window is
    titled for the unit acting (DE p. 394: rolled before anything is
    declared)."""
    window, saga, page = _page()
    saga.fights[0].sides[1].combatants[0].init = -60
    asked = answering(window, {"dice": ENTER}, {"face": "5"}, {"face": "2"}, None)
    _click_next_blow(page)
    titles = [dialog.windowTitle() for dialog in asked]
    assert titles[0] == "Initiative: Test fray"
    assert titles[-1] == "Next Blow: Quick"
    assert saga.fights[0].round == 1
