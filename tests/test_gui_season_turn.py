"""What the desktop shows and sounds as a season turns, offscreen: the dial, its
weather and the season's sound, by the settings of the computer it is on."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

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
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QResizeEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton
from season_kit import advance
from seat_kit import (
    host_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from test_port_calendarium import INFO

from armarius import artwork, settings
from armarius.calendarium import SeasonYear
from armarius.commands import Applied, Desk, SingleWriter, UndoAdvance
from armarius.gui import motion, season_dial, season_weather, sounds
from armarius.gui.notice import Notice
from armarius.gui.season_dial import SeasonDial
from armarius.gui.season_panel import SeasonPanel
from armarius.gui.sound_and_motion import SoundAndMotionPart
from armarius.gui.window import MainWindow
from armarius.records import LAST_YEAR, SagaDate
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity

SUMMER, AUTUMN = SeasonYear("Summer", 1220), SeasonYear("Autumn", 1220)
WINTER = SeasonYear("Winter", 1220)
SEPTEMBER = SagaDate(year=1220, month=9, day=1)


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
    """A computer whose Windows animates, with nothing set here."""
    monkeypatch.delenv(motion.ENV_VAR)
    monkeypatch.setattr(motion, "windows_animates", lambda: True)
    monkeypatch.setattr(motion, "_player", None)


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
@pytest.mark.shows("page/saga | Season dial shown after Advance or Undo")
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
@pytest.mark.parametrize("key", [Qt.Key.Key_Escape, Qt.Key.Key_Q, Qt.Key.Key_Tab, None])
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
    focus = window.focusWidget()
    assert focus is not None and window.page().isAncestorOf(focus)


@pytest.mark.usefixtures("moving")
def test_the_dial_goes_when_it_has_run_and_when_its_saga_is_left(
    window: MainWindow, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    end_season(window)
    (dial,) = dials(window)
    before = window.size()
    window.resize(before.width() + 60, before.height() + 40)
    QApplication.processEvents()
    assert dial.geometry() == window.sheet_layout.geometry()
    # A window's first resize names no size before it.
    QApplication.sendEvent(window, QResizeEvent(window.size(), QSize()))
    assert dial.geometry() == window.sheet_layout.geometry()
    # Help, or another page, takes the keyboard and the dial's place.
    window.help.open()
    assert dials(window) == []
    window.open_saga(path)
    open_chapter(window, "Calendarium")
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


@pytest.mark.usefixtures("path", "moving")
def test_reduce_motion_leaves_only_the_seasons_sound(
    window: MainWindow, heard: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # It follows Windows until it is set, though Windows changes meanwhile.
    assert motion.moving()
    monkeypatch.setattr(motion, "windows_animates", lambda: False)
    end_season(window)
    assert (dials(window), heard) == ([], ["autumn"])

    monkeypatch.setattr(motion, "windows_animates", lambda: True)
    undo(window)
    assert len(dials(window)) == 1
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
    dial.draw_at(season_dial.STARTS["hold"])
    with_weather = dial.grab().toImage()

    def undo_at_the_host() -> None:
        undone = writer.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(undone, Applied)

    undo_at_the_host()
    assert wait_until(lambda: heard == ["autumn", "summer"])
    (dial,) = dials(window)
    assert (dial.now, dial.way) == (SUMMER, -1)

    season_weather.set_shown(False)
    assert isinstance(advance(writer, saga_path), Applied)
    assert wait_until(lambda: heard == ["autumn", "summer", "autumn"])
    (dial,) = dials(window)
    dial.draw_at(season_dial.STARTS["hold"])
    assert dial.grab().toImage() != with_weather

    motion.set_reduced(True)
    assert wait_until(lambda: dials(window) == [])
    undo_at_the_host()
    assert wait_until(lambda: heard == ["autumn", "summer", "autumn", "summer"])
    assert dials(window) == []

    motion.set_reduced(False)
    sounds.set_enabled(False)
    assert isinstance(advance(writer, saga_path), Applied)
    assert wait_until(lambda: len(dials(window)) == 1)
    assert heard == ["autumn", "summer", "autumn", "summer"]


@pytest.mark.usefixtures("moving")
def test_a_hosts_advance_leaves_a_seats_keyboard_where_it_was(
    window: MainWindow,
    host: RemoteHost,
    writer: SingleWriter,
    identity: HostIdentity,
    saga_path: Path,
    heard: list[str],
) -> None:
    joined(window, host, identity)
    (gear,) = [
        button
        for button in window.findChildren(QPushButton)
        if button.accessibleName() == "Settings"
    ]
    gear.setFocus()
    assert isinstance(advance(writer, saga_path), Applied)
    assert wait_until(lambda: len(dials(window)) == 1)
    QTest.keyClick(dials(window)[0], Qt.Key.Key_Escape)
    assert window.focusWidget() is gear

    window.help.open()
    reading = window.focusWidget()
    assert isinstance(advance(writer, saga_path), Applied)
    assert wait_until(lambda: heard == ["autumn", "winter"])
    assert dials(window) == [] and window.focusWidget() is reading


def settings_part(window: MainWindow) -> SoundAndMotionPart:
    window.open_settings()
    (part,) = window.findChildren(SoundAndMotionPart)
    return part


def close_settings(window: MainWindow, part: SoundAndMotionPart) -> None:
    part.window().close()
    window.activateWindow()
    QApplication.processEvents()


@pytest.mark.usefixtures("path", "moving")
@pytest.mark.shows("page/shelf | Settings window: Sounds")
def test_sounds_start_on_and_settings_turns_them_off(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    cues: list[str] = []

    class Speakers:
        def play(self, path: Path) -> None:
            cues.append(path.stem)

        def close(self) -> None: ...

    monkeypatch.delenv(sounds.ENV_VAR)
    monkeypatch.setattr(sounds, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(sounds, "Windows", Speakers)
    monkeypatch.setattr(sounds, "_speaker", None)
    part = settings_part(window)
    assert part.sounds.isChecked()
    part.sounds.click()
    end_season(window)
    assert len(dials(window)) == 1 and cues == []
    part.sounds.click()
    undo(window)
    assert cues == ["page", "summer"]


@pytest.mark.usefixtures("path", "moving")
@pytest.mark.shows("page/shelf | Settings window: Reduce motion")
def test_reduce_motion_ticked_in_settings_ends_a_dial_and_starts_no_more(
    window: MainWindow, heard: list[str]
) -> None:
    end_season(window)
    assert len(dials(window)) == 1
    part = settings_part(window)
    assert not part.motion.isChecked()
    part.motion.click()
    assert motion.reduced()
    assert wait_until(lambda: dials(window) == [])
    undo(window)
    assert dials(window) == [] and heard == ["autumn", "summer"]
    part.motion.click()
    close_settings(window, part)
    end_season(window)
    assert len(dials(window)) == 1


@pytest.mark.usefixtures("path", "moving")
@pytest.mark.shows("page/shelf | Settings window: Season weather")
def test_season_weather_turned_off_leaves_the_dial_and_its_sound(
    window: MainWindow, heard: list[str]
) -> None:
    def leaves_falling() -> QImage:
        """The dial at a moment when autumn's leaves fall, if they do."""
        end_season(window)
        undo(window)
        (dial,) = dials(window)
        dial.draw_at(250)
        return dial.grab().toImage()

    with_weather = leaves_falling()
    assert leaves_falling() == with_weather
    part = settings_part(window)
    assert part.weather.isChecked()
    part.weather.click()
    assert leaves_falling() != with_weather
    part.weather.click()
    close_settings(window, part)
    assert leaves_falling() == with_weather
    assert heard == ["autumn", "summer"] * 4


