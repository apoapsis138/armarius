"""Player-side Remote seat client at the Wire seam: threat-model refusals,
keychain credential storage, in-memory derived key, joined-saga settings,
host restart auto-reconnect, passcode management, and real WebSocket I/O."""

from __future__ import annotations

import asyncio
import base64
import json
import threading
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import MISSING, dataclass, fields
from pathlib import Path
from typing import Any

import pytest
from seat_kit import PASSCODE, LoopPipe, new_identity, only_request

from armarius.commands import SingleWriter
from armarius.paths import settings_file
from armarius.records import Character, Covenant, Record
from armarius.remote import identity as ident
from armarius.remote.client import (
    MAX_ASSEMBLED_BYTES,
    ChunkAssembler,
    ClientCallbacks,
    DeviceVault,
    HostKeyMismatchError,
    HostUnreachableError,
    InviteRefusedError,
    RefusalError,
    SeatClient,
    StoredCredential,
    UnreadableReply,
    decode_server_message,
    normalize_host_url,
    parse_remote_view,
)
from armarius.remote.host import RemoteHost
from armarius.remote.identity import MemoryStore, NoKeychainError
from armarius.remote.invites import encode_invite
from armarius.remote.limits import Limits
from armarius.remote.protocol import (
    BotchDiceMsg,
    ChecklistMsg,
    CheckMsg,
    ChunkMsg,
    LineMsg,
    ViewMsg,
    encode_server_message,
)
from armarius.remote.secure import (
    MAX_MESSAGE,
    ChannelClosed,
    ChannelError,
    SecureChannel,
    Wire,
    server_context,
)
from armarius.settings import (
    JoinedSaga,
    forget_joined_saga,
    listed_joined_sagas,
    load_settings,
    remember_joined_saga,
)
from armarius.store import kinds as store_kinds


class _BrokenKeychain:
    """A KeyStore that raises NoKeychainError on every operation."""

    def get(self, name: str) -> str | None:
        raise NoKeychainError("No OS keychain.")

    def set(self, name: str, value: str) -> None:
        raise NoKeychainError("No OS keychain.")

    def delete(self, name: str) -> None:
        raise NoKeychainError("No OS keychain.")


def wire_opener(
    current_host: Callable[[], RemoteHost | None],
) -> Callable[[str], Awaitable[Wire]]:
    """Open an in-memory LoopPipe to whichever RemoteHost is currently running."""

    async def open_wire(_url: str) -> Wire:
        host = current_host()
        if host is None:
            raise ConnectionRefusedError("Host is down.")
        client_loop = asyncio.get_running_loop()
        to_client: asyncio.Queue[bytes | None] = asyncio.Queue()
        host_inbox: asyncio.Queue[bytes | None] = asyncio.Queue()
        client_wire = LoopPipe(host_inbox, host.loop, to_client)
        host_wire = LoopPipe(to_client, client_loop, host_inbox)
        host.accept_wire(host_wire, peer="127.0.0.1")
        return client_wire

    return open_wire


def _scripted_opener(
    identity: ident.HostIdentity,
    script: Callable[[SecureChannel], Awaitable[None]],
) -> Callable[[str], Awaitable[Wire]]:
    """Open a TLS-pinned wire to an in-process scripted server coroutine."""
    ctx = server_context(identity)

    async def open_wire(_url: str) -> Wire:
        loop = asyncio.get_running_loop()
        to_client: asyncio.Queue[bytes | None] = asyncio.Queue()
        to_server: asyncio.Queue[bytes | None] = asyncio.Queue()
        client_wire = LoopPipe(to_server, loop, to_client)
        server_wire = LoopPipe(to_client, loop, to_server)

        async def _serve() -> None:
            try:
                ch = await SecureChannel.accept(server_wire, ctx)
                await script(ch)
                await ch.close()
            except ChannelError, OSError, asyncio.CancelledError:
                return
            finally:
                server_wire.close_peer()

        loop.create_task(_serve())
        return client_wire

    return open_wire


