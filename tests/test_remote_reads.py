"""What the Remote seat host reads and writes on its worker thread: none of it
holds up the host's loop, and no seat is sent a view out of its turn."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on
from seat_kit import (
    connect,
    join,
    new_identity,
    recv_answer,
    recv_json,
    seat_player,
    send_json,
)

from armarius.commands import Applied, Desk, Put, RecordsRead, SingleWriter
from armarius.records import Character, Secret
from armarius.remote import host as hosting
from armarius.remote.host import RemoteHost
from armarius.remote.identity import HostIdentity
from armarius.remote.secure import ChannelClosed, SecureChannel
from armarius.store import SagaReader, SagaReads, SagaStore, SeatAuthReader

ANAS = Character(
    id="anas",
    name="Tytalus",
    owner="ana",
    play_state="In Creation",
    secrets=(Secret(id="s-1", title="Plot", text="Hidden."),),
)


class Gate:
    """Holds up what it wraps, once the work is done and before its answer is
    given, while it is shut."""

    def __init__(self) -> None:
        self.reached = threading.Event()
        self._open = threading.Event()
        self._open.set()

    def shut(self) -> None:
        self.reached.clear()
        self._open.clear()

    def open(self) -> None:
        self._open.set()

    def wrap[**P, A](self, work: Callable[P, A]) -> Callable[P, A]:
        def held(*args: P.args, **kwargs: P.kwargs) -> A:
            done = work(*args, **kwargs)
            self.reached.set()
            self._open.wait(5)
            return done

        return held

    async def arrived(self) -> None:
        assert await asyncio.to_thread(self.reached.wait, 5)


@pytest.fixture
def gate() -> Iterator[Gate]:
    gate = Gate()
    yield gate
    gate.open()


@pytest.fixture
def identity() -> HostIdentity:
    return new_identity()


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = new_saga(tmp_path)
    with SagaStore.open(path) as saga, saga.write() as tx:
        shown = tx.keep_picture("portraits", b"\x89PNG\r\n\x1a\nTytalus")
        tx.put(replace(ANAS, portrait=shown))
    return path


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        yield single


@pytest.fixture
def host(
    writer: SingleWriter, path: Path, identity: HostIdentity, tmp_path: Path, gate: Gate
) -> Iterator[RemoteHost]:
    remote = RemoteHost(
        writer=writer,
        saga_path=path,
        identity=identity,
        audit_path=tmp_path / "audit.jsonl",
    )
    yield remote
    gate.open()
    remote.stop()


def _rename(writer: SingleWriter, path: Path, name: str) -> int:
    """The storyguide renames Ana's character; the change counter after it."""
    with SagaReader.open(path) as saga:
        held = saga.get(Character, "anas")
    asked = Put(
        actor=Desk(),
        read=RecordsRead({"anas": held.version}),
        record=replace(held.record, name=name),
        words="Renamed.",
    )
    done = writer.submit(asked).result(5)
    assert isinstance(done, Applied) and done.event
    return done.event.change_counter


def _seen(message: dict[str, Any]) -> tuple[str, int]:
    """The name Ana's character has in a view sent, and that view's counter."""
    (record,) = message["view"]["records"]
    return record["fields"]["name"], message["view"]["change_counter"]


async def _next(channel: SecureChannel, kind: str) -> dict[str, Any]:
    while (message := await recv_json(channel))["type"] != kind:
        pass
    return message


OF_ANAS = {"character_id": "anas", "read": {"anas": 1}, "as_role": "player"}


