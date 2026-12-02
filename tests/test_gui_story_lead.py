"""The desktop's story lead: Edit Story's Lead picks a record the story
Involves, and the lead's name on the story's page opens that record."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from gui_steps import answering, click, pick
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.bestiary import CreaturePage
from ars_magica_manager.gui.region import NeighbourPage
from ars_magica_manager.gui.window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _links_to(page: NeighbourPage, name: str) -> list[QLabel]:
    """The page's labels holding a link named `name`."""
    return [
        label
        for label in page.findChildren(QLabel)
        if label.textFormat() == Qt.TextFormat.RichText
        and f"{name}</a>" in label.text()
    ]


@pytest.mark.usefixtures("app")
def test_edit_story_picks_its_lead_and_the_lead_opens_its_record() -> None:
    saga = everything_saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show()
    window.open_neighbour("crown")
    page = window.page()
    assert isinstance(page, NeighbourPage)
    assert page.edit_neighbour.toolTip() == "Edit Story"
    page.codex.open_chapter("Stages")
    assert not _links_to(page, "Aeolus")
    answering(window, {"lead": pick}, "Aeolus")
    click(page.edit_neighbour)
    crown = storage.load_saga(saga.id).neighbour("crown")
    assert crown is not None and crown.details["lead"] == "creatures:aeolus"
    page = window.page()
    assert isinstance(page, NeighbourPage)
    page.codex.open_chapter("Stages")
    [link] = _links_to(page, "Aeolus")
    link.linkActivated.emit(link.text().split('href="')[1].split('"')[0])
    opened = window.page()
    assert isinstance(opened, CreaturePage) and opened.creature.id == "aeolus"
    window.close()