@pytest.fixture
def identity() -> ident.HostIdentity:
    return new_identity()


@pytest.fixture
def host(
    path: Path, writer: SingleWriter, identity: ident.HostIdentity
) -> Iterator[RemoteHost]:
    remote = RemoteHost(
        writer=writer,
        saga_path=path,
        identity=identity,
        limits=Limits(max_strikes=12, max_per_address=12),
    )
    yield remote
    remote.stop()


def test_client_refuses_unsafe_host_urls() -> None:
    assert normalize_host_url("https://saga.example.org") == "wss://saga.example.org/ws"
    assert (
        normalize_host_url("https://saga.example.org/") == "wss://saga.example.org/ws"
    )
    assert (
        normalize_host_url("wss://saga.example.org/base")
        == "wss://saga.example.org/base/ws"
    )
    assert (
        normalize_host_url("wss://saga.example.org/ws") == "wss://saga.example.org/ws"
    )
    assert normalize_host_url("http://127.0.0.1:8765") == "ws://127.0.0.1:8765/ws"
    assert normalize_host_url("ws://[::1]:8765/ws") == "ws://[::1]:8765/ws"
    assert normalize_host_url("http://localhost:9000") == "ws://localhost:9000/ws"

    pin = "a" * 64
    for bad in (
        "",
        "   ",
        "http://saga.example.org",
        "ws://saga.example.org/ws",
        "ftp://saga.example.org",
        "https://user:pass@saga.example.org",
        "https://saga.example.org/ws?token=secret",
        "https://saga.example.org/ws#frag",
        "https:///ws",
    ):
        with pytest.raises(ValueError):
            normalize_host_url(bad)
        with pytest.raises(ValueError):
            JoinedSaga(saga_id="s1", name="Test", address=bad, pin=pin)

    # SeatClient wraps bad URL errors as RefusalError, never bare ValueError.
    vault = DeviceVault(MemoryStore())
    vault.save(pin, "s1", StoredCredential(credential="tok", seat_id="ana"))
    with SeatClient(vault=vault) as client:
        for call in (
            lambda: client.poll_join_status("http://bad.example.org", pin, "s1"),
            lambda: client.sign_in("https://u:p@bad.example.org", pin, "s1", PASSCODE),
            lambda: client.request_reset("https://bad.example.org/?q=1", pin, "s1"),
        ):
            with pytest.raises(RefusalError):
                call()


def scripted_signed_in_handshake(
    valid_view: dict[str, Any],
    after_welcome: Callable[[SecureChannel], Awaitable[None]],
) -> Callable[[SecureChannel], Awaitable[None]]:
    """Script a TLS peer that completes hello/challenge/prove/welcome then
    runs `after_welcome` on the authenticated channel."""

    async def _run(ch: SecureChannel) -> None:
        await ch.receive()
        await ch.send(
            json.dumps(
                {"type": "challenge", "salt": "11" * 16, "nonce": "22" * 16}
            ).encode()
        )
        await ch.receive()
        await ch.send(
            json.dumps(
                {
                    "type": "welcome",
                    "seat_id": "ana",
                    "role": "player",
                    "view": valid_view,
                }
            ).encode()
        )
        await after_welcome(ch)

    return _run


