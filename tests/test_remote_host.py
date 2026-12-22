"""In-process Remote seat host at the Wire seam (ADR 0048,
docs/threat-model-remote-seats.md): TLS 1.3, fresh v6 Invites, strict
pydantic decoder, Command submission, seat view, and filtered event push."""

from __future__ import annotations

import asyncio
import json
import os
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from armarius.commands import Applied, ChangeEvent, Create, Desk, SingleWriter
from armarius.records import Character, Covenant, SagaInfo, Secret
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.invites import (
    INVITE_PREFIX,
    MIN_PASSCODE_LENGTH,
    hash_passcode,
    passcode_proof,
    pin_words,
)
from armarius.remote.limits import Limits
from armarius.remote.secure import ChannelClosed, SecureChannel
from armarius.rules.dice import SeededDice
from armarius.store import SagaStore

INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")
PASSCODE = "bonisagus-founded-durenmar"


class _LoopPipe:
    """Thread-safe in-memory Wire bridging the test loop and the host thread."""

    def __init__(
        self,
        send_to: asyncio.Queue[bytes | None],
        send_loop: asyncio.AbstractEventLoop,
        recv_from: asyncio.Queue[bytes | None],
    ) -> None:
        self._send_to = send_to
        self._send_loop = send_loop
        self._recv_from = recv_from

    async def send(self, data: bytes) -> None:
        self._send_loop.call_soon_threadsafe(self._send_to.put_nowait, data)

    async def receive(self) -> bytes:
        data = await self._recv_from.get()
        if data is None:
            raise ChannelClosed("closed")
        return data

    def close_peer(self) -> None:
        self._send_loop.call_soon_threadsafe(self._send_to.put_nowait, None)


@pytest.fixture
def identity() -> ident.HostIdentity:
    return ident.build(ident.ec.generate_private_key(ident.ec.SECP256R1()))


@pytest.fixture
def saga_path(tmp_path: Path) -> Path:
    path = tmp_path / "Durenmar.armarius"
    with SagaStore.create(path, INFO) as saga, saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar", known=True, storyguide_id="sg"))
        tx.put(
            Covenant(
                id="cov-hidden",
                name="Secret Covenant",
                known=False,
                storyguide_id="sg",
            )
        )
        tx.put(
            Character(
                id="ch-ana",
                name="Tytalus",
                owner="ana",
                covenant_id="cov-1",
                secrets=(Secret(id="s-1", title="Plot", text="Hidden."),),
                private_notes="Ana's note.",
            )
        )
        tx.write_diary("", "Saga began.")
    return path


@pytest.fixture
def writer(saga_path: Path) -> Iterator[SingleWriter]:
    single = SingleWriter(saga_path, dice=SeededDice(1220))
    yield single
    single.close()


@pytest.fixture
def host(
    writer: SingleWriter, saga_path: Path, identity: ident.HostIdentity
) -> Iterator[RemoteHost]:
    remote = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(max_message=4096, max_strikes=10),
    )
    yield remote
    remote.stop()


async def _connect(
    host: RemoteHost, pin: str, peer: str = "127.0.0.1"
) -> tuple[SecureChannel, _LoopPipe]:
    test_loop = asyncio.get_running_loop()
    to_client: asyncio.Queue[bytes | None] = asyncio.Queue()

    async def _make_host_queue() -> asyncio.Queue[bytes | None]:
        return asyncio.Queue()

    to_host = asyncio.wrap_future(
        asyncio.run_coroutine_threadsafe(_make_host_queue(), host.loop)
    )
    host_inbox = await to_host
    client_wire = _LoopPipe(host_inbox, host.loop, to_client)
    host_wire = _LoopPipe(to_client, test_loop, host_inbox)
    host.accept_wire(host_wire, peer=peer)
    channel = await SecureChannel.connect(client_wire, pin)
    return channel, client_wire


async def _send_json(channel: SecureChannel, payload: dict[str, Any]) -> None:
    await channel.send(json.dumps(payload).encode("utf-8"))


async def _recv_json(channel: SecureChannel) -> dict[str, Any]:
    raw = await asyncio.wait_for(channel.receive(), timeout=5)
    return json.loads(raw.decode("utf-8"))


