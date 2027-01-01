"""Import Events and Suggest Events on the Saga Content page."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga
from gui_kit import (
    answers,
    app_fixture,
    press,
    press_on,
    sagas_fixture,
    window_fixture,
    words,
)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QFileDialog, QPushButton

from armarius.gui.content_page import SAGA_CONTENT, SagaContentPage
from armarius.gui.form_window import FormWindow
from armarius.gui.help import HelpPage
from armarius.gui.notice import Notice
from armarius.gui.window import MainWindow
from armarius.store import SagaReader

__all__ = ["app_fixture", "sagas_fixture", "window_fixture"]

HEADER = "name,day_kind,recurs,month,day,weekday,which\n"
OURS = (
    HEADER + "Michaelmas,holy_day,yearly,9,29,,\n"
    "Market at the ford,neither,monthly_weekday,,,monday,1\n"
)

type Press = Callable[[str, Path | None], None]


@pytest.fixture(name="start")
def start_fixture(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> Press:
    """Presses that button, choosing that file, or none if the choice is dropped."""

    def go(label: str, path: Path | None) -> None:
        def chosen(*_: object) -> tuple[str, str]:
            return ("" if path is None else str(path)), ""

        monkeypatch.setattr(QFileDialog, "getOpenFileName", chosen)
        page = window.page()
        assert isinstance(page, SagaContentPage)
        press_on(page, label, "saga_sources")

    return go


def empty_saga(window: MainWindow, sagas: Path) -> Path:
    path = new_saga(sagas)
    window.open_saga(path)
    window.open_page(SAGA_CONTENT)
    return path


def events(path: Path) -> dict[str, list[dict[str, Any]]]:
    """Each source's entries, by its title."""
    with SagaReader.open(path) as saga:
        return {
            source.title: [json.loads(each.entry) for each in source.entries]
            for source in saga.saga_sources()
        }


def changes(path: Path) -> int:
    with SagaReader.open(path) as saga:
        return saga.change_counter


def confirm(button: str, *said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        whole = "\n".join(words(box))
        assert all(each in whole for each in said), whole
        press(box, button)

    return drive


def csv(sagas: Path, text: str) -> Path:
    path = sagas / "our events.csv"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.shows("tab/content/Books | Books > Saga Sources: Import Events")
def test_a_file_of_events_is_listed_and_added_once_confirmed(
    window: MainWindow, sagas: Path, start: Press
):
    path = empty_saga(window, sagas)
    assert events(path) == {}
    file = csv(sagas, OURS)
    listed = (
        "Adds 2 events",
        "1 holy day, 0 evil days, 1 neither.",
        "Holy days (1)",
        "Michaelmas: every year, 29 September",
        "Market at the ford: every month, first Monday",
    )

    def grouped(box: QDialog) -> None:
        whole = "\n".join(words(box))
        assert whole.index("Neither (1)") < whole.index("Holy days (1)")
        confirm("Cancel", *listed)(box)

    titles = answers(window, grouped)
    start("Import Events", file)
    assert titles == ["Import Events"]
    assert events(path) == {}
    answers(window, confirm("Import", *listed))
    start("Import Events", file)
    added = events(path)["our events"]
    assert [each["name"] for each in added] == ["Michaelmas", "Market at the ford"]
    assert added[0]["book"] == "our events"


def test_dropping_the_choice_of_file_does_nothing(
    window: MainWindow, sagas: Path, start: Press
):
    path = empty_saga(window, sagas)
    titles = answers(window)
    start("Import Events", None)
    assert titles == []
    assert events(path) == {}


def test_a_refused_file_says_where_and_opens_help(
    window: MainWindow, sagas: Path, start: Press
):
    path = empty_saga(window, sagas)
    good = "Michaelmas,holy_day,yearly,9,29,,\n"
    bad = csv(sagas, HEADER + good + "Market,neither,monthly_weekday,,,,1\n")
    before = changes(path)

    def read(box: QDialog) -> None:
        assert isinstance(box, Notice)
        whole = "\n".join(words(box))
        for each in (
            "Fix this cell in our events.csv",
            "Row 3, column ",
            "weekday</span>",
            "• monday",
        ):
            assert each in whole, whole
        assert [each for each in box.findChildren(QPushButton) if each.text() == "Help"]
        # As exec() shows it, so the window behind takes no keys.
        box.hide()
        box.setModal(True)
        box.show()
        QTest.keyClick(box, Qt.Key.Key_F1)

    titles = answers(window, read)
    start("Import Events", bad)
    assert titles == ["Events not imported"]
    assert events(path) == {}
    assert changes(path) == before
    shown = window.page()
    assert isinstance(shown, HelpPage)
    assert shown.topic_id == "importing-events"


@pytest.mark.shows("tab/content/Books | Books > Saga Sources: Suggest Events")
def test_the_suggested_list_passes_the_import_and_may_be_added(
    window: MainWindow, sagas: Path, start: Press
):
    path = empty_saga(window, sagas)
    answers(window, confirm("Import", "Adds 75 events", "Evil days (24)"))
    start("Suggest Events", None)
    added = events(path)["Suggested events, 1220"]
    assert len(added) == 75
    assert len({each["id"] for each in added}) == 75
    assert sum(each["name"] == "Egyptian Day" for each in added) == 24