def _assert_authenticated_tampering_stops_session(
    identity: ident.HostIdentity, valid_view: dict[str, Any]
) -> None:
    """Oversized TLS frames and malformed live passcode replies both stop
    retries and clear the view and derived key."""
    vault = DeviceVault(MemoryStore())
    vault.save(identity.pin, "s1", StoredCredential(credential="tok", seat_id="ana"))
    signed_in_opens = 0
    oversize_err: list[Exception] = []
    oversize_ev = threading.Event()
    retry_waits: list[float] = []

    async def _record_wait(delay: float) -> None:
        retry_waits.append(delay)

    async def _send_oversize(ch: SecureChannel) -> None:
        nonlocal signed_in_opens
        signed_in_opens += 1
        ch._tls.write((MAX_MESSAGE + 1).to_bytes(4, "big") + b"xxxx")  # type: ignore[attr-defined]
        await ch._flush()  # type: ignore[attr-defined]
        await ch.receive()

    def _on_oversize_err(err: Exception) -> None:
        oversize_err.append(err)
        oversize_ev.set()

    with SeatClient(
        vault=vault,
        opener=_scripted_opener(
            identity, scripted_signed_in_handshake(valid_view, _send_oversize)
        ),
        callbacks=ClientCallbacks(on_error=_on_oversize_err),
        backoff_base=0.02,
        backoff_max=0.05,
        wait=_record_wait,
    ) as oclient:
        oclient.sign_in("https://saga.example.org", identity.pin, "s1", PASSCODE)
        assert oversize_ev.wait(timeout=3.0)
        assert isinstance(oversize_err[0], UnreadableReply)
        assert not oclient.signed_in and oclient.view is None
        assert not oclient.has_derived_key
    assert signed_in_opens == 1
    assert not retry_waits

    async def _bad_passcode_reply(ch: SecureChannel) -> None:
        req = json.loads((await ch.receive()).decode("utf-8"))
        await ch.send(
            json.dumps(
                {"type": "reset_requested", "request_id": req["request_id"]}
            ).encode()
        )
        await ch.receive()

    with SeatClient(
        vault=vault,
        opener=_scripted_opener(
            identity, scripted_signed_in_handshake(valid_view, _bad_passcode_reply)
        ),
    ) as pclient:
        pclient.sign_in("https://saga.example.org", identity.pin, "s1", PASSCODE)
        with pytest.raises(UnreadableReply):
            pclient.change_passcode(PASSCODE, "brand-new-passphrase")
        assert not pclient.signed_in and pclient.view is None
        assert not pclient.has_derived_key


def test_a_view_keeps_the_records_of_every_kind_the_store_knows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @dataclass(frozen=True, slots=True, kw_only=True)
    class Familiar(Record):
        id: str
        name: str
        known: bool = False
        storyguide_id: str = ""

    made_up: store_kinds.Kind[Record] = store_kinds.Kind("familiar", Familiar)
    kinds = (*store_kinds.KINDS, made_up)

    not_words: dict[str, Any] = {
        "recurrence": {"recurs": "yearly", "month": 6, "day": 24},
        "day_kind": "neither",
        "year": 1220,
        "season": "Spring",
        "activity": {"name": "exposure", "subjects": [{"art": "ignem"}]},
        "subject": {"art": "ignem"},
        "quality": 5,
    }
    kinds_of_book = {"book": {"kind": "tractatus", "character_id": "ch-1"}}

    def view(*sent: store_kinds.Kind[Record]) -> dict[str, Any]:
        return {
            "change_counter": 1,
            "info": {"name": "D", "date": {"year": 1220, "month": 3, "day": 1}},
            "records": [
                {
                    "kind": kind.name,
                    "version": 1,
                    "fields": {
                        each.name: not_words.get(each.name, f"{kind.name}-{number}")
                        for each in fields(kind.record)
                        if each.default is MISSING
                    }
                    | kinds_of_book.get(kind.name, {}),
                }
                for number in (2, 1)
                for kind in sent
            ],
            "pictures": [],
            "diary": [],
        }

    with pytest.raises(UnreadableReply, match="unknown record kind"):
        parse_remote_view(view(made_up))
    with pytest.raises(TypeError, match="Familiar isn't a kind"):
        parse_remote_view(view()).records_of(Familiar)

    monkeypatch.setattr(store_kinds, "KINDS", kinds)
    monkeypatch.setitem(store_kinds.BY_NAME, made_up.name, made_up)
    monkeypatch.setitem(store_kinds.BY_RECORD, made_up.record, made_up)
    parsed, empty = parse_remote_view(view(*kinds)), parse_remote_view(view())
    for kind in kinds:
        kept = parsed.records_of(kind.record)
        assert [type(each) for each in kept] == [kind.record] * 2
        assert [each.id for each in kept] == [f"{kind.name}-2", f"{kind.name}-1"]
        assert empty.records_of(kind.record) == ()


