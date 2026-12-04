"""Read-only records over a real connection: a signed-in seat reads its
view of the saga and the pictures it names, and nothing else; a hostile
host's replies end the conversation, never the app."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import zlib
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from test_seat_view import LEAKS, hidden_saga

from ars_magica_manager import atlas, picture_files, players, storage
from ars_magica_manager.models import Saga
from ars_magica_manager.remote import audit, protocol
from ars_magica_manager.remote import identity as ident
from ars_magica_manager.remote.audit import AuditLog, audit_path
from ars_magica_manager.remote.client import (
    RemoteClient,
    UnreadableReply,
    VersionMismatch,
    _unpacked,
    new_device_secret,
)
from ars_magica_manager.remote.host import PATH, RemoteHost
from ars_magica_manager.remote.invites import InviteBook, book_path
from ars_magica_manager.remote.passcodes import RemotePasscodes, passcodes_path
from ars_magica_manager.remote.plan import identity_name
from ars_magica_manager.remote.protocol import (
    MessageSpec,
    Registry,
    Reply,
    Session,
    member_registry,
)
from ars_magica_manager.remote.records import (
    MAX_SNAPSHOT,
    MEMBER_MESSAGE,
    PART_BYTES,
    PICTURES_PER_MINUTE,
    SeatSnapshots,
    in_parts,
    picture_from_disk,
    records_specs,
)
from ars_magica_manager.remote.serve import build
from ars_magica_manager.remote.vault import DeviceVault

PASSCODE = "a long enough passcode"


class Hosted:
    """A saga on disk, hosted by the real listener, with Anna's device
    approved and signed in."""

    def __init__(self, saga: Saga) -> None:
        self.saga = saga
        anna = players.find(saga, "Anna")
        assert anna is not None
        self.anna = anna
        storage.save_saga(saga)
        RemotePasscodes(passcodes_path(saga.name)).note(anna, PASSCODE)
        self.store = ident.MemoryStore()
        self.host, self.devices = build(saga.id, store=self.store)
        self.pin = ident.load_or_create(self.store, identity_name(saga.id)).pin
        self.book = InviteBook(book_path(saga.name))
        self.vault = DeviceVault(ident.MemoryStore())
        self.port = 0

    async def client(self) -> RemoteClient:
        return await RemoteClient.connect(f"ws://127.0.0.1:{self.port}{PATH}", self.pin)

    async def signed_in(self) -> RemoteClient:
        secret = new_device_secret()
        async with await self.client() as client:
            await client.redeem(
                self.book.issue(self.anna.id), "laptop", secret, self.vault
            )
            self.book.approve(self.book.pending()[0].id)
            await client.request_status(secret, self.vault)
        client = await self.client()
        await client.sign_in(PASSCODE, self.vault)
        return client


@pytest_asyncio.fixture
async def hosted() -> AsyncIterator[Hosted]:
    saga = hidden_saga()
    hosted = Hosted(saga)
    hosted.port = await hosted.host.start()
    yield hosted
    await hosted.host.stop()


async def test_a_seat_reads_its_view_and_nothing_hidden(hosted: Hosted) -> None:
    client = await hosted.signed_in()
    try:
        assert await client.hello()
        revision, saga = await client.read_saga()
    finally:
        await client.close()
    assert saga is not None and saga.id == hosted.saga.id
    assert {c.name for c in saga.covenants} >= {"Keep"}
    text = str(saga)
    assert not [where for where, word in LEAKS.items() if word in text]
    assert all(not p.passcode_hash for p in saga.players)
    assert len(revision) == 64


async def test_unchanged_is_said_in_a_line_and_only_visible_changes_count(
    hosted: Hosted,
) -> None:
    client = await hosted.signed_in()
    try:
        revision, _ = await client.read_saga()
        again, saga = await client.read_saga(revision)
        assert (again, saga) == (revision, None)
        # A change the players can't see: no new revision.
        hosted.saga.covenants[0].secrets[0].text = "LEAK-SECRET, rewritten"
        storage.save_saga(hosted.saga)
        _bump_mtime(hosted.saga)
        assert (await client.read_saga(revision))[1] is None
        # One they can: a new revision, and the saga with it.
        hosted.saga.covenants[0].name = "Keep Renamed"
        storage.save_saga(hosted.saga)
        _bump_mtime(hosted.saga)
        fresh, saga = await client.read_saga(revision)
        assert fresh != revision and saga is not None
        assert saga.covenants[0].name == "Keep Renamed"
    finally:
        await client.close()


def _bump_mtime(saga: Saga) -> None:
    """A save inside one clock tick keeps its time: move it on, as time does."""
    path = storage.saga_path(saga.id)
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))


async def test_a_read_is_logged_once_per_sign_in(hosted: Hosted) -> None:
    client = await hosted.signed_in()
    try:
        await client.read_saga()
        await client.read_saga()
    finally:
        await client.close()
    log = AuditLog(audit_path(hosted.saga.name))
    assert [e.event for e in log.entries()].count(audit.RECORDS_READ) == 1


async def test_only_a_picture_the_saga_names_is_sent(hosted: Hosted) -> None:
    portrait = bytes(range(256)) * 400  # 100 KB: three parts
    storage.portraits_dir().mkdir(parents=True, exist_ok=True)
    (storage.portraits_dir() / "anna.png").write_bytes(portrait)
    (storage.portraits_dir() / "secret.png").write_bytes(b"not named")
    hosted.saga.characters[0].portrait = "anna.png"
    storage.save_saga(hosted.saga)
    _bump_mtime(hosted.saga)
    client = await hosted.signed_in()
    try:
        assert await client.picture("portraits", "anna.png") == portrait
        assert await client.picture("portraits", "secret.png") is None
        assert await client.picture("portraits", "../sagas/host_saga.json") is None
        assert await client.picture("sagas", "anna.png") is None
    finally:
        await client.close()


async def test_each_kind_of_picture_is_sent_up_to_its_own_limit(
    hosted: Hosted,
) -> None:
    """A hand-drawn map is often far larger than a portrait: a 16 MB map
    reaches the seat, while a map or portrait over its kind's limit is
    refused (STORY-2339)."""
    maps_cap = picture_files.KINDS["maps"].cap
    portraits_cap = picture_files.KINDS["portraits"].cap
    rhine = bytes(range(256)) * (16 * 4096)  # 16 MB
    storage.maps_dir().mkdir(parents=True, exist_ok=True)
    storage.portraits_dir().mkdir(parents=True, exist_ok=True)
    (storage.maps_dir() / "rhine.png").write_bytes(rhine)
    (storage.maps_dir() / "huge.png").write_bytes(b"\0" * (maps_cap + 1))
    (storage.portraits_dir() / "anna.png").write_bytes(b"\0" * (portraits_cap + 1))
    atlas.add_map(hosted.saga, "Rhine", None, picture="rhine.png")
    atlas.add_map(hosted.saga, "Huge", None, picture="huge.png")
    hosted.saga.characters[0].portrait = "anna.png"
    storage.save_saga(hosted.saga)
    _bump_mtime(hosted.saga)
    client = await hosted.signed_in()
    try:
        assert await client.picture("maps", "rhine.png") == rhine
        assert await client.picture("maps", "huge.png") is None
        assert await client.picture("portraits", "anna.png") is None
    finally:
        await client.close()


def _named_portrait(hosted: Hosted) -> bytes:
    """Anna's character's portrait, on the host's disk and named in the saga."""
    portrait = b"anna's portrait"
    storage.portraits_dir().mkdir(parents=True, exist_ok=True)
    (storage.portraits_dir() / "anna.png").write_bytes(portrait)
    hosted.saga.characters[0].portrait = "anna.png"
    storage.save_saga(hosted.saga)
    _bump_mtime(hosted.saga)
    return portrait


