"""The desktop's Scenes: the library in Saga Management and a Session
page's Scenes, each with the core's verbs (gui/scenes_section.py)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering, pick
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton, QTableView

from ars_magica_manager import commands, section_verbs, storage
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.scenes_section import sessions_and_scenes
from ars_magica_manager.gui.session_page import SessionPage
from ars_magica_manager.gui.themes import SCRIPTORUM
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models import (
    Character,
    Neighbour,
    Saga,
    Scene,
    SceneUse,
    Session,
)
from ars_magica_manager.sections import SCENES_SECTION


@pytest.fixture(scope="module")
def app() -> QApplication:
    application = QApplication.instance() or QApplication([])
    assert isinstance(application, QApplication)
    assert pictures.register_fonts() == []
    return application


def _saga() -> Saga:
    saga = Saga(id="fengheld", name="Fengheld")
    saga.characters = [Character(id="gus", name="Gus", type="grog")]
    saga.scenes = [
        Scene(
            "sc1", title="The ford", place_name="A ford", regulars=["characters:gus"]
        ),
        Scene("sc2", title="The hill"),
    ]
    saga.sessions = [
        Session(
            "s1",
            real_date="2026-11-21",
            scenes=[SceneUse("u1", scene_id="sc1", present=["characters:gus"])],
        )
    ]
    return saga


def _buttons(widget) -> dict[str, QPushButton]:
    return {b.text().strip(): b for b in widget.findChildren(QPushButton)}


def _cells(widget) -> list[str]:
    found = []
    for view in widget.findChildren(QTableView):
        model = view.model()
        for row in range(model.rowCount()):
            for column in range(model.columnCount()):
                found.append(str(model.index(row, column).data()))
    return found


@pytest.mark.usefixtures("app")
def test_saga_management_lists_the_scenes_library_under_the_sessions() -> None:
    ran: list = []
    shown = sessions_and_scenes(_saga(), SCRIPTORUM, ran.append, lambda *_: None)
    words = " ".join(label.text() for label in shown.findChildren(QLabel))

    assert "Scenes (2)" in words
    assert {"The ford", "A ford", "Gus", "The hill"} <= set(_cells(shown))
    adds = [b for b in shown.findChildren(QPushButton) if b.text().strip() == "Add"]
    adds[-1].click()
    [step] = ran
    assert isinstance(step, commands.Form) and step.title == "Add a Scene"


@pytest.mark.usefixtures("app")
def test_a_sessions_page_lists_its_scenes_and_loads_one() -> None:
    storage.save_saga(_saga())
    window = MainWindow(saga_ids=["fengheld"])
    window.show()
    ran: list = []
    window.run = lambda command, *a, **k: ran.append(command)  # type: ignore[method-assign]
    window.open_session("s1")
    page = window.page()

    assert isinstance(page, SessionPage)
    assert {"The ford", "Prepared", "A ford", "Gus"} <= set(_cells(page))
    buttons = _buttons(page)
    assert {"Load a Scene", "Edit Scene", "Take Out"} <= set(buttons)
    buttons["Load a Scene"].click()
    [step] = ran
    assert isinstance(step, commands.Choose) and step.title == "Load a Scene"


@pytest.mark.usefixtures("app")
def test_a_scene_set_from_the_chronicle_pane_redraws_the_session_page() -> None:
    """The pane tells the window when a Scene is set or ended (from Now
    playing, too): a Session's page on show is drawn again, once the step
    that set it has finished; another page is left as it is."""
    storage.save_saga(_saga())
    window = MainWindow(saga_ids=["fengheld"])
    window.show()
    window.open_session("s1")
    before = window.page()

    window.chronicle_pane.scene_changed()
    assert window.page() is before  # not in the middle of the step
    QApplication.processEvents()
    assert isinstance(window.page(), SessionPage) and window.page() is not before

    window.go(window.trail[:-1])
    saga_page = window.page()
    window.chronicle_pane.scene_changed()
    QApplication.processEvents()
    assert window.page() is saga_page


@pytest.mark.usefixtures("app")
def test_a_scene_set_while_a_step_is_open_redraws_once_after_it_closes() -> None:
    """A Scene set (by the host, for a seat) while a form is open over the
    Session's page leaves the form alone; the page is drawn again, once,
    when it closes."""
    storage.save_saga(_saga())
    window = MainWindow(saga_ids=["fengheld"])
    window.show()
    window.open_session("s1")
    drawn: list[int] = []
    window.redraw = lambda: drawn.append(1)  # type: ignore[method-assign]
    dialog = QDialog(window)
    seen: list[int] = []

    def while_open() -> None:
        for _ in range(3):
            window.chronicle_pane.scene_changed()
        QApplication.processEvents()
        seen.append(len(drawn))
        dialog.accept()

    QTimer.singleShot(0, while_open)
    assert window._present(dialog) == QDialog.DialogCode.Accepted
    assert seen == [0]  # the form was left open
    QApplication.processEvents()
    assert drawn == [1]


@pytest.mark.usefixtures("app")
def test_a_scenes_place_is_chosen_from_a_list_and_fills_its_aura() -> None:
    saga = _saga()
    saga.neighbours = [
        Neighbour(
            id="drachen",
            name="The Drachenfels",
            kind="place",
            realm="Magic",
            details={
                "aura": 3,
                "levels": [{"name": "The Vine Terraces", "realm": "Faerie", "aura": 5}],
            },
        )
    ]
    storage.save_saga(saga)
    window = MainWindow(saga_ids=["fengheld"])
    window.show()
    assert window.saga is not None
    add = section_verbs.ops_of(window.saga, window.saga)[SCENES_SECTION].add
    assert add is not None
    asked = answering(
        window,
        {"title": "The terraces", "where": pick},
        "The Drachenfels, Level 1: The Vine Terraces",
    )
    window.run(add())

    assert [d.windowTitle() for d in asked][1:] == ["Choose a Place"]
    scene = storage.load_saga("fengheld").scenes[-1]
    assert (scene.place_id, scene.place_level) == ("drachen", 1)
    assert (scene.aura, scene.realm) == (5, "Faerie")
