"""Desktop click tests for Host for Players, its Invite box, and the Players
kept in Saga Management."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

import pytest
from gui_kit import (
    INFO,
    answers,
    app_fixture,
    button_of,
    click_rail,
    click_row,
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,
    typed,
    wait_until,
    window_fixture,
    words,
)
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QDialog, QLineEdit, QPushButton
from seat_kit import Computer, connect, free_port

from armarius.gui import widgets
from armarius.gui.form_window import FormWindow
from armarius.gui.hosting import HostingWindow, InviteDialog
from armarius.gui.hosting_session import HostSession
from armarius.gui.window import MainWindow
from armarius.port.players import agree_form
from armarius.records import Character, Covenant
from armarius.remote.desk import log_file
from armarius.remote.invites import decode_invite
from armarius.store import SagaStore, SavedPasscodeRequest

__all__ = ["app_fixture", "sagas_fixture", "window_fixture"]

ADDRESS = "https://saga.example.org"


@pytest.fixture(name="managed")
def managed_fixture(window: MainWindow, sagas: Path) -> Iterator[HostSession]:
    """The saga open at Saga Management, with Host for Players beside it. One
    covenant is assigned to the storyguide `player-ana`, whom a test may add."""
    path = saga(sagas)
    theirs = Covenant(id="cov-1", name="Semita", storyguide_id="player-ana")
    with SagaStore.open(path) as store, store.write() as saved:
        saved.put(theirs)
    window.open_saga(path)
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


def _form(does: Callable[[FormWindow[Any, Any]], None]) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        does(cast("FormWindow[Any, Any]", box))

    return drive


def _agree(label: str) -> Callable[[QDialog], None]:
    return _form(lambda box: press(box, label))


def _noted(said: str) -> Callable[[QDialog], None]:
    def drive(box: QDialog) -> None:
        assert said in " ".join(words(box)), words(box)

    return drive


def _host(session: HostSession) -> None:
    def fill(box: FormWindow) -> None:
        typed(box, "Tunnel address", ADDRESS)
        typed(box, "Port", str(free_port()))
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


@pytest.mark.shows("dialog/issue-invite")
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
        ("the saga", window.back),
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


def test_player_view_puts_the_window_away_and_goes_on_hosting(
    managed: HostSession,
) -> None:
    window = managed.window
    _host(managed)
    window.changes.switch_view()
    codex = widgets.codex_of(window.page())
    assert codex is not None and "Saga Management" not in codex.chapters()
    assert not _shown(managed).isVisible() and managed.desk.hosting

    window.changes.switch_view()
    managed.open()
    assert _shown(managed).isVisible() and _shown(managed).stop.isVisible()


def test_what_is_asked_ends_with_the_saga_and_outlives_a_new_theme(
    managed: HostSession,
) -> None:
    window, first = managed.window, _shown(managed)

    def repaint(box: FormWindow) -> None:
        window.choose_theme("Flambeau", True)
        typed(box, "Tunnel address", ADDRESS)
        typed(box, "Port", str(free_port()))
        press(box, "Host")

    drawn_over: list[object] = []
    answers(window, _form(repaint), lambda box: drawn_over.append(box.parent()))
    press_on(first, "Host")
    second = _shown(managed)
    assert second is not first and drawn_over == [second]

    done: list[str] = []

    def closed_under(box: FormWindow) -> None:
        managed.close()
        assert not box.isVisible()
        press(box, "Go on")

    answers(window, _form(closed_under))
    managed.run(lambda: agree_form("Asked", "?", lambda: done.append("did"), "Go on"))
    assert not done and not managed.desk.hosting


def _join(session: HostSession, line: str, name: str = "Study") -> None:
    """A computer redeems the Invite `line`, and waits to be let in."""
    host = session.desk.host
    assert host is not None

    async def redeem() -> None:
        computer = Computer(decode_invite(line).pin)
        channel, _ = await connect(host, computer.pin)
        await computer.redeem(channel, line, name)

    asyncio.run(redeem())
    _shown(session).refresh()


def _edit(session: HostSession, *drives: Callable[[QDialog], None]) -> None:
    """Edit Ana, from the page."""
    click_row(session.window.page(), "Ana")
    answers(session.window, *drives)
    press_on(session.window.page(), "Edit", "players")


def _press_over(
    session: HostSession, button: QPushButton, *drives: Callable[[QDialog], None]
) -> None:
    """Press one of the window's own buttons; a box over it may have one alike."""
    titles = answers(session.window, *drives)
    assert button.isEnabled()
    button.click()
    assert len(titles) == len(drives), titles


