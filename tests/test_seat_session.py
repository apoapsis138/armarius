"""A Player's Remote seat end to end, as the desktop drives it: the session
on its own thread (seat_session.py) and the saga store over it
(saga_store.py), against a real listener. Each blocking call runs in a
worker thread here, so the listener (on the test's loop) can answer it."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
import pytest_asyncio
from test_atlas import _png
from test_remote_records import Hosted, _bump_mtime
from test_seat_view import LEAKS, hidden_saga

from ars_magica_manager import chronicle, picture_files, players, storage
from ars_magica_manager.models import Character
from ars_magica_manager.remote import identity as ident
from ars_magica_manager.remote import seat_session
from ars_magica_manager.remote.client import NOT_TAKEN, RemoteClient, UnreadableReply
from ars_magica_manager.remote.host import PATH
from ars_magica_manager.remote.protocol import Reply
from ars_magica_manager.remote.records import PICTURES_PER_MINUTE
from ars_magica_manager.remote.seat_session import (
    InviteRefused,
    SeatEnded,
    SeatSession,
)
from ars_magica_manager.remote.vault import DeviceVault
from ars_magica_manager.saga_store import RemoteStore

PASSCODE = "a long enough passcode"


async def _off(call: Callable[..., Any], *args: Any) -> Any:
    return await asyncio.to_thread(call, *args)


@pytest_asyncio.fixture
async def hosted() -> AsyncIterator[Hosted]:
    saga = hidden_saga()
    anna = players.find(saga, "Anna")
    assert anna is not None
    saga.characters[0].background.player_ids = [anna.id]
    saga.characters.append(Character(id="other", name="Bertrand", type="magus"))
    hosted = Hosted(saga)
    hosted.port = await hosted.host.start()
    yield hosted
    await hosted.host.stop()


async def _joined(hosted: Hosted) -> SeatSession:
    """The whole first join: connect, redeem, approval, sign in."""
    session = SeatSession(
        f"ws://127.0.0.1:{hosted.port}{PATH}",
        hosted.pin,
        DeviceVault(ident.MemoryStore()),
    )
    await _off(session.connect)
    secret, words = await _off(
        session.redeem, hosted.book.issue(hosted.anna.id), "Anna's laptop"
    )
    assert len(words.split()) == 3
    assert await _off(session.request_state, secret) == "pending"
    hosted.book.approve(hosted.book.pending()[0].id)
    assert await _off(session.request_state, secret) == "approved"
    assert session.has_credential()
    assert await _off(session.sign_in, PASSCODE) == "Anna"
    return session


async def test_join_read_change_and_see_it_on_the_host(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        store = RemoteStore(session)
        saga = await _off(store.load)
        # Anna plays the first magus, so their proxy's directions are hers.
        mine = {"leak-direction"}
        assert not [w for w in LEAKS.values() if w in str(saga) and w not in mine]
        saga.characters[0].name = "Leandro the Bold"
        # A save stamps who saved: never sent, so never refused.
        saga.saved_by = "Anna"
        saved = await _off(store.save, saga)
        assert saved.refused == [] and saved.overlaps == []
        assert (
            storage.load_saga(hosted.saga.id).characters[0].name == "Leandro the Bold"
        )
        # Someone else's character: refused, and listed.
        theirs = next(c for c in saga.characters if c.id == "other")
        theirs.name = "Not mine"
        saved = await _off(store.save, saga)
        # As the save guard names it (players.refused_names reads it).
        assert saved.refused == ["characters[other]"]
    finally:
        await _off(session.close)


async def test_another_copys_save_arrives_on_refresh(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        store = RemoteStore(session)
        saga = await _off(store.load)
        assert await _off(store.refresh, saga) is None
        host_saga = storage.load_saga(hosted.saga.id)
        host_saga.characters[0].name = "Renamed by the storyguide"
        storage.save_saga(host_saga)
        _later(hosted)
        fresh = await _off(store.refresh, saga)
        assert fresh is not None
        assert fresh.saga.characters[0].name == "Renamed by the storyguide"
        assert ("characters", hosted.saga.characters[0].id) in fresh.changed
    finally:
        await _off(session.close)


def _later(hosted: Hosted) -> None:
    _bump_mtime(hosted.saga)


async def test_a_dropped_connection_reconnects_without_the_passcode(
    hosted: Hosted,
) -> None:
    session = await _joined(hosted)
    try:
        await _off(session.close_connection)
        assert await _off(session.reconnect) == "Anna"
        revision, saga = await _off(session.read)
        assert saga is not None and revision
    finally:
        await _off(session.close)


async def test_a_revoked_seat_says_so_on_reconnect(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        await _off(session.close_connection)
        [device] = [d for d in hosted.devices.devices() if not d.ended]
        hosted.devices.revoke(device.id)
        with pytest.raises(SeatEnded):
            await _off(session.reconnect)
        # Never the game's connection: nothing is asked on one not signed in.
        assert session._client is None
    finally:
        await _off(session.close)


async def test_a_spent_invite_is_refused_by_name(hosted: Hosted) -> None:
    session = SeatSession(
        f"ws://127.0.0.1:{hosted.port}{PATH}",
        hosted.pin,
        DeviceVault(ident.MemoryStore()),
    )
    try:
        await _off(session.connect)
        with pytest.raises(InviteRefused):
            await _off(session.redeem, "AAAA-BBBB-CCCC-DDDD", "laptop")
    finally:
        await _off(session.close)


PORTRAIT = bytes(range(256)) * 400  # 100 KB: three parts


def _slow_pictures(monkeypatch: pytest.MonkeyPatch, seconds: float) -> None:
    """A slow tunnel: each picture's parts arrive `seconds` after its head
    (a snapshot's are as quick as ever)."""
    parts = RemoteClient._parts

    async def slow(client: RemoteClient, head: Reply, cap: int) -> bytes:
        if head.type == "picture":
            await asyncio.sleep(seconds)
        return await parts(client, head, cap)

    monkeypatch.setattr(RemoteClient, "_parts", slow)


def _portrait(hosted: Hosted) -> None:
    storage.portraits_dir().mkdir(parents=True, exist_ok=True)
    (storage.portraits_dir() / "anna.png").write_bytes(PORTRAIT)
    hosted.saga.characters[0].portrait = "anna.png"
    storage.save_saga(hosted.saga)
    _later(hosted)


async def test_a_picture_given_up_leaves_the_next_request_working(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fetch that runs out of time closes the connection, so the parts
    still on their way are never read as the next request's reply: that
    request finds the connection dropped and reconnects, as after any."""
    _portrait(hosted)
    session = await _joined(hosted)
    try:
        monkeypatch.setattr(seat_session, "PICTURE_WAIT", 0.2)
        _slow_pictures(monkeypatch, 1.0)
        with pytest.raises(TimeoutError):
            await _off(session.picture, "portraits", "anna.png")
        with pytest.raises(ConnectionError):
            await _off(session.read)
        assert await _off(session.reconnect) == "Anna"
        revision, saga = await _off(session.read)
        assert saga is not None and revision
    finally:
        await _off(session.close)


async def _snapshot_held(
    monkeypatch: pytest.MonkeyPatch, seconds: float
) -> asyncio.Event:
    """Hold each snapshot's parts `seconds` after its head is read; the
    event is set once a snapshot is so held."""
    parts = RemoteClient._parts
    reading = asyncio.Event()
    loop = asyncio.get_running_loop()

    async def slow_snapshot(client: RemoteClient, head: Reply, cap: int) -> bytes:
        if head.type == "snapshot":
            loop.call_soon_threadsafe(reading.set)
            await asyncio.sleep(seconds)
        return await parts(client, head, cap)

    monkeypatch.setattr(RemoteClient, "_parts", slow_snapshot)
    return reading


async def test_a_picture_fetched_during_a_snapshot_gets_its_own_reply(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pictures come in the background while the sync reads the saga: the
    picture gets its own reply, and the snapshot reads cleanly."""
    _portrait(hosted)
    session = await _joined(hosted)
    try:
        reading = await _snapshot_held(monkeypatch, 0.5)
        read = asyncio.ensure_future(_off(session.read))
        await asyncio.wait_for(reading.wait(), 5)
        assert await _off(session.picture, "portraits", "anna.png") == PORTRAIT
        revision, saga = await read
        assert saga is not None and revision
    finally:
        await _off(session.close)


async def test_a_picture_waits_its_turn_behind_a_slow_snapshot(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The picture's own wait starts once its turn comes: a sync slower
    than that wait doesn't make the picture give up."""
    _portrait(hosted)
    session = await _joined(hosted)
    try:
        monkeypatch.setattr(seat_session, "PICTURE_WAIT", 0.3)
        reading = await _snapshot_held(monkeypatch, 1.0)
        read = asyncio.ensure_future(_off(session.read))
        await asyncio.wait_for(reading.wait(), 5)
        assert await _off(session.picture, "portraits", "anna.png") == PORTRAIT
        revision, saga = await read
        assert saga is not None and revision
    finally:
        await _off(session.close)


async def test_a_snapshot_given_up_part_way_is_never_read_by_a_picture(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read out of time with its parts still coming closes the
    connection before the picture waiting behind it takes its turn."""
    _portrait(hosted)
    session = await _joined(hosted)
    try:
        monkeypatch.setattr(seat_session, "LONGEST_TURN", 0.3)
        await _snapshot_held(monkeypatch, 1.0)
        with pytest.raises(TimeoutError):
            await _off(session.read)
        assert session._client is None
        with pytest.raises(ConnectionError):
            await _off(session.picture, "portraits", "anna.png")
    finally:
        await _off(session.close)


async def test_a_picture_is_waited_for_in_proportion_to_its_size(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wait is a base plus time per megabyte the head announces: a
    picture slower than the base alone still arrives."""
    _portrait(hosted)
    session = await _joined(hosted)
    try:
        monkeypatch.setattr(seat_session, "PICTURE_WAIT", 0.2)
        # 100 KB at 20 s a megabyte: about two seconds more.
        monkeypatch.setattr(seat_session, "PICTURE_WAIT_PER_MB", 20.0)
        _slow_pictures(monkeypatch, 0.5)
        assert await _off(session.picture, "portraits", "anna.png") == PORTRAIT
    finally:
        await _off(session.close)


async def test_a_picture_given_up_leaves_a_newer_connection_open(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reconnect on another thread may open a new connection while a
    picture is fetched on the old one: the fetch given up closes only its
    own."""
    _portrait(hosted)
    session = await _joined(hosted)
    try:
        monkeypatch.setattr(seat_session, "PICTURE_WAIT", 0.2)
        parts = RemoteClient._parts
        old = session._client
        fresh = await _off(
            session._loop.run, RemoteClient.connect(session.url, session.pin)
        )

        async def reconnected(client: RemoteClient, head: Reply, cap: int) -> bytes:
            # As a reconnect does, while the parts are on their way.
            session._client = fresh
            await asyncio.sleep(1.0)
            return await parts(client, head, cap)

        monkeypatch.setattr(RemoteClient, "_parts", reconnected)
        with pytest.raises(TimeoutError):
            await _off(session.picture, "portraits", "anna.png")
        newer = session._client
        assert newer is not None and newer is not old
        assert old is not None
        await _off(session._loop.run, old.close())
    finally:
        await _off(session.close)


async def test_a_picture_past_the_limit_shows_none_and_keeps_the_connection(
    hosted: Hosted,
) -> None:
    """Told to wait, a sheet and a Handout alike show no picture for now;
    the reply was read whole, so the connection stays open."""
    _portrait(hosted)
    session = await _joined(hosted)
    try:
        client = session._client
        for _ in range(PICTURES_PER_MINUTE):
            await _off(session.picture, "portraits", "anna.png")
        table = session.table(chronicle.SeatChronicle())
        assert await _off(table.picture, "portraits", "anna.png") is None
        store = RemoteStore(session)
        assert await _off(store.picture, "portraits", "anna.png") is None
        assert session._client is client
    finally:
        await _off(session.close)


async def _fetched(store: RemoteStore, folder: str, name: str) -> bytes | None:
    """A picture as a page reads it, once the seat's fetch (in the
    background, the page drawn meanwhile with none) is over."""
    store.picture(folder, name)
    for _ in range(500):
        if not store.seat.pictures.coming(folder, name):
            break
        await asyncio.sleep(0.01)
    return store.picture(folder, name)


async def test_a_picture_the_host_hadnt_arrives_once_the_saga_names_it(
    hosted: Hosted,
) -> None:
    """A portrait added after the seat asked: the next snapshot names it,
    and the page that showed none shows it, without reconnecting."""
    session = await _joined(hosted)
    try:
        store = RemoteStore(session)
        await _off(store.load)
        assert await _fetched(store, "portraits", "anna.png") is None
        _portrait(hosted)
        await _off(store.load)
        assert await _fetched(store, "portraits", "anna.png") == PORTRAIT
    finally:
        await _off(session.close)


async def test_a_picture_asked_with_no_connection_closes_nothing(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = await _joined(hosted)
    try:
        await _off(session.close_connection)
        closed: list[bool] = []
        monkeypatch.setattr(session, "close_connection", lambda: closed.append(True))
        with pytest.raises(ConnectionError):
            await _off(session.picture, "portraits", "anna.png")
        assert closed == []
    finally:
        await _off(session.close)


def test_the_kept_key_goes_with_the_session() -> None:
    session = SeatSession(
        "ws://127.0.0.1:1/remote", "0" * 64, DeviceVault(ident.MemoryStore())
    )
    session._keys[b"salt"] = b"key"  # as a sign-in leaves it
    session.close()
    assert session._keys == {}


# -- a new map, sent up to the host --


def _storyguide(hosted: Hosted) -> None:
    hosted.anna.role = players.STORYGUIDE
    storage.save_saga(hosted.saga)
    _later(hosted)


async def test_a_storyguides_new_map_is_kept_by_the_host(hosted: Hosted) -> None:
    _storyguide(hosted)
    session = await _joined(hosted)
    try:
        store = RemoteStore(session)
        data = _png(8, 6)
        name = await _off(store.store_picture, picture_files.MAPS, "saga", data)
        assert (picture_files.KINDS[picture_files.MAPS].directory() / name).is_file()
        # Held at the seat as sent: the page never asks the host for it.
        assert await _off(store.picture, picture_files.MAPS, name) == data
    finally:
        await _off(session.close)


async def test_a_map_the_host_wont_take_says_why(hosted: Hosted) -> None:
    session = await _joined(hosted)
    try:
        with pytest.raises(picture_files.PictureNotKept) as refused:
            await _off(session.send_picture, picture_files.MAPS, "saga", _png(3, 3))
        assert refused.value.why == NOT_TAKEN
    finally:
        await _off(session.close)


async def test_a_map_that_cant_be_sent_in_time_says_so_and_reconnects(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    _storyguide(hosted)
    session = await _joined(hosted)
    try:
        monkeypatch.setattr(seat_session, "UPLOAD_WAIT", 0.0)
        monkeypatch.setattr(seat_session, "UPLOAD_WAIT_PER_MB", 0.0)
        with pytest.raises(picture_files.PictureNotKept, match="connection"):
            await _off(session.send_picture, picture_files.MAPS, "saga", _png(3, 3))
        assert await _off(session.reconnect) == "Anna"
    finally:
        await _off(session.close)


async def test_a_reply_the_seat_cant_read_says_the_host_didnt_take_it(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    _storyguide(hosted)
    session = await _joined(hosted)

    async def garbled(*_args: object) -> str:
        raise UnreadableReply

    try:
        monkeypatch.setattr(RemoteClient, "send_picture", garbled)
        with pytest.raises(picture_files.PictureNotKept) as refused:
            await _off(session.send_picture, picture_files.MAPS, "saga", _png(3, 3))
        assert refused.value.why == seat_session.HOST_DIDNT_TAKE
    finally:
        await _off(session.close)


def test_the_backstop_outlasts_the_largest_picture_ahead() -> None:
    largest = max(kind.cap for kind in picture_files.KINDS.values())
    assert seat_session.LONGEST_TURN >= seat_session.upload_wait(largest)


def test_a_larger_picture_is_waited_for_longer() -> None:
    assert seat_session.upload_wait(0) == seat_session.UPLOAD_WAIT
    assert seat_session.upload_wait(25 * picture_files.MB) == pytest.approx(
        seat_session.UPLOAD_WAIT + 25 * seat_session.UPLOAD_WAIT_PER_MB
    )
