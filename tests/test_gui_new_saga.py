"""New Saga on the desktop's Saga list, offscreen: what it asks, that the
saga it makes opens, and what it says when there is none."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from gui_kit import (
    app_fixture,  # noqa: F401
    pick,
    press,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QDialog, QLineEdit, QPushButton, QWidget

from armarius.gui.form_window import FormWindow
from armarius.gui.window import MainWindow
from armarius.records import Character, Covenant, SagaDate, SagaInfo
from armarius.store import SagaReader


def answered(window: MainWindow, drive: Callable[[FormWindow], None]) -> None:
    """Press New Saga on the page and let `drive` use the box it opens."""

    def answer(box: QDialog) -> int:
        assert isinstance(box, FormWindow)
        box.show()
        drive(box)
        box.close()
        return box.result()

    window.ask = answer
    [button] = [
        each
        for each in window.page().findChildren(QPushButton)
        if each.text().strip() == "New Saga"
    ]
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def said(field: QWidget) -> str:
    assert isinstance(field, QLineEdit | QComboBox)
    return field.text() if isinstance(field, QLineEdit) else field.currentText()


@pytest.mark.shows("page/shelf | New Saga")
@pytest.mark.shows(
    "page/shelf | New Saga: Name, Storyguide, Start Year, Start Season, Description"
)
@pytest.mark.shows("page/shelf | Saga cards: storyguide's name")
def test_new_saga_makes_a_saga_and_opens_it(window: MainWindow, sagas: Path):
    assert (
        "No sagas here yet. New Saga starts one; Open a Saga File opens one saved "
        "elsewhere; Join a Saga joins a hosted one."
    ) in words(window.page())

    def drive(box: FormWindow) -> None:
        assert {label: said(field) for label, field in rows(box).items()} == {
            "Name": "",
            "Storyguide": "",
            "Start Year": "1220",
            "Start Season": "Spring",
            "Description": "",
        }
        press(box, "Start")
        assert box.says.text() == "Name: give the saga one."
        typed(box, "Name", "Matrix")
        typed(box, "Storyguide", "Alex")
        typed(box, "Start Year", "1207")
        pick(box, "Start Season", "Winter")
        typed(box, "Description", "A young covenant.")
        press(box, "Start")

    answered(window, drive)

    assert window.crumb_names() == ["Sagas", "Matrix"]
    assert "Storyguide Alex  ·  Winter 1207" in words(window.page())
    with SagaReader.open(sagas / "Matrix.armarius") as reader:
        assert reader.info() == SagaInfo(
            name="Matrix",
            date=SagaDate(year=1207, month=12, day=1),
            storyguide="Alex",
            description="A young covenant.",
        )
        assert not reader.find(Covenant) and not reader.find(Character)

    window.back()
    assert "Storyguide Alex  ·  Winter 1207" in words(window.page())


def test_no_saga_is_made_until_new_saga_can_make_it(window: MainWindow, sagas: Path):
    taken = saga(sagas)
    before = taken.read_bytes()
    window.redraw()
    listed = sorted(sagas.iterdir())

    def cancelled(box: FormWindow) -> None:
        typed(box, "Name", "Matrix")
        press(box, "Cancel")

    answered(window, cancelled)
    assert window.crumb_names() == ["Sagas"]
    assert sorted(sagas.iterdir()) == listed

    def refused(box: FormWindow) -> None:
        typed(box, "Name", "Durenmar")
        typed(box, "Storyguide", "Alex")
        press(box, "Start")
        assert box.error.isVisible()
        assert box.error.text() == (
            "A saga file named Durenmar is already in the save folder. "
            "Give this saga another name."
        )
        assert said(rows(box)["Storyguide"]) == "Alex"
        # A file in the folder's place can't be written to on any system.
        moved = sagas.rename(sagas.with_name("elsewhere"))
        sagas.write_text("In the way.")
        press(box, "Start")
        assert f"The saga can't be saved in {sagas}: " in box.error.text()
        sagas.unlink()
        moved.rename(sagas)
        typed(box, "Name", "Matrix")
        assert not box.error.isVisible()
        press(box, "Start")

    answered(window, refused)
    assert window.crumb_names() == ["Sagas", "Matrix"]
    assert taken.read_bytes() == before