@pytest.mark.shows("dialog/remote-seats-list")
@pytest.mark.shows("dialog/host-remote-seats")
@pytest.mark.shows("page/saga | Host for Players")
@pytest.mark.shows("tab/saga/Saga Management | host_saga (More action)")
@pytest.mark.shows("tab/saga/Saga Management | stop_hosting (More action)")
@pytest.mark.shows("dialog/host-remote-seats | Approve a device")
@pytest.mark.shows("dialog/host-remote-seats | Reject a device or passcode ask")
@pytest.mark.shows("dialog/host-remote-seats | Set New Passcode")
@pytest.mark.shows("dialog/host-remote-seats | Revoke a seat")
@pytest.mark.shows("dialog/host-remote-seats | Rotate Host Key")
def test_each_request_and_seat_is_decided_in_the_window(managed: HostSession) -> None:
    window, shown = managed.window, _shown(managed)
    assert not shown.revoke.isEnabled() and not shown.approve.isEnabled()
    _host(managed)
    line, _ = _add_and_invite(managed)
    ana = managed.desk.seats().players[0].id
    window.ask = lambda box: box.exec()

    _join(managed, line, "Laptop")
    assert shown.windowTitle() == "Host for Players (1 waiting)"
    shown.requests.selectRow(0)
    _press_over(
        managed, shown.reject_button, _agree("Reject"), _noted("Laptop gets no seat")
    )
    assert not shown.requests.isVisible() and shown.no_requests.isVisible()

    lines: list[str] = []

    def copied(box: QDialog) -> None:
        assert isinstance(box, InviteDialog) and not box.issued.passcode
        box.copy.click()
        assert QGuiApplication.clipboard().text() == box.issued.line
        lines.append(box.issued.line)

    for name in ("Study", "Tower"):
        _press_over(managed, shown.issue, _agree("Issue"), copied)
        _join(managed, lines[-1], name)
        shown.requests.selectRow(0)
        _press_over(managed, shown.approve, _agree("Approve"), _noted(name))

    shown.seats.selectRow([each.cells[1] for each in shown.view.seats].index("Study"))
    assert shown.revoke.isEnabled()
    _press_over(managed, shown.revoke, _agree("Revoke"), _noted("Study is cut off now"))
    assert not shown.revoke.isEnabled()
    assert {each.cells[1]: each.live for each in shown.view.seats} == {
        "Study": False,
        "Tower": True,
    }

    (tower,) = managed.desk.seats().live(ana)
    pin = managed.desk.key()[1]
    assert window.saga is not None
    window.saga.writer.seats.save_passcode_request(
        SavedPasscodeRequest(ana, tower.id, pin, time.time())
    )
    shown.refresh()
    shown.requests.selectRow(0)
    assert shown.new_passcode.isEnabled() and not shown.approve.isEnabled()

    def give(box: FormWindow) -> None:
        typed(box, "New passcode", "a passcode of their own")
        press(box, "Save")

    _press_over(managed, shown.new_passcode, _form(give))
    assert not shown.view.requests

    _press_over(managed, shown.rotate, _agree("Rotate Host Key"), _noted("new key"))
    assert managed.desk.key()[1] != pin
    assert not any(each.live for each in shown.view.seats)

    said = [each.cells[1] for each in shown.view.log]
    assert said[0] == "Host key rotated" and "Request rejected" in said
    shown.log_filter.setCurrentText("Ana")
    cells = [shown.log.item(row, 2) for row in range(shown.log.rowCount())]
    assert {each.text() for each in cells if each} == {"Ana"} and all(cells)

    _press_over(managed, shown.stop, _agree("Stop Hosting"), _noted("Stopped hosting"))
    assert not managed.desk.hosting and shown.start.isVisible()


