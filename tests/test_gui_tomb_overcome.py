"""I'll roll it on a tomb's Overcome It: a trap's and a ward's Overcome It
on the Tomb tab, each clicked as the user does, the die typed in its box
and the turn's line marked as entered (Lands of the Nile pp. 32-33, 42;
answered without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication

from ars_magica_manager import storage
from ars_magica_manager.entered_dice import ENTER
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.region import LedgerRow, NeighbourPage
from ars_magica_manager.gui.window import MainWindow
from tests.test_tombs_entered_dice import MARK, _saga


@pytest.fixture(scope="module")
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _overcome(section: str, row: int, *answers: object) -> tuple[MainWindow, list]:
    saga, place = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.open_neighbour(place.id)
    page = window.page()
    assert isinstance(page, NeighbourPage)
    page.codex.open_chapter("Tomb")
    buttons = section_buttons(page, section)
    # The section's entries, ruled off on the page: the one chosen.
    entries = buttons["Overcome It"].parentWidget().findChildren(LedgerRow)
    entries[row].clicked()
    asked = answering(window, *answers)
    buttons["Overcome It"].click()
    return window, asked


def _diary(saga_id: str) -> str:
    place = storage.load_saga(saga_id).neighbours[0]
    return place.details["diary"][-1]["text"]


@pytest.mark.usefixtures("app")
def test_a_trap_s_overcome_it_takes_the_die_typed() -> None:
    window, asked = _overcome(
        "Traps",
        0,
        {"who": "gregor"},
        {"roll": "Qik + Athletics", "action": "leaps", "dice": ENTER},
        {"face": "9"},
        {},
    )
    assert asked[2].windowTitle().startswith("Gregor Acts: Drop")
    assert _diary("s").startswith(
        f"Gregor, leaps, fails (Quickness 1 + Athletics 0 + 9 = 10 against 12). {MARK}"
    )
    window.close()


@pytest.mark.usefixtures("app")
def test_a_ward_s_overcome_it_takes_the_die_typed() -> None:
    window, asked = _overcome(
        "Talismans and Wards",
        1,
        {"who": "gregor"},
        {"roll": "Sta", "dice": ENTER},
        {"face": "3"},
        {},
    )
    assert asked[2].windowTitle().startswith("Gregor Acts: Turn")
    assert _diary("s").startswith(
        f"Gregor fails (Stamina 0 + 3 = 3 against 15). {MARK}"
    )
    window.close()
