"""Player-side Remote seat client session flows over real RemoteHost and
localhost WebSocket: host restart auto-reconnect, keep-alive, lockout,
protocol version mismatch, rotated key, passcode management, approval while
closed, wall-clock expiry/lapse, and waiting-poll connection reuse."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from seat_kit import PASSCODE, LoopPipe, new_identity, only_request
from test_remote_client import scripted_signed_in_handshake, wire_opener

from armarius.catalog import Catalog
from armarius.commands import Applied, Create, Desk, SingleWriter
from armarius.port import SagaView
from armarius.port.pages import Page, PageAsk
from armarius.records import Covenant
from armarius.remote import identity as ident
from armarius.remote.client import (
    MOST_ASKED,
    ClientCallbacks,
    DeviceVault,
    HostUnreachableError,
    InviteRefusedError,
    LockedOutError,
    OtherSagaError,
    SeatClient,
    SeatClientError,
    SeatEndedError,
    StillWaitingError,
    StoredCredential,
    VersionMismatchError,
    new_request_id,
)
from armarius.remote.host import RemoteHost
from armarius.remote.identity import MemoryStore, NoKeychainError
from armarius.remote.invites import Passcode
from armarius.remote.limits import Limits
from armarius.remote.page_asks import Answering, Asking, SubmitForm, TurnedDown
from armarius.remote.protocol import PROTOCOL_VERSION
from armarius.remote.registry import Challenge, SeatState
from armarius.remote.secure import ChannelError, SecureChannel, Wire, server_context
from armarius.store import SagaReader, SagaReads


@pytest.fixture
def identity() -> ident.HostIdentity:
    return new_identity()


def _enroll_computer(
    running: list[RemoteHost | None],
    pin: str,
    vault: DeviceVault,
    name: str,
) -> str:
    host = running[0]
    assert host is not None
    with SeatClient(vault=vault, opener=wire_opener(lambda: running[0])) as client:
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
    before_serving: Callable[[RemoteHost], None] | None = None,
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
    if before_serving is not None:
        before_serving(restarted)
    running[0] = restarted
    return restarted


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
        opener=wire_opener(lambda: running[0]),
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
        if any(c.name == "Crintera" for c in view.records_of(Covenant)):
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
            opener=wire_opener(lambda: running[0]),
            callbacks=callbacks,
            backoff_base=0.02,
            backoff_max=0.05,
            keepalive_interval=0.15,
        ) as client:
            signed = client.sign_in(
                "https://saga.example.org", identity.pin, saga_id, PASSCODE
            )
            assert signed.seat_id == "ana" and client.has_derived_key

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
            opener=wire_opener(lambda: running[0]),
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
        with SeatClient(vault=vault, opener=wire_opener(lambda: running[0])) as client:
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

        for version, expected_older in (
            (PROTOCOL_VERSION - 1, "seat"),
            (PROTOCOL_VERSION + 1, "host"),
        ):
            with SeatClient(
                vault=vault,
                opener=wire_opener(lambda: running[0]),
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
        base_opener = wire_opener(lambda: running[0])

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

        with SeatClient(vault=vault_a, opener=wire_opener(lambda: running[0])) as c:
            c.request_reset("https://saga.example.org", identity.pin, saga_id)
            assert host0.registry.pending_resets() == ("ana",)

        reconnected_a, signed_out_b = threading.Event(), threading.Event()
        with (
            SeatClient(
                vault=vault_a,
                opener=wire_opener(lambda: running[0]),
                callbacks=ClientCallbacks(
                    on_reconnected=lambda _v, _r: reconnected_a.set()
                ),
                backoff_base=0.02,
                backoff_max=0.05,
            ) as client_a,
            SeatClient(
                vault=vault_b,
                opener=wire_opener(lambda: running[0]),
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

        reconnected_c, signed_out_c = threading.Event(), threading.Event()
        with SeatClient(
            vault=vault_a,
            opener=wire_opener(lambda: running[0]),
            callbacks=ClientCallbacks(
                on_reconnected=lambda _v, _r: reconnected_c.set(),
                on_signed_out=lambda _m: signed_out_c.set(),
            ),
            backoff_base=0.02,
            backoff_max=0.05,
        ) as client_c:
            client_c.sign_in(
                "https://saga.example.org", identity.pin, saga_id, new_pass
            )
            host_after = _restart_host(running, path, writer, identity)
            third_pass = "merinita-guards-the-glade"
            # Signed in again first, so this is a change under a live sign-in.
            assert reconnected_c.wait(timeout=5.0)
            host_after.set_passcode("ana", third_pass)
            assert signed_out_c.wait(timeout=5.0) and not client_c.has_derived_key

        fourth_pass = "bonisagus-keeps-the-library"
        with SeatClient(vault=vault_b, opener=wire_opener(lambda: running[0])) as off:
            off.change_passcode_with_sign_in(
                "https://saga.example.org",
                identity.pin,
                saga_id,
                third_pass,
                fourth_pass,
            )
        with SeatClient(
            vault=vault_b, opener=wire_opener(lambda: running[0])
        ) as verify:
            assert (
                verify.sign_in(
                    "https://saga.example.org", identity.pin, saga_id, fourth_pass
                ).seat_id
                == "ana"
            )

        def _change_before_the_proof(host: RemoteHost) -> None:
            prove = host.registry.finish_sign_in

            def _prove(challenge: Challenge, proof: str) -> SeatState:
                host.registry.set_passcode("ana", Passcode.of(PASSCODE))
                return prove(challenge, proof)

            host.registry.finish_sign_in = _prove  # type: ignore[method-assign]

        signed_out_d = threading.Event()
        with SeatClient(
            vault=vault_b,
            opener=wire_opener(lambda: running[0]),
            callbacks=ClientCallbacks(on_signed_out=lambda _m: signed_out_d.set()),
            backoff_base=0.02,
            backoff_max=0.05,
        ) as client_d:
            client_d.sign_in(
                "https://saga.example.org", identity.pin, saga_id, fourth_pass
            )
            _restart_host(running, path, writer, identity, _change_before_the_proof)
            assert signed_out_d.wait(timeout=5.0) and not client_d.has_derived_key
    finally:
        if running[0] is not None:
            running[0].stop()


def _assert_rejoin_after_revoke_at_new_address(
    remote: RemoteHost, identity: ident.HostIdentity, vault: DeviceVault
) -> None:
    remote.revoke_seat("ana")
    rejoin_invite = remote.issue_invite("ana", "https://new-host.example.org")
    base_open = wire_opener(lambda: remote)

    async def only_new_url(url: str) -> Wire:
        if "new-host.example.org" not in url:
            raise ConnectionRefusedError("Old address is dead.")
        return await base_open(url)

    with SeatClient(vault=vault, opener=only_new_url) as rejoin:
        rejoin_polled = rejoin.redeem(rejoin_invite, "Laptop Rejoined")
    with (
        SeatClient(vault=vault, opener=only_new_url) as wait_chk,
        pytest.raises(StillWaitingError) as wait_again,
    ):
        wait_chk.sign_in(
            "https://saga.example.org", identity.pin, rejoin_polled.saga_id, PASSCODE
        )
    assert wait_again.value.words == rejoin_polled.words
    remote.approve_computer(only_request(remote).computer_id)
    # Promoting via request_reset then signing in via stale old URL still reaches new URL.
    with SeatClient(vault=vault, opener=only_new_url) as reset_client:
        reset_client.request_reset(
            "https://saga.example.org", identity.pin, rejoin_polled.saga_id
        )
    with SeatClient(vault=vault, opener=only_new_url) as after_rev:
        assert (
            after_rev.sign_in(
                "https://saga.example.org",
                identity.pin,
                rejoin_polled.saga_id,
                PASSCODE,
            ).seat_id
            == "ana"
        )
        assert after_rev.address == "https://new-host.example.org"

    # Pasted replacement address works even while a pending credential holds an older dead URL.
    vault_moved = DeviceVault(MemoryStore())
    moved_invite = remote.issue_invite("ana", "https://dead-a.example.org")
    with SeatClient(vault=vault_moved, opener=wire_opener(lambda: remote)) as c_a:
        p_moved = c_a.redeem(moved_invite, "Moved")
    remote.approve_computer(only_request(remote).computer_id)

    async def only_b_url(url: str) -> Wire:
        if "live-b.example.org" not in url:
            raise ConnectionRefusedError("A is dead.")
        return await base_open(url)

    with SeatClient(vault=vault_moved, opener=only_b_url) as c_b:
        assert (
            c_b.sign_in(
                "https://live-b.example.org", identity.pin, p_moved.saga_id, PASSCODE
            ).seat_id
            == "ana"
        )
        assert c_b.address == "https://live-b.example.org"

    # Best-effort address save never fails an already-committed operation on read-only keychain.
    ro_store = MemoryStore()
    ro_vault = DeviceVault(ro_store)
    ro_vault.save(
        identity.pin,
        p_moved.saga_id,
        vault_moved.load(identity.pin, p_moved.saga_id) or StoredCredential("x", "ana"),
    )

    def _ro_set(_name: str, _value: str) -> None:
        raise NoKeychainError("Read-only keychain.")

    ro_store.set = _ro_set  # type: ignore[method-assign]
    with SeatClient(vault=ro_vault, opener=wire_opener(lambda: remote)) as c_ro:
        c_ro.request_reset(
            "https://other-live.example.org", identity.pin, p_moved.saga_id
        )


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
        with SeatClient(vault=vault, opener=wire_opener(lambda: remote)) as first:
            polled = first.redeem(invite_once, "Laptop")
            with pytest.raises(InviteRefusedError):
                first.redeem(invite_once, "Replay")

        with (
            SeatClient(vault=vault, opener=wire_opener(lambda: remote)) as second,
            pytest.raises(StillWaitingError) as waiting,
        ):
            second.sign_in(
                "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
            )
        assert waiting.value.words == polled.words

        remote.approve_computer(only_request(remote).computer_id)
        with SeatClient(vault=vault, opener=wire_opener(lambda: remote)) as third:
            signed = third.sign_in(
                "https://saga.example.org", identity.pin, polled.saga_id, PASSCODE
            )
            assert signed.seat_id == "ana"
        assert vault.load(identity.pin, polled.saga_id) is not None
        assert vault.load_pending(identity.pin, polled.saga_id) is None
        _assert_rejoin_after_revoke_at_new_address(remote, identity, vault)
        vault_rej = DeviceVault(MemoryStore())
        with SeatClient(vault=vault_rej, opener=wire_opener(lambda: remote)) as c:
            p = c.redeem(
                remote.issue_invite("ana", "https://saga.example.org"), "Tablet"
            )
        remote.reject_computer(only_request(remote).computer_id)
        with (
            SeatClient(vault=vault_rej, opener=wire_opener(lambda: remote)) as c2,
            pytest.raises(SeatEndedError),
        ):
            c2.sign_in("https://saga.example.org", identity.pin, p.saga_id, PASSCODE)
        assert vault_rej.load_pending(identity.pin, p.saga_id) is None

        vault_lapse = DeviceVault(MemoryStore())
        expiring_invite = remote.issue_invite("ana", "https://saga.example.org")
        with SeatClient(vault=vault_lapse, opener=wire_opener(lambda: remote)) as c3:
            p_lapse = c3.redeem(
                remote.issue_invite("ana", "https://saga.example.org"), "Lapsing"
            )
        now[0] += 25 * 3600
        with (
            SeatClient(vault=vault_lapse, opener=wire_opener(lambda: remote)) as c4,
            pytest.raises(SeatEndedError),
        ):
            c4.sign_in(
                "https://saga.example.org", identity.pin, p_lapse.saga_id, PASSCODE
            )
        assert vault_lapse.load_pending(identity.pin, p_lapse.saga_id) is None

        with (
            SeatClient(vault=vault_lapse, opener=wire_opener(lambda: remote)) as c5,
            pytest.raises(InviteRefusedError),
        ):
            c5.redeem(expiring_invite, "Too Late")
    finally:
        remote.stop()


def _assert_keepalive_and_backoff_growth(identity: ident.HostIdentity) -> None:
    valid_view: dict[str, Any] = {
        "change_counter": 1,
        "info": {"name": "Durenmar", "date": {"year": 1220, "month": 3, "day": 1}},
        "records": [],
        "pictures": [],
        "diary": [],
    }
    keepalive_seen = threading.Event()
    reconnected = threading.Event()
    waits: list[float] = []
    server_tasks: list[asyncio.Task[None]] = []
    attempt_no = 0

    async def record_wait(delay: float) -> None:
        waits.append(delay)

    ctx = server_context(identity)

    async def keepalive_opener(_url: str) -> Wire:
        nonlocal attempt_no
        attempt_no += 1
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
                await scripted_signed_in_handshake(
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

        server_tasks.append(loop.create_task(_serve(attempt_no)))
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
        wait=record_wait,
    ) as kclient:
        kclient.sign_in("https://saga.example.org", identity.pin, "s-ka", PASSCODE)
        assert keepalive_seen.wait(timeout=3.0)
        assert reconnected.wait(timeout=3.0)
        assert kclient.signed_in
    assert attempt_no >= 4
    # The waits asked for: how long each took is the computer's to say.
    assert waits[:3] == [0.03, 0.06, 0.12]


async def _handle_keepalive_peer(
    ch: SecureChannel,
    attempt_no: int,
    valid_view: dict[str, Any],
    keepalive_seen: threading.Event,
    server_wire: LoopPipe,
) -> None:
    if attempt_no != 1:
        await asyncio.Event().wait()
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
    path: Path,
    writer: SingleWriter,
    identity: ident.HostIdentity,
) -> None:
    remote = RemoteHost(writer=writer, saga_path=path, identity=identity)
    try:
        remote.add_player("ana", "player", PASSCODE)
        opened = 0
        base_opener = wire_opener(lambda: remote)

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
                    if any(c.name == "Fengheld" for c in v.records_of(Covenant))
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


def test_client_asks_for_pages_and_says_whether_a_lost_one_was_sent(
    path: Path,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    running: list[RemoteHost | None] = [None]
    host = _restart_host(running, path, writer, identity)
    host.add_player("ana", "player", PASSCODE)
    vault = DeviceVault(MemoryStore())
    saga_id = _enroll_computer(running, identity.pin, vault, "Ana's laptop")
    lost, back = threading.Event(), threading.Event()
    callbacks = ClientCallbacks(
        on_connection_lost=lost.set, on_reconnected=lambda _v, _r: back.set()
    )
    with SeatClient(
        vault=vault,
        opener=wire_opener(lambda: running[0]),
        callbacks=callbacks,
        backoff_base=0.02,
        backoff_max=0.05,
    ) as client:

        def ask(asking: Asking) -> Answering:
            return client.ask_page(asking, new_request_id()).result(timeout=5)

        client.sign_in("https://saga.example.org", identity.pin, saga_id, PASSCODE)
        page = ask(PageAsk())
        assert isinstance(page, Page) and isinstance(page.view, SagaView)
        # More than the host reads is turned down here, and the session goes on.
        long = ask(SubmitForm(form_id="f-1", given={"notes": "é" * MOST_ASKED}))
        assert isinstance(long, TurnedDown) and long.again
        assert isinstance(ask(SubmitForm(form_id="f-1", given={})), TurnedDown)
        with pytest.raises(SeatClientError, match="Picture not available"):
            client.fetch_picture("nobody.png").result(timeout=5)

        reading, release = threading.Event(), threading.Event()
        catalog_for = writer.catalog_for

        def held(saga: SagaReads) -> Catalog:
            reading.set()
            release.wait(5)
            return catalog_for(saga)

        # The host is gone before it answers what it was sent.
        with monkeypatch.context() as patched:
            patched.setattr(writer, "catalog_for", held)
            asked = client.ask_page(PageAsk(), new_request_id())
            assert reading.wait(5)
            running[0] = None
            stopped = threading.Thread(target=host.stop)
            stopped.start()
            with pytest.raises(HostUnreachableError) as sent:
                asked.result(timeout=5)
            assert sent.value.after_send
            release.set()
            stopped.join(5)
        assert lost.wait(5)
        with pytest.raises(HostUnreachableError) as unsent:
            ask(PageAsk())
        assert not unsent.value.after_send

        host = _restart_host(running, path, writer, identity)
        assert back.wait(5)
        assert isinstance(ask(PageAsk()), Page)
        host.stop()
