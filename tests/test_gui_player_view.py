"""The eye in the title bar: the saga as the players see it, and back."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import fixture_saga
import pytest
from conftest import INFO
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    buttons_of,
    press,
    saga,
    sagas_fixture,  # noqa: F401
    slow_saves,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QWidget

from armarius.gui.form_window import FormWindow
from armarius.gui.seal import Seal
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character, Covenant, Secret
from armarius.store import SagaReader

KNOWN = Character(
    id="char-known",
    name="Aodhan",
    known=True,
    private_notes="Owes the Prince a favour.",
    secrets=(
        Secret(id="told", title="A debt", text="Paid.", revealed=INFO.date),
        Secret(id="untold", title="Diabolist", text="Sworn to Belial."),
    ),
)
VILLAIN = Character(id="char-villain", name="Villain", known=False)
LAIR = Covenant(id="cov-lair", name="Hidden House", known=False)
#: What no player may read of them.
HIDDEN = ("Villain", "Hidden House", "Diabolist", "Belial", "Owes the Prince")
#: The buttons that change only what is shown, or write what is to a file.
LOOKING = {
    "",
    *("Clear filters", "Creo", "Ignem", "Formulaic", "Ritual", "One row", "Two rows"),
    *("Print the Troupe", "Print to PDF", "Export as Markdown"),
}


def eye(window: MainWindow) -> QPushButton:
    found = window.findChildren(QPushButton)
    [button] = [each for each in found if each.accessibleName() == "Player view"]
    return button


def switch(window: MainWindow) -> None:
    QTest.mouseClick(eye(window), Qt.MouseButton.LeftButton)
    QApplication.processEvents()


def codex_of(window: MainWindow) -> Codex:
    codex = window.page().findChild(Codex)
    assert codex is not None
    return codex


def whole(window: MainWindow) -> str:
    """All that the window says, on every chapter of the page on show."""
    said: list[str] = [*window.crumb_names()]
    codex = codex_of(window)
    for chapter in codex.chapters():
        codex.open_chapter(chapter)
        said += [chapter, *words(window)]
        for each in window.page().findChildren(QWidget):
            said += [each.accessibleName(), each.toolTip()]
    return "\n".join(said)


@pytest.fixture(name="opened")
def opened_fixture(window: MainWindow, sagas: Path) -> Path:
    path = saga(sagas, records=(KNOWN, VILLAIN, LAIR))
    window.open_saga(path)
    return path


@pytest.mark.shows("dialog/player-view")
@pytest.mark.shows("page/shelf | Player view (eye button)")
@pytest.mark.shows("page/saga | Switch to Storyguide")
@pytest.mark.shows("page/character | player_view (More action)")
def test_the_eye_hides_what_the_players_may_not_read_and_gives_it_back(
    window: MainWindow, opened: Path
):
    assert (eye(window).text(), eye(window).isChecked()) == ("", False)
    front = whole(window)
    assert "Villain" in front and "Hidden House" in front
    window.open_character(KNOWN.id)
    sheet = whole(window)
    assert all(each in sheet for each in ("Diabolist", "Belial", "Owes the Prince"))

    switch(window)
    assert (eye(window).text().strip(), eye(window).isChecked()) == (
        "Player view",
        True,
    )
    seen = whole(window)
    assert window.crumb_names()[-1] == "Aodhan" and "A debt" in seen
    window.back()
    seen += whole(window)
    assert not [each for each in HIDDEN if each in seen]

    switch(window)
    back = whole(window)
    assert eye(window).text() == "" and "Villain" in back and "Hidden House" in back


def test_the_eye_leaves_a_page_the_players_have_no_part_of(
    window: MainWindow, opened: Path
):
    """Help over it is closed too, as its trail names the page."""
    window.open_character(VILLAIN.id)
    window.help.open()
    assert "Villain" in window.crumb_names()

    switch(window)
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    assert "Villain" not in whole(window)


def test_the_eye_cancels_a_box_read_for_the_storyguide(
    window: MainWindow, opened: Path
):
    """A box holds the window's clicks, so the switch is made from under it."""
    window.open_character(VILLAIN.id)
    asked: list[str] = []

    def turn() -> None:
        asked.extend(each.windowTitle() for each in window.steps.open())
        eye(window).click()

    QTimer.singleShot(0, turn)
    QTest.mouseClick(seal(window), Qt.MouseButton.LeftButton)
    assert asked == ["Reveal to the Players"] and not window.steps.open()
    assert window.crumb_names() == ["Sagas", "Durenmar"]
    with SagaReader.open(opened) as reads:
        assert not reads.get(Character, VILLAIN.id).record.known


