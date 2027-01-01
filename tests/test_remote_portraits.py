"""A portrait sent from a Remote seat: a head that says whose it is and how
large, then its pieces in order, kept only once the whole of it is here."""

from __future__ import annotations

import asyncio
import base64
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import writer_on
from joined_kit import ADDRESS, Line, enroll
from seat_kit import (
    PASSCODE,
    connect,
    edit_ana,
    identity_fixture,  # noqa: F401
    join,
    join_and_sign_in,
    recv_answer,
    recv_json,
    saga_path_fixture,  # noqa: F401
    send_json,
)

from armarius.commands import SingleWriter
from armarius.records import Character
from armarius.remote import identity as ident
from armarius.remote.client import DeviceVault, HostUnreachableError, SeatClient
from armarius.remote.host import RemoteHost
from armarius.remote.identity import MemoryStore
from armarius.remote.limits import Limits
from armarius.remote.page_asks import Made, TurnedDown
from armarius.remote.picture_up import FreshCopy
from armarius.remote.protocol import PIECE, PIECES_AT_ONCE
from armarius.remote.secure import ChannelError, SecureChannel
from armarius.store import SagaReader, SagaStore
from armarius.store.pictures import KINDS, folder_of

#: One of several pieces, and another whose last piece is a whole one.
LARGE = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 120
EVEN = b"\xff\xd8\xff" + b"\x07" * (2 * PIECE - 3)
SMALL = b"\xff\xd8\xff" + b"small"
TORN = b"\xff\xd8\xff" + b"torn"
GROWS = b"\xff\xd8\xff" + b"grows"
BREAKS = b"\xff\xd8\xff" + b"breaks"


def _copy(data: bytes, kind: str) -> bytes:
    """Stands in for the desktop's, which draws the picture."""
    assert kind == ("png" if data.startswith(b"\x89PNG") else "jpg")
    if data == TORN:
        raise ValueError("The picture is damaged or unreadable.")
    if data == BREAKS:
        raise TypeError("Not a picture.")
    return data + bytes(KINDS["portraits"].cap) if data == GROWS else data


@pytest.fixture
def writer(saga_path: Path) -> Iterator[SingleWriter]:
    with SagaStore.open(saga_path) as saga, saga.write() as tx:
        tx.put(Character(id="ch-bo", name="Bo's", owner="bo"))
        tx.put(Character(id="ch-spy", name="Spy", known=False))
    with writer_on(saga_path) as single:
        yield single


@pytest.fixture
def host(
    writer: SingleWriter,
    saga_path: Path,
    identity: ident.HostIdentity,
    request: pytest.FixtureRequest,
) -> Iterator[RemoteHost]:
    limits = replace(Limits(), **getattr(request, "param", {}))
    remote = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=identity,
        limits=limits,
        fresh_copy=_copy,
    )
    yield remote
    remote.stop()


@contextmanager
def closing_host(
    writer: SingleWriter,
    saga_path: Path,
    identity: ident.HostIdentity,
    fresh_copy: FreshCopy,
) -> Iterator[RemoteHost]:
    remote = RemoteHost(
        writer=writer, saga_path=saga_path, identity=identity, fresh_copy=fresh_copy
    )
    try:
        yield remote
    finally:
        remote.stop()


def _head(picture: bytes, name: str = "up", **more: Any) -> dict[str, Any]:
    return {
        "type": "set_portrait",
        "request_id": name,
        "character_id": "ch-ana",
        "read": {"ch-ana": 1},
        "size": len(picture),
        "piece": base64.b64encode(picture[:PIECE]).decode(),
        "as_role": "player",
        **more,
    }


def _part(picture: bytes, at: int, name: str = "up", **more: Any) -> dict[str, Any]:
    return {
        "type": "portrait_part",
        "request_id": f"{name}-{at}",
        "upload": name,
        "at": at,
        "piece": base64.b64encode(picture[at : at + PIECE]).decode(),
        "as_role": "player",
        **more,
    }