def test_client_refuses_host_to_seat_tampering_and_oversized_chunks(
    identity: ident.HostIdentity,
) -> None:
    # Oversized, non-JSON, unknown message type, extra field, wrong type.
    for raw in (
        b"x" * (MAX_ASSEMBLED_BYTES + 1),
        b"{not json",
        b'{"type":"unknown_msg"}',
        b'{"type":"reset_requested","extra":1}',
        b'{"type":"error","code":"not_a_code","message":"x"}',
    ):
        with pytest.raises(UnreadableReply):
            decode_server_message(raw)

    # Chunk assembly refusals.
    assembler = ChunkAssembler()
    for bad_chunk in (
        ChunkMsg(chunk_id="c1", index=0, total=0, data_b64=""),
        ChunkMsg(chunk_id="c1", index=-1, total=1, data_b64=""),
        ChunkMsg(chunk_id="c1", index=1, total=1, data_b64=""),
        ChunkMsg(chunk_id="c1", index=0, total=1, data_b64="!!!not-base64!!!"),
    ):
        with pytest.raises(UnreadableReply):
            assembler.feed(bad_chunk)

    tiny = ChunkAssembler(max_assembled_bytes=10, max_chunks=4, max_open=2)
    payload = base64.b64encode(b"123456").decode("ascii")
    assert tiny.feed(ChunkMsg(chunk_id="a", index=0, total=2, data_b64=payload)) is None
    with pytest.raises(UnreadableReply):
        tiny.feed(ChunkMsg(chunk_id="a", index=1, total=2, data_b64=payload))

    # Bad view shapes refused at the host-to-seat boundary.
    valid_view: dict[str, Any] = {
        "change_counter": 1,
        "info": {"name": "Durenmar", "date": {"year": 1220, "month": 3, "day": 1}},
        "records": [
            {"kind": "covenant", "version": 1, "fields": {"id": "cov-1", "name": "D"}}
        ],
        "pictures": [],
        "diary": [],
    }
    parsed = parse_remote_view(valid_view)
    assert parsed.info.name == "Durenmar" and len(parsed.records_of(Covenant)) == 1

    # A message carries its view as sent: only `parse_remote_view` judges it,
    # so a late reply or an unknown key never fails to decode.
    for view in (valid_view, {**valid_view, "label": "new"}, {"change_counter": 1}):
        sent = json.dumps(
            {"type": "view", "request_id": "r", "view": view}, separators=(",", ":")
        ).encode()
        got = decode_server_message(sent)
        assert isinstance(got, ViewMsg) and got.view == view
        if view is valid_view:
            assert encode_server_message(got) == sent

    day = {"year": 1221, "month": 2, "day": 28, "night": False}
    unnamed = {**valid_view, "diary": [{"actor": None, "words": "Hail.", "date": day}]}
    assert parse_remote_view(unnamed).diary[0].actor is None

    never = {"year": 1221, "month": 2, "day": 29, "night": False}
    for bad_view in (
        "not-a-dict",
        {**valid_view, "change_counter": -1},
        {**valid_view, "change_counter": True},
        {**valid_view, "info": {"name": "Durenmar", "date": "bad"}},
        {**valid_view, "info": {"name": "Durenmar", "date": never}},
        {**valid_view, "diary": [{"actor": "", "words": "Hail.", "date": never}]},
        {**valid_view, "diary": [{"actor": 1, "words": "Hail.", "date": day}]},
        {**valid_view, "diary": [{"words": "Hail.", "date": day}]},
        {
            **valid_view,
            "records": [{"kind": "evil", "version": 1, "fields": {"id": "x"}}],
        },
        {
            **valid_view,
            "records": [
                {"kind": kind, "version": 1, "fields": {"id": "one", "name": "D"}}
                for kind in ("covenant", "character")
            ],
        },
        {
            **valid_view,
            "records": [
                {
                    "kind": "covenant",
                    "version": 0,
                    "fields": {"id": "cov-1", "name": "D"},
                }
            ],
        },
        {
            **valid_view,
            "records": [
                {
                    "kind": "covenant",
                    "version": 1,
                    "fields": {"id": "../escape", "name": "D"},
                }
            ],
        },
    ):
        with pytest.raises(UnreadableReply):
            parse_remote_view(bad_view)

    # Host sending non-ASCII nonce or wrong seat_id in redeem/welcome -> UnreadableReply.
    vault = DeviceVault(MemoryStore())
    vault.save(identity.pin, "s1", StoredCredential(credential="tok", seat_id="ana"))

    async def bad_nonce(ch: SecureChannel) -> None:
        await ch.receive()
        await ch.send(
            json.dumps(
                {"type": "challenge", "salt": "00" * 16, "nonce": "café" * 8}
            ).encode()
        )

    with (
        SeatClient(vault=vault, opener=_scripted_opener(identity, bad_nonce)) as client,
        pytest.raises(UnreadableReply),
    ):
        client.sign_in("https://saga.example.org", identity.pin, "s1", PASSCODE)

    async def wrong_seat_redeem(ch: SecureChannel) -> None:
        await ch.receive()
        await ch.send(
            json.dumps(
                {
                    "type": "join_status",
                    "status": "waiting",
                    "seat_id": "someone-else",
                    "words": ["amber", "bishop", "candle"],
                }
            ).encode()
        )

    invite = encode_invite(
        "https://saga.example.org", identity.pin, "code1", "ana", "s1"
    )
    with (
        SeatClient(
            vault=vault, opener=_scripted_opener(identity, wrong_seat_redeem)
        ) as client,
        pytest.raises(UnreadableReply),
    ):
        client.redeem(invite, "Laptop")

    # Waiting status without three words is refused uniformly with field named.
    async def missing_words_poll(ch: SecureChannel) -> None:
        await ch.receive()
        await ch.send(
            json.dumps(
                {"type": "join_status", "status": "waiting", "seat_id": "ana"}
            ).encode()
        )

    with (
        SeatClient(
            vault=vault, opener=_scripted_opener(identity, missing_words_poll)
        ) as client,
        pytest.raises(UnreadableReply, match="words"),
    ):
        client.poll_join_status("https://saga.example.org", identity.pin, "s1")

    _assert_authenticated_tampering_stops_session(identity, valid_view)