@pytest.mark.shows("tab/saga/Saga Management")
@pytest.mark.shows("page/content | Players > The players")
@pytest.mark.shows("page/content | Players > Issue Invite")
@pytest.mark.shows("tab/saga/Saga Management | Players list")
@pytest.mark.shows("tab/saga/Saga Management | Add, Edit and Delete a Player")
@pytest.mark.shows("tab/saga/Saga Management | Issue Invite")
@pytest.mark.shows("tab/saga/Saga Management | Inspector: Player and passcode state")
def test_a_player_is_edited_or_deleted_unless_the_saga_needs_them(
    managed: HostSession,
) -> None:
    _host(managed)
    line, _ = _add_and_invite(managed)
    _join(managed, line)
    shown = _shown(managed)
    shown.requests.selectRow(0)
    _press_over(managed, shown.approve, _agree("Approve"), _noted("Study"))
    ana = managed.desk.seats().players[0].id

    def promote(box: FormWindow) -> None:
        pick(box, "Role", "storyguide")
        press(box, "Save")

    def think_again(box: QDialog) -> None:
        assert "Within seconds Study will see" in " ".join(words(box))
        box.reject()

    _edit(managed, _form(promote), think_again)
    assert managed.desk.seats().players[0].role == "player"
    _edit(managed, _form(promote), _agree("Make Storyguide"))
    assert managed.desk.seats().players[0].role == "storyguide"

    def refused(box: FormWindow) -> None:
        press(box, "Delete")
        assert "Cannot remove that Player" in box.error.text()

    answers(managed.window, _form(refused))
    managed.delete_player(ana)
    assert managed.desk.seats().player(ana) is not None
    ben = managed.desk.add_player("Ben", "player", "a passcode of their own")
    managed.window.redraw_in_place()
    click_row(managed.window.page(), "Ben")
    codex = widgets.codex_of(managed.window.page())
    assert codex is not None
    assert "set (edit the player to give" in " ".join(words(codex.inspector))
    titles = answers(managed.window, _agree("Issue"), _noted("Send Ben this line"))
    press_on(managed.window.page(), "Issue Invite", "players")
    assert titles == ["Issue Invite", "Invite for Ben"]
    titles = answers(managed.window, _agree("Delete"))
    press_on(managed.window.page(), "Delete", "players")
    assert titles == ["Delete Player"] and managed.desk.seats().player(ben) is None


def test_a_storyguides_computer_comes_with_a_warning_and_their_covenant_keeps_them(
    managed: HostSession,
) -> None:
    _host(managed)
    shown = _shown(managed)
    ana, host = "player-ana", managed.desk.host
    assert host is not None
    host.add_player(ana, "storyguide", "a passcode of their own", name="Ana")
    _join(managed, managed.desk.issue_invite(ana).line, "Tower")
    shown.requests.selectRow(0)

    def warned(box: QDialog) -> None:
        said = " ".join(words(box))
        assert "☞" in said and "Ana is a storyguide" in said, said
        _agree("Approve")(box)

    _press_over(managed, shown.approve, warned, _noted("Tower"))

    def demote(box: FormWindow) -> None:
        pick(box, "Role", "player")
        press(box, "Save")
        assert "Cannot change that storyguide" in box.error.text()

    managed.window.redraw_in_place()
    _edit(managed, _form(demote))
    assert managed.desk.seats().players[0].role == "storyguide"

    def demote_and_answer(box: FormWindow) -> None:
        typed(box, "New passcode", "another of their own")
        demote(box)

    (tower,) = managed.desk.seats().live(ana)
    assert managed.window.saga is not None
    managed.window.saga.writer.seats.save_passcode_request(
        SavedPasscodeRequest(ana, tower.id, managed.desk.key()[1], time.time())
    )
    shown.refresh()
    shown.requests.selectRow(0)
    _press_over(managed, shown.new_passcode, _form(demote_and_answer))
    assert shown.view.requests, "the passcode was changed all the same"

    kept = log_file(managed.window.saga.reader.saga_id)
    kept.unlink()
    kept.mkdir()
    shown.log_filter.setCurrentText("Ana")
    shown.refresh()
    (only,) = [shown.log.item(row, 1) for row in range(shown.log.rowCount())]
    assert only is not None and "can't be read" in only.text()
