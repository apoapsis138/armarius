"""Desktop click tests for Host for Players, its Invite box, and the Players
kept in Saga Management."""

from __future__ import annotations

import asyncio
import socket
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import pytest
from gui_kit import (
    INFO,
    answers,
    app_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    button_of,
    click_rail,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    typed,
    wait_until,
    window_fixture,  # noqa: F401 # pyright: ignore[reportUnusedImport]
    words,
)
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QDialog, QLineEdit
from seat_kit import Computer, connect

from armarius.gui import widgets
from armarius.gui.form_window import FormWindow
from armarius.gui.hosting import HostingWindow, InviteDialog
from armarius.gui.hosting_session import HostSession
from armarius.gui.window import MainWindow
from armarius.records import Character
from armarius.remote.invites import decode_invite

ADDRESS = "https://saga.example.org"


@pytest.fixture(name="managed")
def managed_fixture(window: MainWindow, sagas: Path) -> Iterator[HostSession]:
    """The saga open at Saga Management, with Host for Players beside it."""
    window.open_saga(saga(sagas))
    codex = widgets.codex_of(window.page())
    assert codex is not None
    click_rail(codex, "Saga Management")
    assert window.saga is not None and window.saga.hosting is not None
    press_on(window.page(), "Host for Players")
    session = window.saga.hosting
    yield session
    session.desk.close()  # or closing the window asks first


def _shown(session: HostSession) -> HostingWindow:
    assert session.shown is not None
    return session.shown


def _form(does: Callable[[FormWindow], None]) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        does(box)

    return drive


def _agree(label: str) -> Callable[[QDialog], None]:
    return _form(lambda box: press(box, label))


def _noted(said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert said in " ".join(words(box)), words(box)

    return drive


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _host(session: HostSession) -> None:
    def fill(box: FormWindow) -> None:
        typed(box, "Tunnel address", ADDRESS)
        typed(box, "Port", str(_free_port()))
        press(box, "Host")

    answers(session.window, _form(fill), _noted("Hosting for Remote seats."))
    press_on(_shown(session), "Host")
    assert session.desk.hosting


def _add_and_invite(session: HostSession, name: str = "Ana") -> tuple[str, str]:
    """The Invite's line and the passcode shown with it."""
    shown: list[InviteDialog] = []

    def fill(box: FormWindow) -> None:
        typed(box, "Name", name)
        plays = rows(box)["Plays Aodhan"]
        assert isinstance(plays, QCheckBox)
        plays.click()
        press(box, "Add and Invite")

    def keep(box: QDialog) -> None:
        assert isinstance(box, InviteDialog)
        shown.append(box)

    answers(session.window, _form(fill), keep)
    press_on(session.window.page(), "Add", "players")
    (box,) = shown
    said = words(box)
    assert box.issued.passcode in said
    assert " · ".join(box.issued.host_words[:3]) in " ".join(said)
    return box.line.toPlainText(), box.issued.passcode


def test_add_and_invite_a_player_whose_computer_joins_while_the_window_answers(
    managed: HostSession,
) -> None:
    window = managed.window
    _host(managed)
    line, passcode = _add_and_invite(managed)
    assert window.saga is not None
    (player,) = managed.desk.seats().players
    aodhan = window.saga.reader.look_up("char-1")
    assert aodhan is not None and isinstance(aodhan.record, Character)
    assert (player.name, aodhan.record.owner) == ("Ana", player.id)

    computer = Computer(decode_invite(line).pin)
    host = managed.desk.host
    assert host is not None
    signed_in: list[str] = []
    waits, approved = threading.Event(), threading.Event()

    async def join() -> None:
        channel, _ = await connect(host, computer.pin)
        answer = await computer.redeem(channel, line)
        assert answer["status"] == "waiting", answer
        waits.set()
        await asyncio.to_thread(approved.wait)
        channel, _ = await connect(host, computer.pin)
        await computer.status(channel)
        channel, _ = await connect(host, computer.pin)
        signed_in.append((await computer.sign_in(channel, passcode))["type"])

    ticks = [time.monotonic()]
    pulse = QTimer()
    pulse.timeout.connect(lambda: ticks.append(time.monotonic()))
    pulse.start(0)
    seat = threading.Thread(target=asyncio.run, args=(join(),), daemon=True)
    seat.start()
    host_window = _shown(managed)
    assert wait_until(waits.is_set, 5000)
    assert wait_until(lambda: host_window.requests.rowCount() == 1, 5000)
    asked = managed.view().requests[0].cells
    assert asked[:3] == ("Ana", "Study", "A seat")

    host_window.requests.selectRow(0)
    titles = answers(window, _agree("Approve"), _noted("Study collects its seat"))
    press_on(host_window, "Approve")
    assert titles[0] == "Approve Computer"
    approved.set()
    assert wait_until(lambda: not seat.is_alive(), 5000)
    pulse.stop()
    gaps = [after - before for before, after in pairwise(ticks)]
    assert len(gaps) > 10 and max(gaps) < 1  # the window never froze
    assert signed_in == ["welcome"]
    assert [each.live for each in managed.view().seats] == [True]


def test_add_and_invite_waits_for_hosting_and_add_only_does_not(
    managed: HostSession,
) -> None:
    def fill(box: FormWindow) -> None:
        typed(box, "Name", "Ben")
        assert not button_of(box, "Add and Invite").isEnabled()
        assert any("needs hosting to be on" in each for each in words(box))
        passcode = rows(box)["Passcode"]
        assert isinstance(passcode, QLineEdit) and len(passcode.text()) >= 14
        press(box, "Add only")

    answers(managed.window, _form(fill))
    press_on(managed.window.page(), "Add", "players")
    (ben,) = managed.desk.seats().players
    assert (ben.name, ben.has_passcode) == ("Ben", True)
    assert "Players (1)" in words(managed.window.page())


def test_leaving_a_hosted_saga_asks_before_it_stops_hosting(
    managed: HostSession, sagas: Path
) -> None:
    window = managed.window
    other = saga(sagas, replace(INFO, name="Semitae"))
    leave = (
        ("the saga", lambda: window._up_to(0)),  # pyright: ignore[reportPrivateUsage]
        ("the saga", lambda: window.open_saga(other)),
        ("the app", window.close),
    )
    _host(managed)

    def cancel(what: str) -> Callable[[QDialog], None]:
        def drive(box: QDialog) -> None:
            _noted(f"Closing {what} stops hosting")(box)
            box.reject()

        return drive

    for what, does in leave:
        titles = answers(window, cancel(what))
        does()
        assert titles == ["Stop Hosting?"] and managed.desk.hosting

    answers(window, _agree("Close and Stop Hosting"))
    window.open_saga(other)
    assert not managed.desk.hosting
    assert window.saga is not None and window.saga is not managed.saga
