"""What the desktop shows and sounds as a season turns, offscreen: the dial, its
weather and the season's sound, by the settings of the computer it is on."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import assert_refused_unchanged, new_saga
from gui_kit import (
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    open_chapter,
    press_on,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from joined_kit import joined
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from season_kit import advance
from seat_kit import (
    host_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from test_port_calendarium import INFO

from armarius.calendarium import SeasonYear
from armarius.commands import Applied, SingleWriter
from armarius.gui import motion, season_dial, sounds
from armarius.gui.season_dial import SeasonDial
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.window import MainWindow
from armarius.records import LAST_YEAR, SagaDate
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity

SUMMER, AUTUMN = SeasonYear("Summer", 1220), SeasonYear("Autumn", 1220)
WINTER = SeasonYear("Winter", 1220)


class Heard:
    def __init__(self) -> None:
        self.cues: list[str] = []

    def play(self, path: Path) -> None:
        assert path.is_file()
        self.cues.append(path.stem)


@pytest.fixture(name="heard")
def heard_fixture(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The sounds played, by cue."""
    player = Heard()
    monkeypatch.setattr(sounds, "_speaker", player)
    return player.cues


@pytest.fixture(name="moving")
def moving_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(motion, "_player", motion.Moving())


@pytest.fixture(name="saga_path")
def saga_path_fixture(tmp_path: Path) -> Path:
    """The saga a host has open."""
    return new_saga(tmp_path, info=INFO)


@pytest.fixture(name="path")
def path_fixture(window: MainWindow, sagas: Path) -> Path:
    """A saga open on its Calendarium, in Summer 1220."""
    path = new_saga(sagas, info=INFO)
    window.open_saga(path)
    open_chapter(window, "Calendarium")
    return path


def dials(window: MainWindow) -> list[SeasonDial]:
    return [each for each in window.findChildren(SeasonDial) if each.isVisible()]


def end_season(window: MainWindow) -> None:
    panel = window.page().findChild(SeasonPanel)
    assert panel is not None
    panel.card.setFocus()
    QTest.keyClick(panel.card, Qt.Key.Key_Return)
    QApplication.processEvents()  # the window hears of a change by the queue


def undo(window: MainWindow) -> None:
    press_on(window.page(), "Undo Advance", "Calendarium")
    QApplication.processEvents()


def on_top(dial: SeasonDial, ms: float) -> str:
    dial.draw_at(ms)
    return max(dial.places(), key=lambda place: place[1])[2]


@pytest.mark.usefixtures("path", "moving")
def test_the_dial_turns_on_with_advance_season_and_back_with_its_undo(
    window: MainWindow, heard: list[str]
) -> None:
    settled = season_dial.STARTS["settle"]
    assert season_dial.RUN == 4750
    end_season(window)
    (dial,) = dials(window)
    assert (dial.now, dial.way, heard) == (AUTUMN, 1, ["autumn"])
    assert (on_top(dial, 0), on_top(dial, settled)) == ("Summer", "Autumn")
    assert dial.geometry() == window.sheet_layout.geometry()

    # A turn while the last is still on show takes its place.
    undo(window)
    (dial,) = dials(window)
    assert (dial.now, dial.way) == (SUMMER, -1)
    assert (on_top(dial, 0), on_top(dial, settled)) == ("Autumn", "Summer")
    for _ in range(2):
        end_season(window)
    (dial,) = dials(window)
    assert (dial.now, dial.way) == (WINTER, 1)
    assert heard == ["autumn", "summer", "autumn", "winter"]


@pytest.mark.usefixtures("path", "moving")
@pytest.mark.parametrize("key", [Qt.Key.Key_Escape, Qt.Key.Key_Q, None])
def test_a_key_or_a_click_ends_the_dial_and_does_nothing_else(
    window: MainWindow, key: Qt.Key | None
) -> None:
    end_season(window)
    (dial,) = dials(window)
    assert window.focusWidget() is dial
    trail = window.crumb_names()
    if key is None:
        QTest.mouseClick(dial, Qt.MouseButton.LeftButton)
    else:
        QTest.keyClick(dial, key)
    assert dials(window) == [] and window.isVisible()
    assert window.crumb_names() == trail
    # The keyboard is back on the page.
    focus = window.focusWidget()
    assert focus is not None and window.page().isAncestorOf(focus)


@pytest.mark.usefixtures("moving")
def test_the_dial_goes_when_it_has_run_and_when_its_saga_is_closed(
    window: MainWindow, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    end_season(window)
    assert len(dials(window)) == 1
    window.close_saga()
    window.redraw()
    assert dials(window) == []

    quick = tuple((step, 5) for step, _ms in season_dial.STEPS)
    monkeypatch.setattr(season_dial, "STEPS", quick)
    window.open_saga(path)
    open_chapter(window, "Calendarium")
    end_season(window)
    assert len(dials(window)) == 1
    assert wait_until(lambda: dials(window) == [])


@pytest.mark.usefixtures("path")
def test_reduce_motion_leaves_only_the_seasons_sound(
    window: MainWindow, heard: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    end_season(window)
    assert (dials(window), heard) == ([], ["autumn"])

    monkeypatch.setattr(motion, "_player", motion.Moving())
    undo(window)
    assert len(dials(window)) == 1
    # Turned on while the dial runs, it ends the dial there.
    motion.set_reduced(True)
    assert wait_until(lambda: dials(window) == [])
    assert heard == ["autumn", "summer"]


@pytest.mark.usefixtures("moving")
def test_a_refused_advance_shows_and_sounds_nothing(
    window: MainWindow, sagas: Path, heard: list[str]
) -> None:
    last = SagaDate(year=LAST_YEAR, month=12, day=10)
    path = new_saga(sagas, info=replace(INFO, date=last))
    window.open_saga(path)
    assert window.saga is not None
    writer = window.saga.writer
    assert_refused_unchanged(writer, path, lambda: advance(writer, path))
    QApplication.processEvents()
    assert dials(window) == [] and heard == []


@pytest.mark.usefixtures("moving")
def test_a_joined_seat_turns_its_own_dial_by_its_own_settings(
    window: MainWindow,
    host: RemoteHost,
    writer: SingleWriter,
    identity: HostIdentity,
    saga_path: Path,
    heard: list[str],
) -> None:
    joined(window, host, identity)
    trail = window.crumb_names()
    assert dials(window) == [] and heard == []
    assert isinstance(advance(writer, saga_path), Applied)
    assert wait_until(lambda: len(dials(window)) == 1)
    (dial,) = dials(window)
    assert (dial.now, dial.way, heard) == (AUTUMN, 1, ["autumn"])
    assert window.crumb_names() == trail
    motion.set_reduced(True)
    assert wait_until(lambda: dials(window) == [])
    assert isinstance(advance(writer, saga_path), Applied)
    assert wait_until(lambda: heard == ["autumn", "winter"])
    assert dials(window) == []