def test_client_refuses_wrong_host_key_and_legacy_invites(
    host: RemoteHost, identity: ident.HostIdentity
) -> None:
    host.add_player("ana", "player", PASSCODE)
    vault = DeviceVault(MemoryStore())
    wrong_pin = new_identity().pin
    with SeatClient(vault=vault, opener=wire_opener(lambda: host)) as client:
        for legacy in ("ARM1.abc", "armarius://5.3/invite/abc", "garbage"):
            with pytest.raises(InviteRefusedError, match="5.x"):
                client.redeem(legacy, "Laptop")

        invite = host.issue_invite("ana", "https://saga.example.org")
        polled = client.redeem(invite, "Laptop")
        assert polled.status == "waiting"
        host.approve_computer(only_request(host).computer_id)
        approved = client.poll_join_status(
            "https://saga.example.org", identity.pin, polled.saga_id
        )
        assert approved.status == "approved"
        cred = vault.load(identity.pin, polled.saga_id)
        assert cred is not None
        vault.save(wrong_pin, polled.saga_id, cred)
        # Wrong pin raises HostKeyMismatchError (distinct from SeatEndedError).
        with pytest.raises(HostKeyMismatchError):
            client.sign_in(
                "https://saga.example.org", wrong_pin, polled.saga_id, PASSCODE
            )

    # A stalled handshake timeout closes the underlying wire (no socket leak).
    closed_wire = threading.Event()

    class _SilentWire:
        async def send(self, data: bytes) -> None:
            _ = data

        async def receive(self) -> bytes:
            await asyncio.Event().wait()
            raise ChannelClosed("never")

        async def aclose(self) -> None:
            closed_wire.set()

    async def open_silent(_url: str) -> Wire:
        return _SilentWire()

    with (
        SeatClient(vault=vault, opener=open_silent, timeout=0.05) as client,
        pytest.raises(HostUnreachableError),
    ):
        client.sign_in(
            "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
        )
    assert closed_wire.wait(timeout=1.0)