def test_a_saga_opens_in_the_storyguides_own_view_each_time(
    window: MainWindow, opened: Path
):
    switch(window)
    window.open_saga(opened)
    assert not eye(window).isChecked() and "Villain" in whole(window)

    switch(window)
    window.back()
    assert window.saga is None and not eye(window).isVisible()
    window.open_saga(opened)
    assert eye(window).isVisible() and "Villain" in whole(window)


def test_the_keyboard_turns_the_eye_and_stays_on_it(window: MainWindow, opened: Path):
    for on in (True, False):
        eye(window).setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(eye(window), Qt.Key.Key_Space)
        assert eye(window).isChecked() is on
        assert window.focusWidget() is eye(window)
        window.help.open()


def live_buttons(window: MainWindow) -> set[str]:
    """What the page's buttons that do something say."""
    return {
        name
        for name, buttons in buttons_of(window.page()).items()
        if any(each.isEnabled() for each in buttons)
    }


def test_player_view_offers_nothing_that_changes_the_saga(
    window: MainWindow, sagas: Path
):
    path = sagas / "Matrix.armarius"
    assert fixture_saga.main([str(path)]) == 0
    window.open_saga(path)
    switch(window)
    front = whole(window)
    assert "New Character" not in front and "Saga Settings" not in front
    offered = set(live_buttons(window))
    with SagaReader.open(path) as reads:
        people = [each.record.id for each in reads.find(Character)]
    for person in people:
        window.open_character(person)
        whole(window)
        offered |= live_buttons(window)
        assert not window.page().findChildren(Seal)
    window.open_page("saga-content")
    whole(window)
    offered |= live_buttons(window)
    assert offered - LOOKING == set()


def seal(window: MainWindow) -> Seal:
    [found] = window.page().findChildren(Seal)
    return found


REVEALS = (
    "Reveal Villain to the players? They will see it in lists, and their name on "
    "the pages that name them."
)
HIDES = (
    "Hide Villain from the players? They are left out of everything they read until "
    "you reveal it."
)
TOOLTIPS = {
    "Hidden": "Hidden from the players. Click to reveal it",
    "Known": "Known to the players. Click to hide from them",
}


@pytest.mark.shows("page/saga | Hidden or Known seal under the ribbon")
@pytest.mark.parametrize("slow", [False, True])
def test_the_seal_reveals_someone_to_the_players_and_hides_them_again(
    window: MainWindow, opened: Path, monkeypatch: pytest.MonkeyPatch, slow: bool
):
    if slow:
        slow_saves(monkeypatch)

    def with_button(name: str) -> Callable[[QDialog], None]:
        def drive(box: QDialog) -> None:
            assert isinstance(box, FormWindow)
            assert (HIDES if name == "Hide" else REVEALS) in words(box)
            press(box, name)
            # The box was only shown here, so nothing gives the window back the
            # focus that the end of its `exec` would.
            window.activateWindow()

        return drive

    window.open_character(VILLAIN.id)
    titles = answers(window, *map(with_button, ("Cancel", "Reveal", "Hide")))
    for before, after in (
        ("Hidden", "Hidden"),
        ("Hidden", "Known"),
        ("Known", "Hidden"),
    ):
        assert seal(window).accessibleName() == before
        assert seal(window).toolTip() == TOOLTIPS[before]
        seal(window).setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(seal(window), Qt.Key.Key_Space)
        QApplication.processEvents()
        assert seal(window).accessibleName() == after
        assert window.focusWidget() is seal(window)
        with SagaReader.open(opened) as reads:
            known = reads.get(Character, VILLAIN.id).record.known
        assert known is (after == "Known")
        switch(window)
        assert ("Villain" in window.crumb_names()) is known
        switch(window)
        window.open_character(VILLAIN.id)
    assert titles == [
        "Reveal to the Players",
        "Reveal to the Players",
        "Hide from the Players",
    ]


def test_someone_a_player_plays_has_no_seal(window: MainWindow, sagas: Path):
    """The players always know of them, so there is nothing to reveal."""
    window.open_saga(saga(sagas, records=(replace(VILLAIN, owner="seat-1"),)))
    window.open_character(VILLAIN.id)
    assert not window.page().findChildren(Seal)
