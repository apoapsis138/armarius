"""The desktop shell, offscreen: it starts on the Saga list, opens a saga,
and draws a page again when the saga's single writer says it changed."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QThread
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from armarius.commands import Desk, Put, RecordsRead
from armarius.commands.writer import SingleWriter
from armarius.gui import pictures
from armarius.gui.cards import ClickableCard
from armarius.gui.window import MainWindow
from armarius.records import Character, Covenant, Record, SagaInfo
from armarius.rules.dice import SeededDice
from armarius.store import SagaStore

INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")
RECORDS = (
    Covenant(id="cov-1", name="Durenmar"),
    Character(id="char-1", name="Aodhan", concept="Theorist"),
    Character(id="char-2", name="Brigit"),
)
#: How long a test waits for the single writer (s).
WAIT = 5
RENAME = Put(
    actor=Desk(),
    read=RecordsRead({"char-2": 1}),
    record=Character(id="char-2", name="Brigit the Bold"),
    words="Brigit became Brigit the Bold.",
)


@pytest.fixture(scope="session")
def app() -> QApplication:
    found = QApplication.instance()
    made = found if isinstance(found, QApplication) else QApplication([])
    pictures.register_fonts()
    return made


@pytest.fixture
def sagas(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The save folder's sagas, in a data folder of the test's own."""
    monkeypatch.setenv("ARMARIUS_DATA", str(tmp_path))
    folder = tmp_path / "sagas"
    folder.mkdir()
    return folder


@pytest.fixture
def window(app: QApplication, sagas: Path) -> Iterator[MainWindow]:
    made = MainWindow()
    made.show()
    made.activateWindow()
    assert QTest.qWaitForWindowActive(made)  # or its keys do nothing
    yield made
    made.close()


def saga(
    folder: Path, info: SagaInfo = INFO, records: tuple[Record, ...] = RECORDS
) -> Path:
    path = folder / f"{info.name}.armarius"
    with SagaStore.create(path, info) as store, store.write() as tx:
        for record in records:
            tx.put(record)
    return path


def words(widget: QWidget | None) -> list[str]:
    """What `widget` says, label by label."""
    assert widget is not None
    return [label.text() for label in widget.findChildren(QLabel) if label.text()]


def test_the_desktop_starts_on_the_saga_list(app: QApplication, sagas: Path):
    saga(sagas)
    window = MainWindow()
    window.show()

    assert window.crumb_names() == ["Sagas"]
    shown = words(window.page())
    assert "Durenmar" in shown
    assert "Spring 1220" in shown


def test_a_saga_opens_from_its_card_and_escape_closes_it(
    window: MainWindow, sagas: Path
):
    saga(sagas)
    window.redraw()

    card = window.page().findChild(ClickableCard)
    assert card is not None
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    shown = words(window.page())
    assert [n for n in shown if n in ("Aodhan", "Brigit", "Theorist")] == [
        *("Aodhan", "Theorist", "Brigit")
    ]
    assert {"Covenants (1)", "Characters (2)"} <= set(shown)

    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.crumb_names() == ["Sagas"]
    # Its writer has let the file go, so another may open it.
    SingleWriter(sagas / "Durenmar.armarius", dice=SeededDice(1)).close()


def test_a_change_draws_the_page_again_on_qts_thread(window: MainWindow, sagas: Path):
    more = (Character(id=f"more-{n}", name=f"Grog {n}") for n in range(60))
    window.open_saga(saga(sagas, records=(*RECORDS, *more)))
    opened = window.saga
    assert opened is not None
    threads: list[QThread] = []
    opened.changed.connect(lambda _event: threads.append(QThread.currentThread()))
    QApplication.processEvents()
    window.page().verticalScrollBar().setValue(40)

    opened.writer.submit(RENAME).result(WAIT)
    # Committed, but the page waits for Qt's thread to draw it.
    assert "Brigit" in words(window.page())
    QApplication.processEvents()
    assert "Brigit the Bold" in words(window.page())

    assert threads == [window.thread()]
    assert window.page().verticalScrollBar().value() == 40
    # A change that was still on its way when the saga closed is dropped.
    opened.writer.submit(replace(RENAME, read=RecordsRead({"char-2": 2}))).result(WAIT)
    window.back()
    QApplication.processEvents()
    assert len(threads) == 1
    assert window.crumb_names() == ["Sagas"]