def _assert_settings_locking_and_preservation(
    saga_id: str, pin: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Locked reads never erase other joined sagas; unnamed waiting saves keep
    existing names and working addresses."""
    remember_joined_saga(JoinedSaga(saga_id, "", "https://temp.example.org", pin))
    kept = listed_joined_sagas()[0]
    assert kept.name == "Durenmar" and kept.address == "https://saga.example.org"

    orig_read = Path.read_text

    def locked_read(self_path: Path, *args: Any, **kwargs: Any) -> str:
        if self_path == settings_file():
            raise PermissionError("Locked by sync client")
        return orig_read(self_path, *args, **kwargs)

    with monkeypatch.context() as patch, pytest.raises(PermissionError):
        patch.setattr(Path, "read_text", locked_read)
        remember_joined_saga(
            JoinedSaga("other", "Other", "https://other.example.org", "b" * 64)
        )
    assert len(listed_joined_sagas()) == 1
    remember_joined_saga(
        JoinedSaga(saga_id, "Durenmar", "https://new.example.org", pin)
    )
    assert [s.address for s in listed_joined_sagas()] == ["https://new.example.org"]
    forget_joined_saga(saga_id, pin)
    assert listed_joined_sagas() == []


def test_no_keychain_refuses_before_spending_invite_and_keeps_secrets_off_disk(
    host: RemoteHost,
    identity: ident.HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    host.add_player("ana", "player", PASSCODE)
    invite = host.issue_invite("ana", "https://saga.example.org")
    with (
        SeatClient(
            vault=DeviceVault(_BrokenKeychain()), opener=wire_opener(lambda: host)
        ) as client,
        pytest.raises(NoKeychainError) as no_kc,
    ):
        client.redeem(invite, "Laptop")
    assert "host's key" not in str(no_kc.value)
    assert "ARMARIUS_KEYSTORE" not in str(no_kc.value)
    assert host.registry.join_requests() == ()

    working_vault = DeviceVault(MemoryStore())
    with SeatClient(vault=working_vault, opener=wire_opener(lambda: host)) as client:
        polled = client.redeem(invite, "Laptop")
        assert polled.status == "waiting"
        assert working_vault.load(identity.pin, polled.saga_id) is None
        assert working_vault.load_pending(identity.pin, polled.saga_id) is not None
        waiting_entry = JoinedSaga(
            polled.saga_id, "", "https://saga.example.org", identity.pin
        )
        assert waiting_entry.display_name == "Hosted Saga"
        remember_joined_saga(waiting_entry)

        host.approve_computer(only_request(host).computer_id)
        assert (
            client.poll_join_status(
                "https://saga.example.org", identity.pin, polled.saga_id
            ).status
            == "approved"
        )
        cred = working_vault.load(identity.pin, polled.saga_id)
        assert cred is not None
        assert working_vault.load_pending(identity.pin, polled.saga_id) is None

        # A second redeem never clobbers the working credential.
        client.redeem(host.issue_invite("ana", "https://saga.example.org"), "Second")
        assert working_vault.load(identity.pin, polled.saga_id) == cred
        host.reject_computer(only_request(host).computer_id)
        assert (
            client.poll_join_status(
                "https://saga.example.org", identity.pin, polled.saga_id
            ).status
            == "rejected"
        )
        assert working_vault.load(identity.pin, polled.saga_id) == cred

        signed = client.sign_in(
            "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
        )
        assert signed.seat_id == "ana" and client.has_derived_key
        assert PASSCODE not in repr(client) and cred.credential not in repr(client)
        remember_joined_saga(
            JoinedSaga(
                polled.saga_id,
                signed.view.info.name,
                "https://saga.example.org",
                identity.pin,
            )
        )
        raw_settings = json.dumps(load_settings())
        assert cred.credential not in raw_settings and PASSCODE not in raw_settings
        assert listed_joined_sagas() == [
            JoinedSaga(
                polled.saga_id, "Durenmar", "https://saga.example.org", identity.pin
            )
        ]
        _assert_settings_locking_and_preservation(
            polled.saga_id, identity.pin, monkeypatch
        )

    # Post-send drop during redeem keeps pending credential so polling settles it.
    drop_vault = DeviceVault(MemoryStore())

    async def drop_after_recv(ch: SecureChannel) -> None:
        await ch.receive()

    invite3 = encode_invite(
        "https://saga.example.org", identity.pin, "code3", "ana", "s-drop"
    )
    with (
        SeatClient(
            vault=drop_vault, opener=_scripted_opener(identity, drop_after_recv)
        ) as client,
        pytest.raises(HostUnreachableError),
    ):
        client.redeem(invite3, "Laptop")
    assert drop_vault.load_pending(identity.pin, "s-drop") is not None


def _assert_bad_cited_refused() -> None:
    for bad_cited in ("", "   ", None, 42, True):
        bad_cited_line = json.dumps(
            {
                "type": "botch_dice",
                "request_id": "q-cited",
                "can_botch": True,
                "lines": [
                    {
                        "source_id": "x",
                        "label": "X",
                        "amount": 1,
                        "book": "House Rules",
                        "verified": False,
                        "cited": bad_cited,
                    }
                ],
            }
        ).encode("utf-8")
        with pytest.raises(UnreadableReply):
            decode_server_message(bad_cited_line)

        bad_cited_check = json.dumps(
            {
                "type": "creation_checks",
                "request_id": "c-cited",
                "checks": [
                    {
                        "step": "House",
                        "mark": "✔",
                        "words": "",
                        "book": "House Rules",
                        "verified": False,
                        "cited": bad_cited,
                        "budget": None,
                    }
                ],
            }
        ).encode("utf-8")
        with pytest.raises(UnreadableReply):
            decode_server_message(bad_cited_check)


def test_wire_line_and_check_optional_page_validation_and_encoding() -> None:
    """LineMsg.page and CheckMsg.page accept absent, None, or positive int,
    refuse <= 0 or non-int (including bool), and omit None optional fields on encode."""
    unpaged_line = LineMsg(
        source_id="mypack:vf_luck",
        label="House Luck",
        amount=2,
        book="House Rules",
        page=None,
        verified=False,
        cited="HR",
    )
    paged_line = LineMsg(
        source_id="base",
        label="Base botch die",
        amount=1,
        book="Ars Magica Fifth Edition: Definitive Edition",
        page=7,
        verified=True,
        cited="DE p. 7",
    )
    botch_encoded = encode_server_message(
        BotchDiceMsg(request_id="q1", lines=[unpaged_line, paged_line], can_botch=True)
    )
    botch_payload = json.loads(botch_encoded)
    assert "page" not in botch_payload["lines"][0]
    assert botch_payload["lines"][1]["page"] == 7
    assert [line["cited"] for line in botch_payload["lines"]] == ["HR", "DE p. 7"]
    decoded_botch = decode_server_message(botch_encoded)
    assert isinstance(decoded_botch, BotchDiceMsg)
    assert [line.page for line in decoded_botch.lines] == [None, 7]
    assert [line.cited for line in decoded_botch.lines] == ["HR", "DE p. 7"]

    unpaged_check = CheckMsg(
        step="House",
        mark="✔",
        words="",
        book="House Rules",
        page=None,
        verified=False,
        cited="HR",
        budget=None,
        pending=[unpaged_line],
    )
    checks_encoded = encode_server_message(
        ChecklistMsg(request_id="c1", checks=[unpaged_check])
    )
    checks_payload = json.loads(checks_encoded)
    check_dict = checks_payload["checks"][0]
    assert "page" not in check_dict
    assert "limit" not in check_dict
    assert check_dict["budget"] is None
    assert "page" not in check_dict["pending"][0]
    decoded_checks = decode_server_message(checks_encoded)
    assert isinstance(decoded_checks, ChecklistMsg)
    assert decoded_checks.checks[0].page is None
    assert decoded_checks.checks[0].pending[0].page is None

    explicit_null_line = json.dumps(
        {
            "type": "botch_dice",
            "request_id": "q2",
            "can_botch": True,
            "lines": [
                {
                    "source_id": "mypack:vf_a",
                    "label": "A",
                    "amount": 1,
                    "book": "House Rules",
                    "page": None,
                    "verified": False,
                    "cited": "HR",
                }
            ],
        }
    ).encode("utf-8")
    parsed_null = decode_server_message(explicit_null_line)
    assert isinstance(parsed_null, BotchDiceMsg)
    assert parsed_null.lines[0].page is None

    explicit_null_check = json.dumps(
        {
            "type": "creation_checks",
            "request_id": "c2",
            "checks": [
                {
                    "step": "House",
                    "mark": "✔",
                    "words": "",
                    "book": "House Rules",
                    "page": None,
                    "verified": False,
                    "cited": "HR",
                    "budget": None,
                }
            ],
        }
    ).encode("utf-8")
    parsed_null_check = decode_server_message(explicit_null_check)
    assert isinstance(parsed_null_check, ChecklistMsg)
    assert parsed_null_check.checks[0].page is None

    _assert_bad_cited_refused()

    for bad_page in (0, -1, True, False, 1.5, "42", [], {}):
        bad_line_msg = json.dumps(
            {
                "type": "botch_dice",
                "request_id": "q-bad",
                "can_botch": True,
                "lines": [
                    {
                        "source_id": "x",
                        "label": "X",
                        "amount": 1,
                        "book": "House Rules",
                        "page": bad_page,
                        "verified": False,
                        "cited": "HR",
                    }
                ],
            }
        ).encode("utf-8")
        with pytest.raises(UnreadableReply):
            decode_server_message(bad_line_msg)

        bad_check_msg = json.dumps(
            {
                "type": "creation_checks",
                "request_id": "c-bad",
                "checks": [
                    {
                        "step": "House",
                        "mark": "✔",
                        "words": "",
                        "book": "House Rules",
                        "page": bad_page,
                        "verified": False,
                        "cited": "HR",
                        "budget": None,
                    }
                ],
            }
        ).encode("utf-8")
        with pytest.raises(UnreadableReply):
            decode_server_message(bad_check_msg)

    def view_with_grant_page(page_value: object) -> dict[str, Any]:
        return {
            "change_counter": 1,
            "info": {"name": "Durenmar", "date": {"year": 1220, "month": 3, "day": 1}},
            "records": [
                {
                    "kind": "character",
                    "version": 1,
                    "fields": {
                        "id": "ch-1",
                        "name": "Alys",
                        "virtues_and_flaws": [
                            {
                                "id": "mypack:vf_a",
                                "grant": {
                                    "by": "mypack:house_a",
                                    "by_house": True,
                                    "reason": "House Custom",
                                    "book": "House Rules",
                                    "page": page_value,
                                },
                            }
                        ],
                    },
                }
            ],
            "pictures": [],
            "diary": [],
        }

    unpaged_view = parse_remote_view(view_with_grant_page(None))
    unpaged_grant = unpaged_view.records_of(Character)[0].virtues_and_flaws[0].grant
    assert unpaged_grant is not None and unpaged_grant.page is None
    paged_view = parse_remote_view(view_with_grant_page(46))
    paged_grant = paged_view.records_of(Character)[0].virtues_and_flaws[0].grant
    assert paged_grant is not None and paged_grant.page == 46
    for bad_page in (0, -1, True, False, 1.5, "46"):
        with pytest.raises(UnreadableReply):
            parse_remote_view(view_with_grant_page(bad_page))
