"""The desktop's Gives away: a story's Stages Edit picks the Secrets a
stage gives away, and recording the stage's outcome there reveals them,
ticked (answered without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, list_add, section_buttons
from PySide6.QtWidgets import QApplication, QTableView
from support import everything_saga

from ars_magica_manager import storage, stories
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Link, Neighbour, Secret


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _edit_stage(window: MainWindow, *answers: object) -> None:
    page = window.page()
    assert isinstance(page, NeighbourPage)
    page.codex.open_chapter("Stages")
    buttons = section_buttons(page, "Stages")
    view = buttons["Edit"].parentWidget().parentWidget().findChild(QTableView)
    assert view is not None
    view.selectRow(0)
    answering(window, *answers)
    buttons["Edit"].click()


@pytest.mark.usefixtures("app")
def test_a_stage_gives_away_a_secret_and_its_outcome_reveals_it() -> None:
    saga = everything_saga()
    gottfried = saga.neighbour("gottfried")
    assert gottfried is not None
    gottfried.secrets = [Secret("Debt", "In debt.", id="debt")]
    saga.neighbours.append(
        Neighbour(
            id="tale",
            name="The Tale",
            kind="story",
            known=True,
            details={
                "story_kind": "Threat",
                "stages": [{"title": "The ford", "outcome": "Pending"}],
            },
            links=[Link("neighbours", "gottfried")],
        )
    )
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show()
    window.open_neighbour("tale")

    # Gives away's Add, answered with the lord's Secret from its chooser.
    _edit_stage(window, {stories.GIVES_AWAY: list_add}, f"{gottfried.name}: Debt")
    loaded = storage.load_saga(saga.id)
    tale = loaded.neighbour("tale")
    assert tale is not None
    assert stories.given_away(stories.stages(tale)[0]) == ["debt"]

    _edit_stage(window, {"outcome": "Stopped", f"{stories.REVEAL}debt": True})
    loaded = storage.load_saga(saga.id)
    lord = loaded.neighbour("gottfried")
    assert lord is not None and lord.secrets[0].revealed
    troupe = [c for c in loaded.covenants if c.played]
    assert troupe[0].diary[-1].name == f"Revealed: {gottfried.name}: Debt"
    window.close()