async def test_pictures_past_the_seats_limit_are_answered_with_a_wait(
    hosted: Hosted,
) -> None:
    """A seat may ask for a full sheet of portraits and a map in a minute;
    past that it is told to wait, not refused as if the host hadn't the
    picture (STORY-2822)."""
    portrait = _named_portrait(hosted)
    client = await hosted.signed_in()
    try:
        for _ in range(PICTURES_PER_MINUTE):
            assert await client.picture("portraits", "anna.png") == portrait
        with pytest.raises(picture_files.PictureWait) as wait:
            await client.picture("portraits", "anna.png")
    finally:
        await client.close()
    assert wait.value.why == "Too many pictures: wait a minute."


def test_a_picture_waited_for_arrives_once_the_minute_is_up(hosted: Hosted) -> None:
    portrait = _named_portrait(hosted)
    now = [0.0]
    registry = Registry(MEMBER_MESSAGE)
    for spec in records_specs(
        SeatSnapshots(hosted.saga.id), picture_from_disk, clock=lambda: now[0]
    ):
        registry.register(spec)
    session = Session(label="c1", player_id=hosted.anna.id, device_id="laptop")
    raw = json.dumps(
        {"type": "picture", "body": {"folder": "portraits", "name": "anna.png"}}
    ).encode()
    for _ in range(PICTURES_PER_MINUTE):
        assert registry.handle(session, raw)[0].type == "picture"
    reply, acceptable = registry.handle(session, raw)
    # Not a strike: the seat did nothing wrong.
    assert (reply.type, reply.body, acceptable) == (
        "picture_refused",
        {"why": "Too many pictures: wait a minute."},
        True,
    )
    now[0] = 60.0
    reply, _ = registry.handle(session, raw)
    assert reply.type == "picture"
    assert b"".join(_part_bytes(part) for part in reply.then) == portrait