def test_a_choice_that_cannot_be_kept_goes_back_and_says_why(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(**_changes: object) -> None:
        raise OSError("disk full")

    said: list[str] = []

    def told(notice: Notice) -> int:
        said.append(notice.windowTitle())
        return 0

    part = settings_part(window)
    monkeypatch.setattr(settings, "update_settings", full)
    monkeypatch.setattr(Notice, "exec", told)
    for box in (part.sounds, part.motion, part.weather):
        was = box.isChecked()
        box.click()
        assert box.isChecked() == was
    assert said == ["This Choice Wasn't Saved"] * 3


def test_a_computer_with_no_sound_device_stays_silent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tried: list[str] = []

    def refuses(path: str, _flags: int) -> None:
        tried.append(path)
        raise RuntimeError("Failed to play sound")

    winsound = SimpleNamespace(
        PlaySound=refuses, SND_FILENAME=0, SND_ASYNC=0, SND_NODEFAULT=0
    )
    monkeypatch.setitem(sys.modules, "winsound", winsound)
    monkeypatch.setattr(sounds, "sys", SimpleNamespace(platform="win32"))
    cue = artwork.SOUNDS["autumn"]
    sounds.Windows(Mock(spec=sounds.AwakeLink)).play(cue)
    assert tried == [str(cue)]


def test_a_seat_left_shows_nothing_over_the_saga_opened_next(
    window: MainWindow,
    host: RemoteHost,
    identity: HostIdentity,
    sagas: Path,
    heard: list[str],
) -> None:
    joined(window, host, identity)
    seat = window.joined
    assert seat is not None
    later = replace(seat.view, info=replace(INFO, date=SEPTEMBER))
    path = new_saga(sagas, info=INFO)
    window.open_saga(path)
    # Its host's word was on the way as the seat was left.
    seat.view_updated.emit(later, "player")
    assert heard == []