@pytest.mark.parametrize(
    ("slow", "asked", "answered"),
    [
        (
            (hosting, "seat_view"),
            {"type": "finish_creation", **OF_ANAS},
            "view_update",
        ),
        (
            (SingleWriter, "creation_checklist"),
            {"type": "creation_checklist", **OF_ANAS},
            "creation_checks",
        ),
        ((SagaReader, "picture"), {"type": "get_picture"}, "picture"),
        (
            (Path, "open"),
            {
                "type": "change_passcode",
                "proof": "0" * 64,
                "salt": "0" * 32,
                "digest": "0" * 64,
            },
            "error",
        ),
    ],
    ids=["view", "question", "picture", "audit"],
)
async def test_a_slow_read_or_audit_entry_keeps_no_other_connection_waiting(
    host: RemoteHost,
    identity: HostIdentity,
    gate: Gate,
    monkeypatch: pytest.MonkeyPatch,
    slow: tuple[Any, str],
    asked: dict[str, Any],
    answered: str,
) -> None:
    ana, _, computer, welcome = await seat_player(host, identity.pin, "ana")
    other, _ = await connect(host, identity.pin)
    if answered == "picture":
        (shown,) = welcome["view"]["pictures"]
        asked = {**asked, "name": shown}
    monkeypatch.setattr(*slow, gate.wrap(getattr(*slow)))
    gate.shut()

    await send_json(ana, {**asked, "request_id": "slow"})
    await gate.arrived()
    challenge = await asyncio.wait_for(computer.hello(other), 2)
    gate.open()

    assert challenge["type"] == "challenge"
    assert (await _next(ana, answered))["type"] == answered