def _part_bytes(part: Reply) -> bytes:
    return base64.b64decode(str(part.body["data"]))


def test_a_picture_is_never_looked_up_by_a_path() -> None:
    for name in ("../x.png", "..\\x.png", "/etc/passwd", "a/b.png", "..", ""):
        assert picture_from_disk("portraits", name) is None


async def test_another_major_version_is_refused_by_name(
    hosted: Hosted, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(protocol, "__version__", "9.0.0")
    client = await hosted.client()
    try:
        with pytest.raises(VersionMismatch, match="update this app"):
            await client.hello()
    finally:
        await client.close()


# -- a hostile host ------------------------------------------------------------------


def test_a_snapshot_that_unpacks_too_large_is_refused() -> None:
    bomb = zlib.compress(b"\0" * (MAX_SNAPSHOT + 1), 9)
    assert len(bomb) < PART_BYTES * 2  # tiny on the wire
    with pytest.raises(UnreadableReply):
        _unpacked(bomb)


def _liar(reply: Reply) -> RemoteHost:
    """A host whose `snapshot` always answers `reply`, signed in or not."""
    registry = member_registry(16 * 1024)
    registry.register(
        MessageSpec("snapshot", {}, lambda session, body: reply, protocol.CHEAP)
    )
    return RemoteHost(
        ident.build(ident.ec.generate_private_key(ident.ec.SECP256R1())),
        registry,
        members=registry,
    )


@pytest.mark.parametrize(
    "lie",
    [
        "wrong hash",
        "too few parts",
        "oversized",
        "not a saga",
        "wrong revision",
    ],
)
async def test_a_lying_host_ends_the_conversation(lie: str) -> None:
    good = b'{"id": "s", "name": "S"}'
    packed = zlib.compress(good)
    revision = hashlib.sha256(good).hexdigest()
    reply = in_parts("snapshot", packed, {"revision": revision})
    if lie == "wrong hash":
        reply = Reply(reply.type, {**reply.body, "sha256": "0" * 64}, reply.then)
    elif lie == "too few parts":
        reply = Reply(reply.type, {**reply.body, "parts": 2}, reply.then)
    elif lie == "oversized":
        reply = Reply(reply.type, {**reply.body, "size": MAX_SNAPSHOT + 1}, reply.then)
    elif lie == "not a saga":
        notsaga = zlib.compress(b"[1, 2, 3]")
        reply = in_parts(
            "snapshot", notsaga, {"revision": hashlib.sha256(b"[1, 2, 3]").hexdigest()}
        )
    elif lie == "wrong revision":
        reply = in_parts("snapshot", packed, {"revision": "1" * 64})
    host = _liar(reply)
    port = await host.start()
    try:
        client = await RemoteClient.connect(
            f"ws://127.0.0.1:{port}{PATH}", host_pin(host)
        )
        try:
            with pytest.raises(UnreadableReply):
                await client.read_saga()
        finally:
            await client.close()
    finally:
        await host.stop()


def host_pin(host: RemoteHost) -> str:
    return host._identity.pin  # the test's own host
