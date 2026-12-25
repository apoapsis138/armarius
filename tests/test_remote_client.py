"""Player-side Remote seat client at the Wire seam: threat-model refusals,
keychain credential storage, in-memory derived key, joined-saga settings,
host restart auto-reconnect, and passcode management."""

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

from armarius.commands import SingleWriter
from armarius.remote import identity as ident
from armarius.remote.client import (
    MAX_ASSEMBLED_BYTES,
    ChunkAssembler,
    ClientCallbacks,
    DeviceVault,
    InviteRefusedError,
    SeatClient,
    SeatEndedError,
    UnreadableReply,
    decode_server_message,
    normalize_host_url,
    parse_remote_view,
)
from armarius.remote.host import RemoteHost
from armarius.remote.identity import MemoryStore, NoKeychainError
from armarius.remote.limits import Limits
from armarius.remote.protocol import ChunkMsg
from armarius.remote.secure import Wire
from armarius.settings import (
    JoinedSaga,
    forget_joined_saga,
    listed_joined_sagas,
    load_settings,
    remember_joined_saga,
    update_joined_address,
)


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


def test_client_refuses_host_to_seat_tampering_and_oversized_chunks() -> None:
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

    # Chunk assembly refusals: invalid total/index, conflicting total, bad base64,
    # too many open chunk buffers, total size breach.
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
    assert parsed.info.name == "Durenmar"
    assert len(parsed.covenants) == 1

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

        # Redeem with real pin, then try signing in with wrong pin -> SeatEndedError.
        invite = host.issue_invite("ana", "https://saga.example.org")
        polled = client.redeem(invite, "Laptop")
        assert polled.status == "waiting"
        host.approve_computer(only_request(host).computer_id)
        # Re-save credential under wrong_pin so sign_in attempts TLS against host.
        cred = vault.load(identity.pin, polled.saga_id)
        assert cred is not None
        vault.save(wrong_pin, polled.saga_id, cred)
        with pytest.raises(SeatEndedError):
            client.sign_in(
                "https://saga.example.org", wrong_pin, polled.saga_id, PASSCODE
            )


def test_no_keychain_refuses_before_spending_invite_and_keeps_secrets_off_disk(
    host: RemoteHost, identity: ident.HostIdentity
) -> None:
    host.add_player("ana", "player", PASSCODE)
    invite = host.issue_invite("ana", "https://saga.example.org")
    broken_vault = DeviceVault(_BrokenKeychain())
    with (
        SeatClient(vault=broken_vault, opener=_wire_opener(lambda: host)) as client,
        pytest.raises(NoKeychainError),
    ):
        client.redeem(invite, "Laptop")
    # Invite was NOT spent: a client with a working keychain can still redeem it.
    assert host.registry.join_requests() == ()
    working_store = MemoryStore()
    working_vault = DeviceVault(working_store)
    with SeatClient(vault=working_vault, opener=_wire_opener(lambda: host)) as client:
        polled = client.redeem(invite, "Laptop")
        assert polled.status == "waiting"
        host.approve_computer(only_request(host).computer_id)
        signed = client.sign_in(
            "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
        )
        assert signed.seat_id == "ana"
        assert client.has_derived_key
        # Derived key is excluded from repr and never written to app_settings.json.
        assert PASSCODE not in repr(client)
        cred = working_vault.load(identity.pin, polled.saga_id)
        assert cred is not None
        assert cred.credential not in repr(client)

        remember_joined_saga(
            JoinedSaga(
                saga_id=polled.saga_id,
                name=signed.view.info.name,
                address="https://saga.example.org",
                pin=identity.pin,
            )
        )
        raw_settings = json.dumps(load_settings())
        assert cred.credential not in raw_settings
        assert PASSCODE not in raw_settings
        assert listed_joined_sagas() == [
            JoinedSaga(
                saga_id=polled.saga_id,
                name="Durenmar",
                address="https://saga.example.org",
                pin=identity.pin,
            )
        ]
        updated = update_joined_address(
            polled.saga_id, identity.pin, "https://new.example.org"
        )
        assert updated is not None and updated.address == "https://new.example.org"
        forget_joined_saga(polled.saga_id, identity.pin)
        assert listed_joined_sagas() == []


def test_client_reconnects_after_host_restart_and_clears_key_on_refusals(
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
    invite = running[0].issue_invite("ana", "https://saga.example.org")

    lost_ev = threading.Event()
    reconnected_ev = threading.Event()
    ended_ev = threading.Event()
    views: list[int] = []
    ended_reasons: list[str] = []

    callbacks = ClientCallbacks(
        on_view=lambda view, _role: views.append(view.change_counter),
        on_connection_lost=lost_ev.set,
        on_reconnected=lambda view, _role: (
            views.append(view.change_counter),
            reconnected_ev.set(),
        ),
        on_ended=lambda msg: (ended_reasons.append(msg), ended_ev.set()),
    )
    vault = DeviceVault(MemoryStore())
    try:
        with SeatClient(
            vault=vault,
            opener=_wire_opener(lambda: running[0]),
            callbacks=callbacks,
            backoff_base=0.02,
            backoff_max=0.05,
        ) as client:
            polled = client.redeem(invite, "Ana's laptop")
            assert polled.status == "waiting"
            assert len(polled.words) == 3
            assert running[0] is not None
            running[0].approve_computer(only_request(running[0]).computer_id)
            approved = client.poll_join_status(
                "https://saga.example.org", identity.pin, polled.saga_id
            )
            assert approved.status == "approved"
            signed = client.sign_in(
                "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
            )
            assert signed.seat_id == "ana"
            assert client.has_derived_key

            # Stop the host -> client detects lost connection and backs off.
            running[0].stop()
            running[0] = None
            assert lost_ev.wait(timeout=3.0)
            assert client.has_derived_key  # kept in memory for reconnect

            # Restart the host on the same saga file + same host key.
            running[0] = RemoteHost(
                writer=writer,
                saga_path=path,
                identity=identity,
                limits=Limits(max_strikes=12, max_per_address=12),
            )
            assert reconnected_ev.wait(timeout=5.0)
            assert client.signed_in

            # Now revoke Ana -> refusal stops retries and clears view & derived key.
            running[0].revoke_seat("ana")
            assert ended_ev.wait(timeout=3.0)
            assert ended_reasons
            assert not client.signed_in
            assert client.view is None
            assert not client.has_derived_key
    finally:
        if running[0] is not None:
            running[0].stop()
