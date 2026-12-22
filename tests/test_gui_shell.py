"""The desktop shell, offscreen: it starts on the Saga list, opens a saga,
and draws a page again when the saga's single writer says it changed."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt, QThread, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from armarius.commands import Applied, Desk, Put, RecordsRead, Seat
from armarius.commands.writer import SingleWriter
from armarius.gui import pictures
from armarius.gui.cards import ClickableCard
from armarius.gui.settings_window import SettingsWindow
from armarius.gui.themes import liveries, saved_choice
from armarius.gui.window import MainWindow
from armarius.paths import settings_file
from armarius.records import Character, Covenant, Record, SagaInfo
from armarius.rules.dice import SeededDice
from armarius.settings import load_settings, update_settings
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
def sagas(tmp_path: Path) -> Path:
    """The save folder, in the test's own data folder."""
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


def damage(path: Path, sql: str) -> None:
    raw = sqlite3.connect(path)
    with raw:
        raw.execute("PRAGMA ignore_check_constraints = ON")
        raw.execute(sql)
    raw.close()


@pytest.mark.parametrize(
    ("harm", "reason"),
    [
        ("PRAGMA user_version = 999", "newer Armarius"),
        ("UPDATE saga SET body = '{broken'", "is damaged"),
        ("DROP TABLE character", "can't be read"),
    ],
)
def test_a_saga_that_cannot_be_opened_says_why_and_stays_closed(
    window: MainWindow, sagas: Path, harm: str, reason: str
):
    path = saga(sagas)
    damage(path, harm)
    (sagas / "Not a file.armarius").mkdir()
    window.redraw()
    cards = window.page().findChildren(ClickableCard)
    assert [words(card)[0] for card in cards] == ["Durenmar"]
    told: list[tuple[list[str], list[str]]] = []

    def answer(notice: QDialog) -> int:
        buttons = [b.text() for b in notice.findChildren(QPushButton) if b.text()]
        told.append((words(notice), buttons))
        return 0

    window.ask = answer
    before = path.read_bytes()
    QTest.mouseClick(cards[0], Qt.MouseButton.LeftButton)

    [(said, buttons)] = told
    assert said[0] == "This Saga Can't Be Opened"
    assert reason in said[-1]
    assert buttons == ["OK"]
    assert window.crumb_names() == ["Sagas"]
    assert window.saga is None
    assert path.read_bytes() == before
    path.unlink()  # nothing still holds it


@pytest.mark.parametrize("drawn_by", ["a change", "a theme"])
def test_a_saga_that_can_no_longer_be_read_is_closed_and_said(
    window: MainWindow, sagas: Path, drawn_by: str
):
    path = saga(sagas)
    window.open_saga(path)
    opened = window.saga
    assert opened is not None
    damage(path, "UPDATE character SET body = '{broken' WHERE id = 'char-1'")
    told: list[list[str]] = []
    held: list[bool] = []

    def close_app() -> None:
        """Close the app with the notice up, which closes that too."""
        told.append(words(QApplication.activeModalWidget()))
        window.close()

    def cancelled() -> None:
        held.append(window.saga is not None)
        QTimer.singleShot(50, close_app)
        QApplication.processEvents()  # the second change is still on its way

    if drawn_by == "a theme":
        window.ask = lambda notice: told.append(words(notice)) or 0
        window.choose_theme("Flambeau", True)
        assert (saved_choice()[0].name, saved_choice()[1]) == ("Flambeau", True)
    else:
        opened.writer.submit(RENAME).result(WAIT)
        again = replace(RENAME, read=RecordsRead({"char-2": 2}))
        opened.writer.submit(again).result(WAIT)
        step = QDialog(window)
        step.rejected.connect(cancelled)
        QTimer.singleShot(1000, step.accept)  # or a step left open hangs here
        # The step was about the saga, so it goes when the saga does, once.
        assert window.ask(step) == QDialog.DialogCode.Rejected
        assert held == [False]

    [said] = told
    assert said[0] == "This Saga Can't Be Opened"
    assert "is damaged" in said[-1]
    assert window.saga is None
    assert window.crumb_names() == ["Sagas"]
    path.unlink()  # nothing still holds it


def test_a_saga_saved_elsewhere_opens_from_its_file(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    elsewhere = str(saga(tmp_path))
    chosen = iter([("", ""), (elsewhere, "")])
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: next(chosen))

    def press() -> list[str]:
        for button in window.page().findChildren(QPushButton):
            if button.text().strip() == "Open a Saga File":
                button.click()
        return window.crumb_names()

    assert press() == ["Sagas"]
    assert press() == ["Sagas", "Durenmar"]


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


def test_the_host_is_shown_no_sign_of_what_another_storyguide_hides(
    window: MainWindow, sagas: Path
):
    """ADR 0015: the host is no exception."""
    beta = "seat-beta"
    others = (
        Covenant(id="cov-2", name="Hidden House", known=False, storyguide_id=beta),
        Character(id="char-3", name="Villain", known=False, storyguide_id=beta),
        Character(id="char-4", name="Shown", known=True, storyguide_id=beta),
        Character(id="char-5", name="Mine", known=False, storyguide_id="host"),
    )
    path = saga(sagas, records=(*RECORDS, *others))
    window.redraw()
    listed = words(window.page())
    assert [n for n in listed if n.isdigit()] == ["1", "4"]

    window.open_saga(path)
    shown = words(window.page())
    assert {"Covenants (1)", "Characters (4)", "Shown", "Mine"} <= set(shown)
    assert not {"Hidden House", "Villain"} & set(shown)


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