async def _ask(channel: SecureChannel, message: dict[str, Any]) -> dict[str, Any]:
    await send_json(channel, message)
    answer = await recv_answer(channel)
    assert answer.get("request_id") in (message["request_id"], None), answer
    return answer


async def _told(channel: SecureChannel, role: str) -> None:
    """Wait until the seat is told that its role is `role`."""
    while (await recv_json(channel)).get("role") != role:
        pass


async def _send(
    channel: SecureChannel, picture: bytes, name: str = "up", **more: Any
) -> dict[str, Any]:
    """The host's answer to the last piece of `picture`."""
    answer = await _ask(channel, _head(picture, name, **more))
    for at in range(PIECE, len(picture), PIECE):
        assert answer["type"] == "portrait_wanted", answer
        answer = await _ask(channel, _part(picture, at, name))
    return answer


def _shown(path: Path, who: str = "ch-ana") -> tuple[bytes | None, int]:
    """Who's portrait as the saga keeps it, and their version."""
    with SagaReader.open(path) as saga:
        held = saga.get(Character, who)
        name = held.record.portrait
        return saga.picture(name) if name else None, held.version


def _counter(path: Path) -> int:
    with SagaReader.open(path) as saga:
        return saga.change_counter


def _files(path: Path) -> int:
    return len(list(folder_of(path).rglob("*.*")))


