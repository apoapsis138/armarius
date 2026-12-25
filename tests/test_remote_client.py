"""Player-side Remote seat client at the Wire seam: threat-model refusals,
keychain credential storage, in-memory derived key, joined-saga settings,
host restart auto-reconnect, passcode management, and real WebSocket I/O."""

from __future__ import annotations

import asyncio
import base64
import json
import threading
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
from armarius.remote.protocol import ChunkMsg
from armarius.remote.secure import (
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
        async def send(self, _data: bytes) -> None:
            pass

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
        pytest.raises(NoKeychainError),
    ):
        client.redeem(invite, "Laptop")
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
        updated = update_joined_address(
            polled.saga_id, identity.pin, "https://new.example.org"
        )
        assert updated is not None and updated.address == "https://new.example.org"
        forget_joined_saga(polled.saga_id, identity.pin)
        assert listed_joined_sagas() == []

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

    callbacks = ClientCallbacks(
        on_view=_on_view,
        on_connection_lost=lost_ev.set,
        on_reconnected=lambda _v, _r: reconnected_ev.set(),
        on_ended=lambda msg: (ended_reasons.append(msg), ended_ev.set()),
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
            # Wrong saga_id at the same address -> OtherSagaError.
            cred = vault.load(identity.pin, polled.saga_id)
            assert cred is not None
            vault.save(identity.pin, "other-saga", cred)
            with pytest.raises(OtherSagaError):
                client.sign_in(
                    "https://saga.example.org", identity.pin, "other-saga", PASSCODE
                )

            # Wrong passcode -> LockedOutError with wait_seconds.
            with pytest.raises(LockedOutError) as locked:
                client.sign_in(
                    "https://saga.example.org",
                    identity.pin,
                    polled.saga_id,
                    "definitely-the-wrong-passcode",
                )
            assert locked.value.wait_seconds >= 2

        # Protocol version mismatch ("seat" older and "host" older).
        for older_side in ("seat", "host"):

            async def _version_err(ch: SecureChannel, side: str = older_side) -> None:
                await ch.receive()
                await ch.send(
                    json.dumps(
                        {
                            "type": "error",
                            "code": "other_version",
                            "message": f"{side} is older",
                            "older": side,
                        }
                    ).encode()
                )

            with (
                SeatClient(
                    vault=vault, opener=_scripted_opener(identity, _version_err)
                ) as vclient,
                pytest.raises(VersionMismatchError) as verr,
            ):
                vclient.sign_in(
                    "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
                )
            assert verr.value.older == older_side

        # Rotated host key stops reconnect retries and calls on_ended.
        ended = threading.Event()
        running[0].stop()
        running[0] = RemoteHost(
            writer=writer,
            saga_path=path,
            identity=identity,
            limits=Limits(max_strikes=12, max_per_address=12),
        )
        with SeatClient(
            vault=vault,
            opener=_wire_opener(lambda: running[0]),
            callbacks=ClientCallbacks(on_ended=lambda _m: ended.set()),
            backoff_base=0.02,
            backoff_max=0.05,
        ) as rclient:
            rclient.sign_in(
                "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
            )
            running[0].rotate_host_key(new_identity())
            assert ended.wait(timeout=3.0)
            assert not rclient.signed_in
            assert not rclient.has_derived_key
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
    host: RemoteHost, identity: ident.HostIdentity
) -> None:
    host.add_player("ana", "player", PASSCODE)
    vault = DeviceVault(MemoryStore())

    # 1. Redeem, close client, try signing in while still waiting -> StillWaitingError.
    with SeatClient(vault=vault, opener=_wire_opener(lambda: host)) as first:
        polled = first.redeem(
            host.issue_invite("ana", "https://saga.example.org"), "Laptop"
        )
    with (
        SeatClient(vault=vault, opener=_wire_opener(lambda: host)) as second,
        pytest.raises(StillWaitingError) as waiting,
    ):
        second.sign_in(
            "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
        )
    assert waiting.value.words == polled.words

    # 2. Storyguide approves while player's app is closed -> next sign_in promotes & succeeds!
    host.approve_computer(only_request(host).computer_id)
    with SeatClient(vault=vault, opener=_wire_opener(lambda: host)) as third:
        signed = third.sign_in(
            "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
        )
        assert signed.seat_id == "ana"
    assert vault.load(identity.pin, polled.saga_id) is not None
    assert vault.load_pending(identity.pin, polled.saga_id) is None

    # 3. Rejected request while closed -> clears pending and raises SeatEndedError.
    vault_rej = DeviceVault(MemoryStore())
    with SeatClient(vault=vault_rej, opener=_wire_opener(lambda: host)) as c:
        p = c.redeem(host.issue_invite("ana", "https://saga.example.org"), "Tablet")
    host.reject_computer(only_request(host).computer_id)
    with (
        SeatClient(vault=vault_rej, opener=_wire_opener(lambda: host)) as c2,
        pytest.raises(SeatEndedError),
    ):
        c2.sign_in("https://saga.example.org", identity.pin, p.saga_id, PASSCODE)
    assert vault_rej.load_pending(identity.pin, p.saga_id) is None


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
