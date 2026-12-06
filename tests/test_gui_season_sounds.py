"""The season's own sound on a season turn (gui/season_panel.py): Advance
Season and Undo Season are heard as the season the saga lands in, from
the dial's first frame, and with Reduce motion on as the sound alone; the
seal is left for an invite. The sound player is a recorder."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gui_steps import answering
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication
from support import everything_saga, quiet

from ars_magica_manager import artwork, storage, undo_season
from ars_magica_manager.gui import motion, pictures, season_weather, sounds
from ars_magica_manager.gui.season_weather import WEATHER
from ars_magica_manager.gui.window import MainWindow
from ars_magica_manager.models.common import SEASONS


@pytest.fixture(scope="module", autouse=True)
def app() -> object:
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


class _Table:
    """What the table sees and hears, in order: each sound as `sound:cue`
    and each of the dial's movements by name, the movements ended at once."""

    def __init__(self) -> None:
        self.events: list[str] = []

    def play(self, path: Path) -> None:
        self.events.append(f"sound:{path.stem}")

    def tween(
        self,
        owner: QObject,
        step: Callable[[float], None],
        ms: int,
        *,
        name: str,
        start: float,
        end: float,
        done: Callable[[], None] | None,
        steady: bool = False,
    ) -> None:
        self.events.append(name)
        step(start)
        step(end)
        if done is not None:
            done()

    def hold(self, owner: QObject, ms: int, then: Callable[[], None]) -> None:
        then()

    def heard(self) -> list[str]:
        return [e.removeprefix("sound:") for e in self.events if e.startswith("sound:")]


@pytest.fixture
def table(monkeypatch: pytest.MonkeyPatch) -> _Table:
    table = _Table()
    monkeypatch.setattr(sounds, "_player", table)
    return table


@pytest.fixture
def moving(monkeypatch: pytest.MonkeyPatch, table: _Table) -> _Table:
    monkeypatch.setattr(motion, "_player", table)
    return table


def _window() -> MainWindow:
    saga = quiet(everything_saga())  # Spring 1220
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show()
    return window


def _advance(window: MainWindow) -> None:
    answering(window, True)
    assert window.season_panel is not None
    window.season_panel.click()


def test_advance_season_sounds_the_new_season_from_the_dials_first_frame(
    moving: _Table,
) -> None:
    window = _window()
    _advance(window)
    assert window.saga is not None and window.saga.current_season == "Summer"
    assert moving.heard() == ["summer"]
    # Heard before the wheel's first step, so it lasts the whole dial.
    start = moving.events.index("sound:summer")
    assert moving.events[start + 1 : start + 3] == ["still", "turn"]
    window.close()


def test_with_reduce_motion_the_seasons_sound_alone_marks_the_turn(
    table: _Table,
) -> None:
    assert not motion.moving()
    window = _window()
    _advance(window)
    assert table.heard() == ["summer"]
    assert "still" not in table.events
    window.close()


def test_with_season_weather_off_the_dial_still_sounds_the_season(
    moving: _Table,
) -> None:
    season_weather.set_shown(False)
    window = _window()
    _advance(window)
    assert moving.heard() == ["summer"]
    assert "turn" in moving.events
    window.close()


def test_undo_season_sounds_the_season_landed_back_in(moving: _Table) -> None:
    window = _window()
    _advance(window)
    moving.events.clear()
    answering(window, True)
    assert window.saga is not None
    window.run(undo_season.undo_command(window.saga))
    assert window.saga.current_season == "Spring"
    assert moving.heard() == ["spring"]
    assert "turn" in moving.events
    window.close()


def test_a_season_whose_weather_has_no_sound_turns_in_silence(
    monkeypatch: pytest.MonkeyPatch, moving: _Table
) -> None:
    monkeypatch.setattr(season_weather, "WEATHER", {"Spring": season_weather.Fall()})
    window = _window()
    ended: list[str] = []
    window._turn_the_dial(lambda: ended.append("then"))  # to Summer: none at all
    assert ended == ["then"]
    assert moving.heard() == []
    window.close()


def test_each_season_has_its_own_registered_sound() -> None:
    cues = [WEATHER[season].sound for season in SEASONS]
    assert cues == ["spring", "summer", "autumn", "winter"]
    for cue in cues:
        assert cue is not None and artwork.SOUNDS[cue].is_file()
    assert "seal" in artwork.SOUNDS  # kept for invites