async def test_a_portrait_sent_in_pieces_is_kept_replaced_and_removed(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    for name, picture in (("a", LARGE), ("b", EVEN), ("c", SMALL), ("d", LARGE)):
        _, version = _shown(saga_path)
        done = await _send(channel, picture, name, read={"ch-ana": version})
        assert done["status"] == "applied", done
        assert _shown(saga_path)[0] == picture
    assert _files(saga_path) == 3, "one sent again is kept once"
    _, version = _shown(saga_path)
    done = await _ask(channel, _head(b"", "e", read={"ch-ana": version}))
    assert done["status"] == "applied" and _shown(saga_path)[0] is None
    pipe.close_peer()


async def test_what_may_not_be_sent_is_refused_before_any_more_of_it_is_taken(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    said: dict[str, str] = {}
    for who in ("ch-bo", "ch-spy", "ch-nobody"):
        head = _head(LARGE, who, character_id=who, read={who: 1})
        refused = await _ask(channel, head)
        assert refused["status"] == "refused", refused
        said[who] = refused["words"]
    assert said["ch-spy"] == said["ch-nobody"], "a hidden one reads as absent"
    # It reads Ana's alone, so that whoever runs Ana's may read its Diary line.
    for read in ({}, {"ch-ana": 1, "ch-bo": 1}):
        assert (await _ask(channel, _head(LARGE, read=read)))["code"] == "malformed"
    cap = KINDS["portraits"].cap
    for sent, why in (
        (_head(LARGE, "big", size=cap + 1), "larger than 5 MB"),
        (_head(b"GIF89a" * 9000, "gif"), "PNG, JPEG or WebP"),
        (_head(b"RIFF\0\0\0\0WEBP" * 2000, "webp"), "only a PNG or JPEG"),
        (_head(TORN, "torn"), "damaged or unreadable"),
        (_head(GROWS, "grows"), "copy the host made of that picture is larger"),
        (_head(BREAKS, "breaks"), "couldn't copy that picture"),
    ):
        refused = await _ask(channel, sent)
        assert refused["status"] == "refused" and why in refused["words"]
        late = await _ask(channel, _part(LARGE, PIECE, sent["request_id"]))
        assert late["status"] == "refused"
    assert _shown(saga_path) == (None, 1) and _files(saga_path) == 0
    assert (await _send(channel, LARGE))["status"] == "applied"
    pipe.close_peer()


@pytest.mark.parametrize(
    "wrong",
    [
        {"at": 2 * PIECE},
        {"at": 0},
        {"at": -1},
        {"piece": base64.b64encode(b"short").decode()},
        {"piece": "not base64!"},
    ],
)
async def test_a_piece_out_of_place_ends_its_upload(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    wrong: dict[str, Any],
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    assert (await _ask(channel, _head(LARGE)))["type"] == "portrait_wanted"
    refused = await _ask(channel, {**_part(LARGE, PIECE), **wrong})
    assert (refused["type"], refused["code"]) == ("error", "malformed")
    late = await _ask(channel, _part(LARGE, PIECE))
    assert late["status"] == "refused"
    assert _shown(saga_path) == (None, 1) and _files(saga_path) == 0
    pipe.close_peer()


async def test_an_upload_ends_with_the_role_the_record_or_the_line_it_began_with(
    host: RemoteHost,
    identity: ident.HostIdentity,
    writer: SingleWriter,
    saga_path: Path,
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    assert (await _ask(channel, _head(LARGE, "a")))["type"] == "portrait_wanted"
    host.set_role("ana", "storyguide")
    refused = await _ask(channel, _part(LARGE, PIECE, "a"))
    assert refused["reason"] == "stale"
    host.set_role("ana", "player")
    late = await _ask(channel, _part(LARGE, PIECE, "a"))
    assert late["status"] == "refused"

    # Nor once the seat has been told of its new role, in either.
    assert (await _ask(channel, _head(LARGE, "r")))["type"] == "portrait_wanted"
    for role in ("storyguide", "player"):
        host.set_role("ana", role)
        await _told(channel, role)
        late = await _ask(channel, _part(LARGE, PIECE, "r", as_role=role))
        assert late["status"] == "refused"

    # Nor after a role given and taken back before the seat is told of either.
    assert (await _ask(channel, _head(LARGE, "f")))["type"] == "portrait_wanted"
    host.set_role("ana", "storyguide")
    host.set_role("ana", "player")
    late = await _ask(channel, _part(LARGE, PIECE, "f"))
    assert late["status"] == "refused"

    # A new one takes the place of the last, whose pieces leave it alone.
    assert (await _ask(channel, _head(LARGE, "a")))["type"] == "portrait_wanted"
    assert (await _ask(channel, _head(LARGE, "b")))["type"] == "portrait_wanted"
    assert (await _ask(channel, _part(LARGE, PIECE, "a")))["status"] == "refused"
    for at in range(PIECE, len(LARGE), PIECE):
        done = await _ask(channel, _part(LARGE, at, "b"))
    assert done["status"] == "applied"
    _, version = _shown(saga_path)
    done = await _ask(channel, _head(b"", "none", read={"ch-ana": version}))
    assert done["status"] == "applied"
    read = {"ch-ana": _shown(saga_path)[1]}
    wanted = await _ask(channel, _head(EVEN, "b", read=read))
    assert wanted["type"] == "portrait_wanted"
    edit_ana(writer, saga_path, concept="Changed meanwhile")
    before = _counter(saga_path)
    refused = await _ask(channel, _part(EVEN, PIECE, "b"))
    assert refused["reason"] == "stale" and _counter(saga_path) == before
    assert _files(saga_path) == 1

    # The rest of one can't follow on another connection.
    read = {"ch-ana": _shown(saga_path)[1]}
    opened = await _ask(channel, _head(LARGE, "c", read=read))
    assert opened["type"] == "portrait_wanted"
    pipe.close_peer()
    again, pipe = await connect(host, identity.pin)
    computer = await join(host, identity.pin, "ana", again)
    assert (await computer.sign_in(again))["type"] == "welcome"
    assert (await _ask(again, _part(LARGE, PIECE, "c")))["status"] == "refused"

    opened = await _ask(again, _head(LARGE, "d", read=read))
    assert opened["type"] == "portrait_wanted"
    host.revoke_seat("ana")
    assert (await recv_answer(again))["code"] == "revoked"
    assert _shown(saga_path)[0] is None and _files(saga_path) == 1
    pipe.close_peer()


async def test_a_picture_being_copied_goes_with_its_role_or_its_seat(
    writer: SingleWriter, saga_path: Path, identity: ident.HostIdentity
) -> None:
    began, go = threading.Event(), threading.Event()
    opened: list[bytes] = []

    def held(data: bytes, _: str) -> bytes:
        opened.append(data)
        began.set()
        assert go.wait(5)
        return data

    with closing_host(writer, saga_path, identity, held) as host:
        channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
        await send_json(channel, _head(SMALL, "a"))
        assert await asyncio.to_thread(began.wait, 5)
        # Its connection goes on meanwhile.
        shown = await _ask(channel, {"type": "get_view", "request_id": "v"})
        assert shown["type"] == "view"
        host.set_role("ana", "storyguide")
        await _told(channel, "storyguide")
        go.set()
        refused = await recv_answer(channel)
        assert (refused["request_id"], refused["reason"]) == ("a", "stale")

        host.set_role("ana", "player")
        await _told(channel, "player")
        began.clear()
        go.clear()
        await send_json(channel, _head(SMALL, "b"))
        assert await asyncio.to_thread(began.wait, 5)
        await send_json(channel, _head(SMALL + b"waits", "c"))
        await _ask(channel, {"type": "get_view", "request_id": "w"})
        host.revoke_seat("ana")
        assert (await recv_answer(channel))["code"] == "revoked"
        with pytest.raises(ChannelError):
            await recv_json(channel)
        # Once the host has let another in, it has done with the closed one.
        _, other = await connect(host, identity.pin, peer="10.0.0.9")
        go.set()
        other.close_peer()
        pipe.close_peer()
    assert opened == [SMALL, SMALL], "one that waits is never opened"
    assert _shown(saga_path) == (None, 1) and _files(saga_path) == 0


async def test_a_copied_picture_keeps_its_place_and_leaves_a_newer_one_alone(
    host: RemoteHost,
    identity: ident.HostIdentity,
    writer: SingleWriter,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    counted: list[int] = []
    submit, audit = writer.submit, host._audit_off_loop
    began, go = threading.Event(), asyncio.Event()

    def counting(*asked: Any, **more: Any) -> Any:
        counted.extend(each.in_flight for each in host._sessions)
        return submit(*asked, **more)

    async def held(event: str, *asked: Any, **more: Any) -> None:
        began.set()
        await go.wait()
        await audit(event, *asked, **more)

    monkeypatch.setattr(writer, "submit", counting)
    assert (await _ask(channel, _head(SMALL, "s")))["status"] == "applied"
    assert counted == [1], "it is unanswered until the writer's answer is sent"

    # One refused in a role since changed doesn't end another begun in the new one.
    read = {"ch-ana": _shown(saga_path)[1]}
    monkeypatch.setattr(host, "_audit_off_loop", held)
    await send_json(channel, _head(TORN, "a", read=read))
    assert await asyncio.to_thread(began.wait, 5)
    host.set_role("ana", "storyguide")
    await _told(channel, "storyguide")
    head = _head(EVEN, "b", read=read, as_role="storyguide")
    assert (await _ask(channel, head))["type"] == "portrait_wanted"
    host.loop.call_soon_threadsafe(go.set)
    refused = await recv_answer(channel)
    assert (refused["request_id"], refused["reason"]) == ("a", "stale")
    wanted = await _ask(channel, _part(EVEN, PIECE, "b", as_role="storyguide"))
    assert wanted["status"] == "applied", wanted

    # A refusal that can't be entered ends the connection unanswered.
    read = {"ch-ana": _shown(saga_path)[1]}
    monkeypatch.setattr(host, "_audit_path", saga_path.parent)
    await send_json(channel, _head(TORN, "c", read=read, as_role="storyguide"))
    with pytest.raises(ChannelError):
        await recv_answer(channel)
    pipe.close_peer()


async def test_a_seat_closed_as_its_portrait_is_checked_is_told_only_that(
    host: RemoteHost,
    identity: ident.HostIdentity,
    writer: SingleWriter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    check = writer.would_refuse

    def closed_meanwhile(*asked: Any, **more: Any) -> Any:
        host.registry.revoke("ana")
        return check(*asked, **more)

    monkeypatch.setattr(writer, "would_refuse", closed_meanwhile)
    await send_json(channel, _head(LARGE))
    # The next message is answered after the portrait.
    await send_json(channel, _part(LARGE, PIECE))
    assert (await recv_answer(channel))["code"] == "revoked"
    pipe.close_peer()


@pytest.mark.parametrize(
    "host",
    [{"messages_per_window": 6, "reads_per_window": 8, "max_pictures_sent": 145_000}],
    indirect=True,
)
async def test_pieces_are_outside_the_pace_and_all_a_seat_sends_is_bounded(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    # Those on their way when it is given up are free, and its size still counts.
    long = LARGE + b"\x01" * 60_000
    assert len(range(PIECE, len(long), PIECE)) > 6
    assert (await _ask(channel, _head(long[:30_000], "a")))["type"] == "portrait_wanted"
    host.set_role("ana", "storyguide")
    await _told(channel, "storyguide")
    for _ in range(PIECES_AT_ONCE):
        late = await _ask(channel, _part(LARGE, PIECE, "a"))
        assert late["status"] == "refused"
    host.set_role("ana", "player")
    await _told(channel, "player")
    assert (await _send(channel, long))["status"] == "applied"
    # A player can't have more taken by signing in again.
    pipe.close_peer()
    again, pipe = await connect(host, identity.pin, peer="10.0.0.9")
    computer = await join(host, identity.pin, "ana", again)
    assert (await computer.sign_in(again))["type"] == "welcome"
    read = {"ch-ana": _shown(saga_path)[1]}
    refused = await _ask(again, _head(LARGE, read=read))
    assert refused["status"] == "refused" and "as many pictures" in refused["words"]
    assert _files(saga_path) == 1
    # Nor does a piece of nothing get past the pace while one is on its way.
    opened = await _ask(again, _head(EVEN, "b", read=read))
    assert opened["type"] == "portrait_wanted"
    for _ in range(8):
        await send_json(again, _part(LARGE, PIECE, "none"))
    while (answer := await recv_answer(again))["type"] != "error":
        assert answer["status"] == "refused"
    assert answer["code"] == "rate_limited"
    pipe.close_peer()


def test_the_client_sends_a_portrait_and_says_whether_a_lost_one_may_be_kept(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    host.add_player("ana", "player", PASSCODE)
    vault, line = DeviceVault(MemoryStore()), Line(host)
    saga_id = enroll(host, identity, vault)

    with SeatClient(vault=vault, opener=line.open, backoff_base=60) as client:
        client.sign_in(ADDRESS, identity.pin, saga_id, PASSCODE)
        sent = client.send_portrait("ch-ana", 1, LARGE)
        assert sent.result(5) == Made()
        kept, version = _shown(saga_path)
        assert kept == LARGE
        stale = client.send_portrait("ch-ana", 1, EVEN).result(5)
        assert isinstance(stale, TurnedDown) and stale.reason == "stale"
        assert client.send_portrait("ch-ana", version, None).result(5) == Made()
        kept, version = _shown(saga_path)
        assert kept is None

        # Lost before its last piece was sent, it can't have been kept.
        line.lose_next_answer()
        with pytest.raises(HostUnreachableError) as lost:
            client.send_portrait("ch-ana", version, LARGE).result(5)
        assert not lost.value.after_send and _shown(saga_path) == (None, version)

    line.mend()
    with SeatClient(vault=vault, opener=line.open, backoff_base=60) as client:
        client.sign_in(ADDRESS, identity.pin, saga_id, PASSCODE)
        # One of a single piece is sent whole with its head.
        line.lose_next_answer()
        with pytest.raises(HostUnreachableError) as lost:
            client.send_portrait("ch-ana", version, SMALL).result(5)
        assert lost.value.after_send
