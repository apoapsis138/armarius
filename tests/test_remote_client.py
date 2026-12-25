"""Player-side Remote seat client at the Wire seam: threat-model refusals,
keychain credential storage, in-memory derived key, joined-saga settings,
host restart auto-reconnect, passcode management, and real WebSocket I/O."""

from __future__ import annotations

import asyncio
import base64
import json
import threading
import time
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from seat_kit import PASSCODE, LoopPipe, new_identity, only_request

from armarius.commands import Applied, Create, Desk, SingleWriter
from armarius.paths import settings_file
from armarius.records import Covenant
from armarius.remote import identity as ident
from armarius.remote.client import (
    MAX_ASSEMBLED_BYTES,
    ChunkAssembler,
    ClientCallbacks,
    DeviceVault,
    HostKeyMismatchError,
    HostUnreachableError,
    InviteRefusedError,
    LockedOutError,
    OtherSagaError,
    RefusalError,
    SeatClient,
    SeatEndedError,
    StillWaitingError,
    StoredCredential,
    UnreadableReply,
    VersionMismatchError,
    decode_server_message,
    normalize_host_url,
    parse_remote_view,
)
from armarius.remote.host import RemoteHost
from armarius.remote.identity import MemoryStore, NoKeychainError
from armarius.remote.invites import encode_invite
from armarius.remote.limits import Limits
from armarius.remote.protocol import PROTOCOL_VERSION, ChunkMsg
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
    update_joined_address,
)
from armarius.store import SagaReader


class _BrokenKeychain:
    """A KeyStore that raises NoKeychainError on every operation."""

    def get(self, name: str) -> str | None:
        raise NoKeychainError("No OS keychain.")

    def set(self, name: str, value: str) -> None:
        raise NoKeychainError("No OS keychain.")

    def delete(self, name: str) -> None:
        raise NoKeychainError("No OS keychain.")