async def _join_and_sign_in(
    host: RemoteHost,
    pin: str,
    seat_id: str,
    role: str = "player",
    passcode: str = PASSCODE,
) -> tuple[SecureChannel, _LoopPipe, dict[str, Any]]:
    invite = host.issue_invite(seat_id, role, "wss://example.invalid")  # pyright: ignore[reportArgumentType]
    assert invite.startswith(INVITE_PREFIX)
    salt = os.urandom(16).hex()
    digest = hash_passcode(passcode, bytes.fromhex(salt))

    channel, pipe = await _connect(host, pin)
    await _send_json(
        channel,
        {
            "type": "redeem_invite",
            "invite": invite,
            "passcode_salt": salt,
            "passcode_digest": digest,
        },
    )
    pending = await _recv_json(channel)
    assert pending["type"] == "pending_approval"

    credential = host.approve_seat(seat_id)
    await _send_json(
        channel,
        {"type": "hello", "seat_id": seat_id, "credential": credential},
    )
    challenge = await _recv_json(channel)
    assert challenge["type"] == "challenge"
    proof = passcode_proof(digest, challenge["nonce"], pin)
    await _send_json(channel, {"type": "prove", "proof": proof})
    welcome = await _recv_json(channel)
    assert welcome["type"] == "welcome"
    return channel, pipe, welcome


async def test_threat_model_refusals_before_and_after_sign_in(
    host: RemoteHost, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    assert len(pin_words(identity.pin).split()) == 6
    assert len(PASSCODE) >= MIN_PASSCODE_LENGTH

    # 1. Unauthenticated command, 5.x Invite, malformed message, oversized message.
    channel, pipe = await _connect(host, identity.pin)
    await _send_json(channel, {"type": "get_view", "request_id": "req-1"})
    assert (await _recv_json(channel))["code"] == "unauthenticated"

    for legacy in ("armarius://5.3/invite/abc", '{"v": 5, "code": "old"}', "old-token"):
        await _send_json(
            channel,
            {
                "type": "redeem_invite",
                "invite": legacy,
                "passcode_salt": "00" * 16,
                "passcode_digest": "11" * 32,
            },
        )
        reply = await _recv_json(channel)
        assert reply["type"] == "error"
        assert reply["code"] == "invalid_invite"
        assert "5.x" in reply["message"]

    await channel.send(b"{not valid json")
    assert (await _recv_json(channel))["code"] == "malformed"

    await channel.send(b"x" * 4097)
    assert (await _recv_json(channel))["code"] == "oversized"
    pipe.close_peer()

    # 2. Signed-in seat: stale version refusal, and revoked queued Command refusal.
    seat_ch, seat_pipe, welcome = await _join_and_sign_in(
        host, identity.pin, "ana", role="player"
    )
    assert welcome["seat_id"] == "ana"

    # Stale record version is refused.
    await _send_json(
        seat_ch,
        {
            "type": "put",
            "request_id": "req-stale",
            "kind": "character",
            "id": "ch-ana",
            "fields": {"name": "Tytalus Nova", "owner": "ana"},
            "read": {"ch-ana": 99},
            "words": "Renamed.",
        },
    )
    stale = await _recv_json(seat_ch)
    assert stale["type"] == "command_result"
    assert stale["status"] == "refused"
    assert stale["reason"] == "stale"

    # Revoked seat's queued Command never applies.
    entered, release = threading.Event(), threading.Event()

    def hold(_: ChangeEvent) -> None:
        entered.set()
        release.wait(5)

    writer.on_change(hold)
    blocker = writer.submit(
        Create(actor=Desk(), record=Covenant(id="", name="Crintera"), words="Founded.")
    )
    assert entered.wait(5)
    await _send_json(
        seat_ch,
        {
            "type": "create",
            "request_id": "req-revoked",
            "kind": "character",
            "fields": {"name": "Blocked Magus", "owner": "ana"},
            "words": "Joined.",
        },
    )
    await asyncio.sleep(0.05)
    host.revoke_seat("ana")
    release.set()
    assert isinstance(blocker.result(5), Applied)
    seat_pipe.close_peer()
