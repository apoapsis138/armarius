"""The desktop's Tied lines: the Secrets section's Add ties a new Secret
to a story with its Part of pick, and the story's page gathers it under
its record's name with a Reveal that writes the Diary line (answered
without showing the dialogs, gui_steps.answering)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, section_buttons
from PySide6.QtWidgets import QApplication, QLabel, QTableView
from support import everything_saga

from ars_magica_manager import storage, tied_lines
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import Neighbour


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def test_a_secret_tied_with_part_of_is_revealed_from_the_storys_page(app):
    saga = everything_saga()
    saga.neighbours.append(
        Neighbour(id="tale", name="The Tale", kind="story", summary="A feud.")
    )
    gottfried = saga.neighbour("gottfried")
    assert gottfried is not None
    gottfried.secrets = []
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show()
    window.open_neighbour("gottfried")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    page.codex.open_chapter("Secrets")

    def tie(dialog, key) -> None:
        dialog.set_value(key, ["tale"])

    answering(window, {"title": "Debt", "text": "In debt.", "part_of": tie})
    section_buttons(window.page(), "Secrets")["Add"].click()
    loaded = storage.load_saga(saga.id)
    lord = loaded.neighbour("gottfried")
    assert lord is not None and lord.secrets[0].part_of == ["tale"]

    window.open_neighbour("tale")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    assert tied_lines.TITLE in page.chapters()
    page.codex.open_chapter(tied_lines.TITLE)
    words = [label.text() for label in page.findChildren(QLabel)]
    assert any(gottfried.name in w for w in words)
    buttons = section_buttons(page, gottfried.name)
    view = buttons["Reveal"].parentWidget().parentWidget().findChild(QTableView)
    assert view is not None
    view.selectRow(0)
    answering(window, "Reveal")
    buttons["Reveal"].click()
    loaded = storage.load_saga(saga.id)
    lord = loaded.neighbour("gottfried")
    assert lord is not None and lord.secrets[0].revealed
    troupe = [c for c in loaded.covenants if c.played]
    assert troupe[0].diary[-1].name == f"Revealed: {gottfried.name}: Debt"
    window.close()