def _wire_opener(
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


def _scripted_signed_in_handshake(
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

    async def _send_oversize(ch: SecureChannel) -> None:
        nonlocal signed_in_opens
        signed_in_opens += 1
        ch._tls.write((MAX_MESSAGE + 1).to_bytes(4, "big") + b"xxxx")  # type: ignore[attr-defined]
        await ch._flush()  # type: ignore[attr-defined]
        await asyncio.sleep(0.2)

    def _on_oversize_err(err: Exception) -> None:
        oversize_err.append(err)
        oversize_ev.set()

    with SeatClient(
        vault=vault,
        opener=_scripted_opener(
            identity, _scripted_signed_in_handshake(valid_view, _send_oversize)
        ),
        callbacks=ClientCallbacks(on_error=_on_oversize_err),
        backoff_base=0.02,
        backoff_max=0.05,
    ) as oclient:
        oclient.sign_in("https://saga.example.org", identity.pin, "s1", PASSCODE)
        assert oversize_ev.wait(timeout=3.0)
        assert isinstance(oversize_err[0], UnreadableReply)
        assert not oclient.signed_in and oclient.view is None
        assert not oclient.has_derived_key
        time.sleep(0.08)
        assert signed_in_opens == 1

    async def _bad_passcode_reply(ch: SecureChannel) -> None:
        req = json.loads((await ch.receive()).decode("utf-8"))
        await ch.send(
            json.dumps(
                {"type": "reset_requested", "request_id": req["request_id"]}
            ).encode()
        )
        await asyncio.sleep(0.5)

    with SeatClient(
        vault=vault,
        opener=_scripted_opener(
            identity, _scripted_signed_in_handshake(valid_view, _bad_passcode_reply)
        ),
    ) as pclient:
        pclient.sign_in("https://saga.example.org", identity.pin, "s1", PASSCODE)
        with pytest.raises(UnreadableReply):
            pclient.change_passcode(PASSCODE, "brand-new-passphrase")
        assert not pclient.signed_in and pclient.view is None
        assert not pclient.has_derived_key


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
        "info": {"name": "Durenmar", "year": 1220, "season": "Spring"},
        "records": [
            {"kind": "covenant", "version": 1, "fields": {"id": "cov-1", "name": "D"}}
        ],
        "pictures": [],
        "diary": [],
    }
    parsed = parse_remote_view(valid_view)
    assert parsed.info.name == "Durenmar" and len(parsed.covenants) == 1

    for bad_view in (
        "not-a-dict",
        {**valid_view, "change_counter": -1},
        {**valid_view, "change_counter": True},
        {**valid_view, "info": {"name": "", "year": "bad"}},
        {
            **valid_view,
            "records": [{"kind": "evil", "version": 1, "fields": {"id": "x"}}],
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
    with SeatClient(vault=vault, opener=_wire_opener(lambda: host)) as client:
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
            await asyncio.sleep(10)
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


def _enroll_computer(
    running: list[RemoteHost | None],
    pin: str,
    vault: DeviceVault,
    name: str,
) -> str:
    host = running[0]
    assert host is not None
    with SeatClient(vault=vault, opener=_wire_opener(lambda: running[0])) as client:
        polled = client.redeem(
            host.issue_invite("ana", "https://saga.example.org"), name
        )
        assert polled.status == "waiting" and len(polled.words) == 3
        host.approve_computer(only_request(host).computer_id)
        approved = client.poll_join_status(
            "https://saga.example.org", pin, polled.saga_id
        )
        assert approved.status == "approved"
        return polled.saga_id


def _restart_host(
    running: list[RemoteHost | None],
    path: Path,
    writer: SingleWriter,
    identity: ident.HostIdentity,
) -> RemoteHost:
    if running[0] is not None:
        running[0].stop()
        running[0] = None
    restarted = RemoteHost(
        writer=writer,
        saga_path=path,
        identity=identity,
        limits=Limits(max_strikes=12, max_per_address=12),
    )
    running[0] = restarted
    return restarted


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
    updated = update_joined_address(saga_id, pin, "https://new.example.org")
    assert updated is not None and updated.address == "https://new.example.org"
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
            vault=DeviceVault(_BrokenKeychain()), opener=_wire_opener(lambda: host)
        ) as client,
        pytest.raises(NoKeychainError) as no_kc,
    ):
        client.redeem(invite, "Laptop")
    assert "host's key" not in str(no_kc.value)
    assert "ARMARIUS_KEYSTORE" not in str(no_kc.value)
    assert host.registry.join_requests() == ()

    working_vault = DeviceVault(MemoryStore())
    with SeatClient(vault=working_vault, opener=_wire_opener(lambda: host)) as client:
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


def _assert_keychain_lock_on_reconnect_clears_session(
    running: list[RemoteHost | None],
    path: Path,
    writer: SingleWriter,
    identity: ident.HostIdentity,
) -> None:
    host3 = _restart_host(running, path, writer, identity)
    kc_store = MemoryStore()
    kc_vault = DeviceVault(kc_store)
    saga3 = _enroll_computer(running, identity.pin, kc_vault, "KeychainLock")
    kc_err = threading.Event()
    with SeatClient(
        vault=kc_vault,
        opener=_wire_opener(lambda: running[0]),
        callbacks=ClientCallbacks(on_error=lambda _e: kc_err.set()),
        backoff_base=0.02,
        backoff_max=0.05,
    ) as client3:
        client3.sign_in("https://saga.example.org", identity.pin, saga3, PASSCODE)

        def _locked_get(_name: str) -> str | None:
            raise NoKeychainError("Keychain locked.")

        kc_store.get = _locked_get  # type: ignore[method-assign]
        host3.stop()
        running[0] = None
        assert kc_err.wait(timeout=3.0)
        assert not client3.signed_in and client3.view is None
        assert not client3.has_derived_key


def test_client_reconnects_after_host_restart_and_clears_key_on_refusals(
    path: Path, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    running: list[RemoteHost | None] = [None]
    host0 = _restart_host(running, path, writer, identity)
    host0.add_player("ana", "player", PASSCODE)

    lost_ev, reconnected_ev = threading.Event(), threading.Event()
    pushed_ev, ended_ev = threading.Event(), threading.Event()
    ended_reasons: list[str] = []

    def _on_view(view: Any, _role: str) -> None:
        if any(c.name == "Crintera" for c in view.covenants):
            pushed_ev.set()

    def _on_ended(msg: str) -> None:
        ended_reasons.append(msg)
        ended_ev.set()

    callbacks = ClientCallbacks(
        on_view=_on_view,
        on_connection_lost=lost_ev.set,
        on_reconnected=lambda _v, _r: reconnected_ev.set(),
        on_ended=_on_ended,
    )
    vault = DeviceVault(MemoryStore())
    try:
        saga_id = _enroll_computer(running, identity.pin, vault, "Ana's laptop")
        with SeatClient(
            vault=vault,
            opener=_wire_opener(lambda: running[0]),
            callbacks=callbacks,
            backoff_base=0.02,
            backoff_max=0.05,
            keepalive_interval=0.15,
        ) as client:
            signed = client.sign_in(
                "https://saga.example.org", identity.pin, saga_id, PASSCODE
            )
            assert signed.seat_id == "ana" and client.has_derived_key

            # Stop host -> drop detected, derived key kept in memory; restart -> reconnect!
            assert running[0] is not None
            running[0].stop()
            running[0] = None
            assert lost_ev.wait(timeout=3.0)
            assert not client.signed_in and client.has_derived_key

            _restart_host(running, path, writer, identity)
            assert reconnected_ev.wait(timeout=5.0) and client.signed_in

            res = writer.submit(
                Create(
                    actor=Desk(),
                    record=Covenant(id="", name="Crintera", known=True),
                    words="Founded Crintera.",
                )
            ).result(timeout=5)
            assert isinstance(res, Applied) and pushed_ev.wait(timeout=3.0)

            # A failed second sign-in clears the prior key and view immediately.
            with pytest.raises(LockedOutError):
                client.sign_in(
                    "https://saga.example.org",
                    identity.pin,
                    saga_id,
                    "wrong-passcode-entirely",
                )
            assert not client.signed_in and client.view is None
            assert not client.has_derived_key

        host2 = _restart_host(running, path, writer, identity)
        with SeatClient(
            vault=vault,
            opener=_wire_opener(lambda: running[0]),
            callbacks=callbacks,
            backoff_base=0.02,
            backoff_max=0.05,
        ) as client2:
            client2.sign_in("https://saga.example.org", identity.pin, saga_id, PASSCODE)
            host2.revoke_seat("ana")
            assert ended_ev.wait(timeout=3.0) and ended_reasons
            assert not client2.signed_in and client2.view is None
            assert not client2.has_derived_key

        _assert_keychain_lock_on_reconnect_clears_session(
            running, path, writer, identity
        )
    finally:
        if running[0] is not None:
            running[0].stop()


def test_client_lockout_version_mismatch_other_saga_and_rotated_key(
    path: Path, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    running: list[RemoteHost | None] = [
        RemoteHost(
            writer=writer,
            saga_path=path,
            identity=identity,
            limits=Limits(max_strikes=12, max_per_address=12),
        )
    ]
    assert running[0] is not None
    running[0].add_player("ana", "player", PASSCODE)
    vault = DeviceVault(MemoryStore())

    try:
        with SeatClient(vault=vault, opener=_wire_opener(lambda: running[0])) as client:
            invite = running[0].issue_invite("ana", "https://saga.example.org")
            polled = client.redeem(invite, "Laptop")
            running[0].approve_computer(only_request(running[0]).computer_id)
            client.poll_join_status(
                "https://saga.example.org", identity.pin, polled.saga_id
            )
            cred = vault.load(identity.pin, polled.saga_id)
            assert cred is not None
            vault.save(identity.pin, "other-saga", cred)
            with pytest.raises(OtherSagaError):
                client.sign_in(
                    "https://saga.example.org", identity.pin, "other-saga", PASSCODE
                )

            with pytest.raises(LockedOutError) as locked:
                client.sign_in(
                    "https://saga.example.org",
                    identity.pin,
                    polled.saga_id,
                    "definitely-the-wrong-passcode",
                )
            assert locked.value.wait_seconds >= 2

        # Protocol version mismatch against the real RemoteHost (redeem and sign-in).
        for version, expected_older in (
            (PROTOCOL_VERSION - 1, "seat"),
            (PROTOCOL_VERSION + 1, "host"),
        ):
            with SeatClient(
                vault=vault,
                opener=_wire_opener(lambda: running[0]),
                protocol_version=version,
            ) as vclient:
                with pytest.raises(VersionMismatchError) as redeem_err:
                    vclient.redeem(
                        running[0].issue_invite("ana", "https://saga.example.org"),
                        "Versioned",
                    )
                with pytest.raises(VersionMismatchError) as sign_in_err:
                    vclient.sign_in(
                        "https://saga.example.org",
                        identity.pin,
                        polled.saga_id,
                        PASSCODE,
                    )
                assert (
                    redeem_err.value.older == expected_older == sign_in_err.value.older
                )

        # Host key rotation while disconnected stops reconnect retries immediately.
        ended = threading.Event()
        lost = threading.Event()
        attempts = 0
        running[0].stop()
        running[0] = RemoteHost(
            writer=writer,
            saga_path=path,
            identity=identity,
            limits=Limits(max_strikes=12, max_per_address=12),
        )
        base_opener = _wire_opener(lambda: running[0])

        async def counting_opener(url: str) -> Wire:
            nonlocal attempts
            attempts += 1
            return await base_opener(url)

        with SeatClient(
            vault=vault,
            opener=counting_opener,
            callbacks=ClientCallbacks(
                on_connection_lost=lost.set,
                on_ended=lambda _m: ended.set(),
            ),
            backoff_base=0.02,
            backoff_max=0.05,
        ) as rclient:
            rclient.sign_in(
                "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
            )
            running[0].stop()
            running[0] = None
            assert lost.wait(timeout=3.0)
            running[0] = RemoteHost(
                writer=writer,
                saga_path=path,
                identity=new_identity(),
                limits=Limits(max_strikes=12, max_per_address=12),
            )
            assert ended.wait(timeout=3.0)
            assert not rclient.signed_in
            assert not rclient.has_derived_key
            settled = attempts
            time.sleep(0.08)
            assert attempts == settled
    finally:
        if running[0] is not None:
            running[0].stop()


def test_client_passcode_change_and_forgotten_passcode_flows(
    path: Path, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    running: list[RemoteHost | None] = [None]
    host0 = _restart_host(running, path, writer, identity)
    host0.add_player("ana", "player", PASSCODE)
    vault_a, vault_b = DeviceVault(MemoryStore()), DeviceVault(MemoryStore())
    try:
        saga_id = _enroll_computer(running, identity.pin, vault_a, "Laptop")
        _enroll_computer(running, identity.pin, vault_b, "Desktop")

        with SeatClient(vault=vault_a, opener=_wire_opener(lambda: running[0])) as c:
            c.request_reset("https://saga.example.org", identity.pin, saga_id)
            assert host0.registry.pending_resets() == ("ana",)

        reconnected_a, signed_out_b = threading.Event(), threading.Event()
        with (
            SeatClient(
                vault=vault_a,
                opener=_wire_opener(lambda: running[0]),
                callbacks=ClientCallbacks(
                    on_reconnected=lambda _v, _r: reconnected_a.set()
                ),
                backoff_base=0.02,
                backoff_max=0.05,
            ) as client_a,
            SeatClient(
                vault=vault_b,
                opener=_wire_opener(lambda: running[0]),
                callbacks=ClientCallbacks(on_signed_out=lambda _m: signed_out_b.set()),
                backoff_base=0.02,
                backoff_max=0.05,
            ) as client_b,
        ):
            client_a.sign_in(
                "https://saga.example.org", identity.pin, saga_id, PASSCODE
            )
            assert host0.registry.pending_resets() == ()
            client_b.sign_in(
                "https://saga.example.org", identity.pin, saga_id, PASSCODE
            )

            new_pass = "criamon-walks-the-enigma"
            client_a.change_passcode(PASSCODE, new_pass)
            assert signed_out_b.wait(timeout=3.0)
            assert not client_b.signed_in and not client_b.has_derived_key

            _restart_host(running, path, writer, identity)
            assert reconnected_a.wait(timeout=5.0) and client_a.signed_in

        # Passcode changed while disconnected -> salt mismatch signs out on reconnect.
        signed_out_c = threading.Event()
        with SeatClient(
            vault=vault_a,
            opener=_wire_opener(lambda: running[0]),
            callbacks=ClientCallbacks(on_signed_out=lambda _m: signed_out_c.set()),
            backoff_base=0.02,
            backoff_max=0.05,
        ) as client_c:
            client_c.sign_in(
                "https://saga.example.org", identity.pin, saga_id, new_pass
            )
            host_after = _restart_host(running, path, writer, identity)
            third_pass = "merinita-guards-the-glade"
            host_after.set_passcode("ana", third_pass)
            assert signed_out_c.wait(timeout=5.0) and not client_c.has_derived_key

        # Offline change_passcode_with_sign_in works without an open session.
        fourth_pass = "bonisagus-keeps-the-library"
        with SeatClient(vault=vault_b, opener=_wire_opener(lambda: running[0])) as off:
            off.change_passcode_with_sign_in(
                "https://saga.example.org",
                identity.pin,
                saga_id,
                third_pass,
                fourth_pass,
            )
        with SeatClient(
            vault=vault_b, opener=_wire_opener(lambda: running[0])
        ) as verify:
            assert (
                verify.sign_in(
                    "https://saga.example.org", identity.pin, saga_id, fourth_pass
                ).seat_id
                == "ana"
            )
    finally:
        if running[0] is not None:
            running[0].stop()


def test_client_approval_while_closed_and_rejected_or_lapsed_requests(
    path: Path, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    now = [1_700_000_000.0]
    remote = RemoteHost(
        writer=writer,
        saga_path=path,
        identity=identity,
        limits=Limits(max_strikes=12, max_per_address=12, connects_per_window=30),
        wall_clock=lambda: now[0],
    )
    try:
        remote.add_player("ana", "player", PASSCODE)
        vault = DeviceVault(MemoryStore())

        invite_once = remote.issue_invite("ana", "https://saga.example.org")
        with SeatClient(vault=vault, opener=_wire_opener(lambda: remote)) as first:
            polled = first.redeem(invite_once, "Laptop")
            with pytest.raises(InviteRefusedError):
                first.redeem(invite_once, "Replay")

        with (
            SeatClient(vault=vault, opener=_wire_opener(lambda: remote)) as second,
            pytest.raises(StillWaitingError) as waiting,
        ):
            second.sign_in(
                "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
            )
        assert waiting.value.words == polled.words

        remote.approve_computer(only_request(remote).computer_id)
        with SeatClient(vault=vault, opener=_wire_opener(lambda: remote)) as third:
            signed = third.sign_in(
                "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
            )
            assert signed.seat_id == "ana"
        assert vault.load(identity.pin, polled.saga_id) is not None
        assert vault.load_pending(identity.pin, polled.saga_id) is None

        # Rejoin after revoke while closed promotes the new pending seat over the dead active one.
        remote.revoke_seat("ana")
        rejoin_invite = remote.issue_invite("ana", "https://saga.example.org")
        with SeatClient(vault=vault, opener=_wire_opener(lambda: remote)) as rejoin:
            rejoin_polled = rejoin.redeem(rejoin_invite, "Laptop Rejoined")
        with (
            SeatClient(vault=vault, opener=_wire_opener(lambda: remote)) as wait_chk,
            pytest.raises(StillWaitingError) as wait_again,
        ):
            wait_chk.sign_in(
                "https://saga.example.org",
                identity.pin,
                rejoin_polled.saga_id,
                PASSCODE,
            )
        assert wait_again.value.words == rejoin_polled.words
        remote.approve_computer(only_request(remote).computer_id)
        with SeatClient(vault=vault, opener=_wire_opener(lambda: remote)) as after_rev:
            assert (
                after_rev.sign_in(
                    "https://saga.example.org",
                    identity.pin,
                    rejoin_polled.saga_id,
                    PASSCODE,
                ).seat_id
                == "ana"
            )

        # Rejected request while closed clears pending and raises SeatEndedError.
        vault_rej = DeviceVault(MemoryStore())
        with SeatClient(vault=vault_rej, opener=_wire_opener(lambda: remote)) as c:
            p = c.redeem(
                remote.issue_invite("ana", "https://saga.example.org"), "Tablet"
            )
        remote.reject_computer(only_request(remote).computer_id)
        with (
            SeatClient(vault=vault_rej, opener=_wire_opener(lambda: remote)) as c2,
            pytest.raises(SeatEndedError),
        ):
            c2.sign_in("https://saga.example.org", identity.pin, p.saga_id, PASSCODE)
        assert vault_rej.load_pending(identity.pin, p.saga_id) is None

        # Wall-clock lapsed join request while closed clears pending and raises SeatEndedError.
        vault_lapse = DeviceVault(MemoryStore())
        expiring_invite = remote.issue_invite("ana", "https://saga.example.org")
        with SeatClient(vault=vault_lapse, opener=_wire_opener(lambda: remote)) as c3:
            p_lapse = c3.redeem(
                remote.issue_invite("ana", "https://saga.example.org"), "Lapsing"
            )
        now[0] += 25 * 3600
        with (
            SeatClient(vault=vault_lapse, opener=_wire_opener(lambda: remote)) as c4,
            pytest.raises(SeatEndedError),
        ):
            c4.sign_in(
                "https://saga.example.org", identity.pin, p_lapse.saga_id, PASSCODE
            )
        assert vault_lapse.load_pending(identity.pin, p_lapse.saga_id) is None

        # Wall-clock expired Invite is refused before enrolling.
        with (
            SeatClient(vault=vault_lapse, opener=_wire_opener(lambda: remote)) as c5,
            pytest.raises(InviteRefusedError),
        ):
            c5.redeem(expiring_invite, "Too Late")
    finally:
        remote.stop()


def _assert_keepalive_and_backoff_growth(identity: ident.HostIdentity) -> None:
    """Keep-alive sends get_view when quiet, survives `unavailable`, reconnects
    on send drop, and grows exponential back-off between failed attempts."""
    valid_view: dict[str, Any] = {
        "change_counter": 1,
        "info": {"name": "Durenmar", "year": 1220, "season": "Spring"},
        "records": [],
        "pictures": [],
        "diary": [],
    }
    keepalive_seen = threading.Event()
    reconnected = threading.Event()
    conn_times: list[float] = []
    attempt_no = 0
    ctx = server_context(identity)

    async def keepalive_opener(_url: str) -> Wire:
        nonlocal attempt_no
        attempt_no += 1
        conn_times.append(time.monotonic())
        if attempt_no in (2, 3):
            raise ConnectionRefusedError("Host restarting")
        loop = asyncio.get_running_loop()
        to_client: asyncio.Queue[bytes | None] = asyncio.Queue()
        to_server: asyncio.Queue[bytes | None] = asyncio.Queue()
        client_wire = LoopPipe(to_server, loop, to_client)
        server_wire = LoopPipe(to_client, loop, to_server)

        async def _serve(n: int) -> None:
            try:
                ch = await SecureChannel.accept(server_wire, ctx)
                await _scripted_signed_in_handshake(
                    valid_view,
                    lambda c: _handle_keepalive_peer(
                        c, n, valid_view, keepalive_seen, server_wire
                    ),
                )(ch)
                await ch.close()
            except ChannelError, OSError, asyncio.CancelledError:
                return
            finally:
                server_wire.close_peer()

        loop.create_task(_serve(attempt_no))
        return client_wire

    kvault = DeviceVault(MemoryStore())
    kvault.save(identity.pin, "s-ka", StoredCredential(credential="tok", seat_id="ana"))
    with SeatClient(
        vault=kvault,
        opener=keepalive_opener,
        callbacks=ClientCallbacks(on_reconnected=lambda _v, _r: reconnected.set()),
        keepalive_interval=0.04,
        backoff_base=0.03,
        backoff_max=0.2,
    ) as kclient:
        kclient.sign_in("https://saga.example.org", identity.pin, "s-ka", PASSCODE)
        assert keepalive_seen.wait(timeout=3.0)
        assert reconnected.wait(timeout=3.0)
        assert kclient.signed_in
    assert len(conn_times) >= 4
    assert (conn_times[3] - conn_times[2]) > (conn_times[2] - conn_times[1]) * 1.4


async def _handle_keepalive_peer(
    ch: SecureChannel,
    attempt_no: int,
    valid_view: dict[str, Any],
    keepalive_seen: threading.Event,
    server_wire: LoopPipe,
) -> None:
    if attempt_no != 1:
        await asyncio.sleep(0.5)
        return
    req1 = json.loads((await ch.receive()).decode("utf-8"))
    assert req1["type"] == "get_view"
    await ch.send(
        json.dumps(
            {
                "type": "error",
                "code": "unavailable",
                "message": "Busy.",
                "request_id": req1["request_id"],
            }
        ).encode()
    )
    req2 = json.loads((await ch.receive()).decode("utf-8"))
    assert req2["type"] == "get_view"
    keepalive_seen.set()
    await ch.send(
        json.dumps(
            {"type": "view", "request_id": req2["request_id"], "view": valid_view}
        ).encode()
    )
    server_wire.close_peer()


def test_waiting_polls_reuse_connection_and_keepalive_handles_transient_faults(
    path: Path, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    # Default Limits() allows only 12 connections per minute; 15 polls must fit on 1.
    remote = RemoteHost(writer=writer, saga_path=path, identity=identity)
    try:
        remote.add_player("ana", "player", PASSCODE)
        opened = 0
        base_opener = _wire_opener(lambda: remote)

        async def counting_opener(url: str) -> Wire:
            nonlocal opened
            opened += 1
            return await base_opener(url)

        vault = DeviceVault(MemoryStore())
        with SeatClient(vault=vault, opener=counting_opener) as client:
            polled = client.redeem(
                remote.issue_invite("ana", "https://saga.example.org"), "Laptop"
            )
            for _ in range(15):
                assert (
                    client.poll_join_status(
                        "https://saga.example.org", identity.pin, polled.saga_id
                    ).status
                    == "waiting"
                )
            assert opened == 1
            remote.approve_computer(only_request(remote).computer_id)
            assert (
                client.poll_join_status(
                    "https://saga.example.org", identity.pin, polled.saga_id
                ).status
                == "approved"
            )
            assert (
                client.sign_in(
                    "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
                ).seat_id
                == "ana"
            )
    finally:
        remote.stop()

    _assert_keepalive_and_backoff_growth(identity)


def test_client_connects_over_real_localhost_websocket(
    path: Path, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    remote = RemoteHost(
        writer=writer,
        saga_path=path,
        identity=identity,
        limits=Limits(max_strikes=12, max_per_address=12),
    )
    try:
        port = remote.start_websocket("127.0.0.1", 0)
        address = f"http://127.0.0.1:{port}"
        remote.add_player("ana", "player", PASSCODE)
        invite = remote.issue_invite("ana", address)
        pushed = threading.Event()
        vault = DeviceVault(MemoryStore())
        with SeatClient(
            vault=vault,
            callbacks=ClientCallbacks(
                on_view=lambda v, _r: (
                    pushed.set()
                    if any(c.name == "Fengheld" for c in v.covenants)
                    else None
                )
            ),
        ) as client:
            polled = client.redeem(invite, "Study")
            assert polled.status == "waiting"
            remote.approve_computer(only_request(remote).computer_id)
            assert (
                client.poll_join_status(address, identity.pin, polled.saga_id).status
                == "approved"
            )
            signed = client.sign_in(address, identity.pin, polled.saga_id, PASSCODE)
            assert signed.view.info.name == "Durenmar"
            res = writer.submit(
                Create(
                    actor=Desk(),
                    record=Covenant(id="", name="Fengheld", known=True),
                    words="Founded Fengheld.",
                )
            ).result(timeout=5)
            assert isinstance(res, Applied)
            assert pushed.wait(timeout=5.0)
        with SagaReader.open(path) as reader:
            assert any(s.record.name == "Fengheld" for s in reader.find(Covenant))
    finally:
        remote.stop()
