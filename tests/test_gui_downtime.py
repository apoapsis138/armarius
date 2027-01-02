"""Run Downtime on the desktop, pressed offscreen: how far to run, where the
window goes after, and what it says of a run that stopped early."""

from __future__ import annotations

from concurrent.futures import Future
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, new_saga, saga_snapshot
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    button_of,
    buttons_of,
    open_chapter,
    pick,
    press,
    press_on,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    typed,
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from joined_kit import joined
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QDialog
from season_kit import planning
from seat_kit import (
    host_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    identity_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    writer_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from test_downtime import MARCUS, PELAGIUS, planned, played, run
from test_gui_calendarium import called, shown
from test_gui_season_turn import (
    dials,
    heard_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    moving_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
)
from test_seasons_page import GUNTER, by_default

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Desk, SingleWriter
from armarius.gui.form_window import FormWindow
from armarius.gui.month_page import MonthPage
from armarius.gui.waiting import settled
from armarius.gui.widgets import codex_of
from armarius.gui.window import MainWindow
from armarius.port.seasons_page import seasons_view
from armarius.records import SEASONS, Record, SagaDate, Season
from armarius.remote.client import SeatClient
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.seats import DESKTOP
from armarius.store import SagaReader

RUN = "Run Downtime"
STOPPED = "Downtime Stopped"


@pytest.fixture(name="saga_path")
def saga_path_fixture(tmp_path: Path) -> Path:
    """A saga whose Summer can't end, as Marcus has no plan for it."""
    return new_saga(tmp_path, MARCUS, PELAGIUS, *planned("Spring"))


def opened(window: MainWindow, sagas: Path, *records: Record) -> Path:
    path = new_saga(sagas, *records)
    window.open_saga(path)
    open_chapter(window, "Seasons")
    return path


def until(season: Season, year: int, seasons: int, *shown: str) -> Any:
    """Fills in the form and runs, once it has `shown` that."""

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        pick(box, "Run until", season)
        typed(box, "Year", str(year))
        # A host says what comes of each answer a moment later.
        assert wait_until(lambda: {f"{seasons} seasons", *shown} <= set(words(box)))
        assert wait_until(box.confirm.isEnabled)
        press(box, "Run")

    return drive


def today(path: Path) -> SagaDate:
    with SagaReader.open(path) as saga:
        return saga.info().date


@pytest.mark.usefixtures("moving")
@pytest.mark.shows("dialog/downtime-run")
@pytest.mark.shows("tab/saga/Seasons | downtime_run (More action)")
def test_a_run_opens_the_last_season_it_played_and_turns_the_dial_once(
    window: MainWindow, sagas: Path
) -> None:
    path = opened(window, sagas, MARCUS, PELAGIUS, *planned(*SEASONS))
    open_chapter(window, "Calendarium")
    called(window.page(), "Next Month").click()
    open_chapter(window, "Seasons")
    early = "It stops early when something needs you."
    titles = answers(window, until("Winter", 1220, 3, "Spring 1220", early))
    press_on(window.page(), RUN, "Seasons Played")
    assert titles == [RUN] and today(path) == SagaDate(year=1220, month=12, day=1)
    codex = codex_of(window.page())
    assert codex is not None and codex.chapters() == ["1220"]
    said = words(window.page())
    assert {"Spring 1220", "Autumn 1220"} <= set(said) and STOPPED not in said
    (dial,) = dials(window)
    assert str(dial.now) == "Winter 1220"
    window.back()
    open_chapter(window, "Calendarium")
    assert shown(window, MonthPage).month.title == "December 1220"


def test_a_run_says_where_it_stopped_until_what_stopped_it_is_settled(
    window: MainWindow, sagas: Path
) -> None:
    opened(window, sagas, MARCUS, PELAGIUS, *planned("Spring"))
    answers(window, until("Spring", 1222, 8))
    press_on(window.page(), RUN, "Seasons Played")
    for on_its_own_page in (True, False):
        if not on_its_own_page:
            window.back()
            open_chapter(window, "Seasons")
        said = words(window.page())
        for each in (
            STOPPED,
            "Spring 1222",
            "Spring 1220 to Spring 1220 (1 season)",
            "Summer 1220, not yet played",
            "\N{HEAVY BALLOT X} Marcus has no plan",
        ):
            assert each in said

    def save(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        press(box, "Save")

    titles = answers(window, save)
    press_on(window.page(), "Plan", STOPPED)
    assert titles == ["Plan Season: Marcus"]
    assert STOPPED not in words(window.page())


def test_a_run_that_cant_begin_says_why_and_changes_nothing(
    window: MainWindow, sagas: Path
) -> None:
    """Even one over ten years isn't asked about first."""
    path = opened(window, sagas, MARCUS, PELAGIUS)
    before, trail = saga_snapshot(path), window.crumb_names()
    titles = answers(window, until("Spring", 1240, 80))
    press_on(window.page(), RUN, "Seasons Played")
    assert (titles, window.crumb_names()) == ([RUN], trail)
    said = words(window.page())
    assert said.index(STOPPED) < said.index("Needs You", said.index(STOPPED))
    assert "No season: the date has not moved" in said
    assert "\N{HEAVY BALLOT X} Marcus has no plan" in said
    assert saga_snapshot(path) == before


def test_a_run_over_ten_years_is_asked_about_and_undone_at_once(
    window: MainWindow, sagas: Path
) -> None:
    finished = (by_default(GUNTER, year) for year in range(1211, 1220))
    path = opened(window, sagas, GUNTER, *finished)
    before = saga_snapshot(path)
    shown = (
        "This plays 49 seasons, Spring 1220 to Spring 1232, and stops at Summer 1232."
    )

    def asked(button: str) -> Any:
        def drive(box: QDialog) -> None:
            assert isinstance(box, FormWindow)
            assert any(shown in each for each in words(box))
            press(box, button)

        return drive

    titles = answers(window, until("Summer", 1232, 49), asked("Cancel"))
    press_on(window.page(), RUN, "Seasons Played")
    assert titles == [RUN, "Run over Ten Years?"]
    assert saga_snapshot(path) == before

    answers(window, until("Summer", 1232, 49), asked("Run"))
    press_on(window.page(), RUN, "Seasons Played")
    assert today(path) == SagaDate(year=1232, month=6, day=1)
    codex = codex_of(window.page())
    assert codex is not None and "1232" in codex.chapters()
    assert "1211" not in codex.chapters()
    window.back()
    open_chapter(window, "Calendarium")
    press_on(window.page(), "Undo Advance", "Calendarium")
    assert today(path) == INFO.date
    with SagaReader.open(path) as saga:
        years = seasons_view(saga, DESKTOP, load_definitive_edition()).chapters
    assert [each.title for each in years] == [str(y) for y in range(1219, 1210, -1)]


def test_what_is_wrong_with_the_season_is_said_as_it_is_picked(
    window: MainWindow, sagas: Path
) -> None:
    path = opened(window, sagas, PELAGIUS)

    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Year", "1220")
        assert "Downtime runs until a season after Spring 1220." in words(box)
        typed(box, "Year", "1250")
        assert "Downtime runs at most 25 years at once." in words(box)
        press(box, "Run")
        assert box.isVisible()

    answers(window, drive)
    press_on(window.page(), RUN, "Seasons Played")
    assert today(path) == INFO.date


def test_a_player_has_no_run_and_a_joined_storyguide_waits_longer_for_theirs(
    window: MainWindow,
    host: RemoteHost,
    identity: HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    long: list[bool] = []
    ask_page = SeatClient.ask_page

    def asks(client: SeatClient, *asked: Any, takes_long: bool = False) -> Any:
        long.append(takes_long)
        return ask_page(client, *asked, takes_long=takes_long)

    monkeypatch.setattr(SeatClient, "ask_page", asks)
    joined(window, host, identity, "storyguide")
    open_chapter(window, "Seasons")
    answers(window, until("Spring", 1222, 8))
    assert not any(long)
    press_on(window.page(), RUN, "Seasons Played")
    assert any(long) and today(saga_path) == SagaDate(year=1220, month=6, day=1)
    assert wait_until(lambda: STOPPED in words(window.page()))
    assert button_of(window.page(), "Plan", STOPPED).isEnabled()

    host.set_role("ana", "player")

    def gone() -> bool:
        return RUN not in buttons_of(window.page())

    assert wait_until(gone)
    assert STOPPED not in words(window.page())


@pytest.mark.usefixtures("moving")
def test_a_hosts_run_turns_a_seats_dial_once_and_leaves_its_page(
    window: MainWindow,
    host: RemoteHost,
    writer: SingleWriter,
    identity: HostIdentity,
    saga_path: Path,
    heard: list[str],
) -> None:
    joined(window, host, identity)
    open_chapter(window, "Seasons")
    trail = window.crumb_names()
    for season in ("Summer", "Autumn"):
        planned_now = planning(saga_path, Desk(), SeasonYear(season, 1220))
        assert isinstance(writer.submit(planned_now).result(10), Applied)
    assert played(writer, run(saga_path)).stopped == "target"
    assert wait_until(lambda: [str(d.now) for d in dials(window)] == ["Winter 1220"])
    assert heard == ["winter"] and window.crumb_names() == trail


@pytest.mark.usefixtures("app")
def test_the_window_goes_on_being_drawn_while_a_change_is_long_in_the_making() -> None:
    """What ends the wait here is done by the window's own loop."""
    made: Future[str] = Future()
    pointers: list[object] = []
    QTimer.singleShot(650, lambda: pointers.append(QApplication.overrideCursor()))
    QTimer.singleShot(700, lambda: made.set_result("made"))
    assert settled(made) == "made"
    (pointer,) = pointers
    assert isinstance(pointer, QCursor)
    assert pointer.shape() == Qt.CursorShape.WaitCursor
    broken: Future[str] = Future()
    QTimer.singleShot(150, lambda: broken.set_exception(OSError("disk")))
    with pytest.raises(OSError, match="disk"):
        settled(broken)
    assert QApplication.overrideCursor() is None