async def test_a_burst_of_commits_reaches_a_seat_in_order_and_ends_at_the_last(
    host: RemoteHost,
    writer: SingleWriter,
    path: Path,
    identity: HostIdentity,
    gate: Gate,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = gate.wrap(hosting.seat_view)
    views: list[int] = []

    def counted(*args: Any) -> Any:
        view = read(*args)
        views.append(view.change_counter)
        return view

    monkeypatch.setattr(hosting, "seat_view", counted)
    ana, _, _, _ = await seat_player(host, identity.pin, "ana")
    views.clear()
    gate.shut()

    first = _rename(writer, path, "Tytalus Primus")
    await gate.arrived()
    for name in ("Secundus", "Tertius", "Quartus"):
        _rename(writer, path, name)
    # Named again as in the last view the seat holds, not as in the one on its way.
    last = _rename(writer, path, "Tytalus")
    gate.open()

    assert _seen(await _next(ana, "view_update")) == ("Tytalus Primus", first)
    assert _seen(await _next(ana, "view_update")) == ("Tytalus", last)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(ana.receive(), 0.2)
    assert views == [first, last]


async def test_a_change_made_while_a_seat_is_welcomed_still_reaches_it(
    host: RemoteHost,
    writer: SingleWriter,
    path: Path,
    identity: HostIdentity,
    gate: Gate,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, pipe, computer, _ = await seat_player(host, identity.pin, "ana")
    pipe.close_peer()
    with pytest.raises(ChannelClosed):
        await first.receive()
    before = _rename(writer, path, "Tytalus Primus")
    monkeypatch.setattr(hosting, "seat_view", gate.wrap(hosting.seat_view))
    again, _ = await connect(host, identity.pin)
    challenge = await computer.hello(again)
    gate.shut()

    proof = computer.proof(challenge)
    await send_json(again, {"type": "prove", "proof": proof})
    await gate.arrived()
    after = _rename(writer, path, "Secundus")
    gate.open()

    welcome, update = await recv_json(again), await recv_json(again)
    assert (welcome["type"], update["type"]) == ("welcome", "view_update")
    assert _seen(welcome) == ("Tytalus Primus", before)
    assert _seen(update) == ("Secundus", after)


@pytest.mark.parametrize("ended", [False, True], ids=["role changed", "revoked"])
async def test_a_view_read_for_a_seats_old_standing_is_never_sent(
    host: RemoteHost,
    writer: SingleWriter,
    path: Path,
    identity: HostIdentity,
    gate: Gate,
    monkeypatch: pytest.MonkeyPatch,
    ended: bool,
) -> None:
    sg, _, _, welcome = await seat_player(host, identity.pin, "sg", "storyguide")
    assert welcome["view"]["records"][0]["fields"]["secrets"]
    monkeypatch.setattr(hosting, "seat_view", gate.wrap(hosting.seat_view))
    gate.shut()
    _rename(writer, path, "Tytalus Primus")
    await gate.arrived()

    if ended:
        host.revoke_seat("sg")
    else:
        host.set_role("sg", "player")
    gate.open()

    message = await recv_json(sg)
    if ended:
        assert message["code"] == "revoked"
        with pytest.raises(ChannelClosed):
            await sg.receive()
    else:
        assert (message["type"], message["role"]) == ("view_update", "player")
        assert _seen(message)[0] == "Tytalus Primus" and "Hidden." not in str(message)


@pytest.mark.parametrize("there", [True, False], ids=["a Picture", "none"])
async def test_a_picture_asked_for_in_an_old_role_isnt_answered(
    host: RemoteHost,
    identity: HostIdentity,
    gate: Gate,
    monkeypatch: pytest.MonkeyPatch,
    there: bool,
) -> None:
    """An answer for one and not the other would say which there is."""
    sg, _, _, welcome = await seat_player(host, identity.pin, "sg", "storyguide")
    (shown,) = welcome["view"]["pictures"]
    asked = {"type": "get_picture", "name": shown if there else "0" * 64}
    counter = property(gate.wrap(lambda saga: SagaReads.change_counter.fget(saga)))
    monkeypatch.setattr(SagaReader, "change_counter", counter)
    gate.shut()

    await send_json(sg, {**asked, "request_id": "old"})
    await gate.arrived()
    host.set_role("sg", "player")
    gate.open()
    await send_json(sg, {**asked, "request_id": "new"})

    told: list[str] = []
    while "new" not in told:
        told.append((await recv_json(sg)).get("request_id") or "")
    assert "old" not in told


async def test_a_question_waiting_as_another_computer_is_revoked_is_still_answered(
    host: RemoteHost,
    path: Path,
    identity: HostIdentity,
    gate: Gate,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The seat is admitted afresh for the computers it has left."""
    await seat_player(host, identity.pin, "ana")
    with SeatAuthReader.open(path) as auth:
        (lost,) = auth.saved_seats().devices
    ana, _ = await connect(host, identity.pin)
    await (await join(host, identity.pin, "ana", ana)).sign_in(ana)
    monkeypatch.setattr(hosting, "build_finish", gate.wrap(hosting.build_finish))
    gate.shut()

    asked = {"type": "creation_checklist", **OF_ANAS}
    await send_json(ana, {**asked, "request_id": "waiting"})
    await gate.arrived()
    host.revoke_computer(lost.id)
    gate.open()

    assert (await recv_answer(ana))["type"] == "creation_checks"


async def test_a_command_the_audit_log_cant_hold_ends_the_connection_unanswered(
    host: RemoteHost, identity: HostIdentity, tmp_path: Path
) -> None:
    ana, _, _, _ = await seat_player(host, identity.pin, "ana")
    audit = tmp_path / "audit.jsonl"
    audit.unlink()
    audit.mkdir()

    await send_json(ana, {"type": "finish_creation", **OF_ANAS, "request_id": "f1"})

    sent: list[str] = []
    with pytest.raises(ChannelClosed):
        while True:
            sent.append((await asyncio.wait_for(recv_json(ana), 2))["type"])
    assert set(sent) <= {"view_update"}


def test_a_host_that_cant_start_says_why_even_if_the_saga_wont_close(
    writer: SingleWriter,
    path: Path,
    identity: HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Broken:
        @property
        def saga_id(self) -> str:
            raise OSError("The saga can't be read.")

        def close(self) -> None:
            raise OSError("The saga can't be closed.")

    monkeypatch.setattr(SagaReader, "open", lambda _: Broken())

    with pytest.raises(OSError, match="can't be read"):
        RemoteHost(writer=writer, saga_path=path, identity=identity)