def test_a_theme_chosen_over_an_open_saga_is_kept(window: MainWindow, sagas: Path):
    window.open_saga(saga(sagas))
    for _ in range(2):  # opened and closed, no Settings window is left behind
        window.open_settings()
        [settings] = window.findChildren(SettingsWindow)
        settings.close_button.click()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert window.findChildren(SettingsWindow) == []

    window.open_settings()
    window.findChildren(SettingsWindow)[0].pick("Flambeau")
    [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
    QTest.mouseClick(settings.brightness.dark_button, Qt.MouseButton.LeftButton)
    assert window.palette_ == liveries.named("Flambeau").palette_for(True)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    again = MainWindow()
    assert (again.theme.name, again.dark) == ("Flambeau", True)


def test_a_theme_that_cannot_be_saved_is_drawn_said_and_tried_again(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
):
    window.choose_theme("Flambeau", True)
    window.open_settings()

    # Settings that can't be read just now aren't written over with this one,
    # and the theme is still drawn.
    update_settings(zoom=110)
    saved, read_text = settings_file().read_bytes(), Path.read_text

    def held(path: Path, encoding: str | None = None) -> str:
        if path == settings_file():
            raise PermissionError(13, "Permission denied", str(path))
        return read_text(path, encoding=encoding)

    told: list[list[str]] = []

    def answer() -> None:
        """Press OK on the notice, once it is up over the Settings window."""
        notice = QApplication.activeModalWidget()
        told.append(words(notice))
        assert isinstance(notice, QDialog)
        notice.reject()

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", held)
        QTimer.singleShot(0, answer)
        [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
        settings.brightness.light_button.click()
        QTimer.singleShot(0, answer)
        [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
        settings.pick("Tremere")
    assert [(said[0], said[-1]) for said in told] == 2 * [
        ("This Theme Wasn't Saved", f"Permission denied: {settings_file()}")
    ]
    assert settings_file().read_bytes() == saved
    assert window.body.p == window.palette_
    assert window.theme.name == "Tremere"

    # Choosing it again saves it, now that they can be.
    [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
    settings.pick("Tremere")
    assert (saved_choice()[0].name, load_settings()["zoom"]) == ("Tremere", 110)

    # So does pressing Dark again, when only the save's last step was refused:
    # the notice names the settings, not the temporary file they were in.
    def refused(source: str, target: Path) -> None:
        raise PermissionError(13, "Access is denied", source, None, str(target))

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", refused)
        QTimer.singleShot(0, answer)
        window.choose_theme("Tremere", True)
    assert told[-1][-1] == f"Access is denied: {settings_file()}"
    assert not saved_choice()[1]
    [settings] = [s for s in window.findChildren(SettingsWindow) if s.isVisible()]
    QTest.mouseClick(settings.brightness.dark_button, Qt.MouseButton.LeftButton)
    assert saved_choice()[1]


@pytest.mark.parametrize("damaged", [b'{"zoom": 11', b"[1, 2]", b"\xff\xfe\x00"])
def test_a_damaged_settings_file_is_set_aside_not_written_over(damaged: bytes):
    settings_file().write_bytes(damaged)
    assert load_settings() == {}

    for zoom in (110, 125):
        update_settings(zoom=zoom)
        assert load_settings() == {"zoom": zoom}
        aside = settings_file().with_name("app_settings.damaged.json")
        assert aside.read_bytes() == damaged


def test_a_step_open_keeps_its_words_while_a_seat_changes_the_saga(
    window: MainWindow, sagas: Path
):
    window.open_saga(saga(sagas))
    opened = window.saga
    assert opened is not None
    opened.writer.admit("seat-1", "storyguide")
    step = QDialog(window.page())
    field = QLineEdit(step)
    seen: list[object] = []

    def meanwhile() -> None:
        field.setText("half a na")
        asked = opened.writer.submit(replace(RENAME, actor=Seat("seat-1")))
        seen.append(type(asked.result(WAIT)))
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        seen.append("Brigit the Bold" in words(window.page()))
        seen.append((step.isVisible(), field.text()))
        step.accept()

    QTimer.singleShot(0, meanwhile)
    assert window.ask(step) == QDialog.DialogCode.Accepted
    assert seen == [Applied, True, (True, "half a na")]

    # Closing the app cancels every step before it lets the saga go.
    answers: list[tuple[int, bool]] = []

    def picker() -> None:
        QTimer.singleShot(0, window.close)
        answers.append((window.ask(QDialog(window)), under.isVisible()))

    under = QDialog(window)
    QTimer.singleShot(0, picker)
    # Still up after this, it would hold the app open with no window.
    QTimer.singleShot(1000, under.accept)
    assert window.ask(under) == QDialog.DialogCode.Rejected
    assert answers == [(QDialog.DialogCode.Rejected, False)]
    assert window.saga is None
