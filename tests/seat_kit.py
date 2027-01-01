"""What the Remote seat tests share: a `Wire` in memory between the test and
the host's thread, a player's computer that joins and signs in over it, and a
saga to host. A file imports a fixture by its `_fixture` name, with every fixture
it takes."""

from __future__ import annotations

import asyncio
import base64
import json
import secrets
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, MAY_CAST, KeepAsIs, watching, writer_on

from armarius.commands import Applied, Desk, Put, RecordsRead, SingleWriter
from armarius.records import (
    Character,
    Covenant,
    PersonalityTrait,
    Reputation,
    Secret,
    TakenEntry,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.invites import (
    INVITE_PREFIX,
    Passcode,
    decode_invite,
    hash_credential,
    hash_passcode,
    passcode_proof,
)
from armarius.remote.limits import Limits
from armarius.remote.protocol import PROTOCOL_VERSION
from armarius.remote.registry import JoinRequest
from armarius.remote.secure import ChannelClosed, SecureChannel
from armarius.seats import Role
from armarius.store import SagaReader, SagaStore

PASSCODE = "bonisagus-founded-durenmar"


class LoopPipe:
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
        try:
            self._send_loop.call_soon_threadsafe(self._send_to.put_nowait, data)
        except RuntimeError as exc:
            raise ChannelClosed("closed") from exc

    async def receive(self) -> bytes:
        data = await self._recv_from.get()
        if data is None:
            raise ChannelClosed("closed")
        return data

    def close_peer(self) -> None:
        self._send_loop.call_soon_threadsafe(self._send_to.put_nowait, None)

    def cut(self, loop: asyncio.AbstractEventLoop) -> None:
        """End what this end reads, on the `loop` it is read on."""
        loop.call_soon_threadsafe(self._recv_from.put_nowait, None)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def new_identity() -> ident.HostIdentity:
    return ident.build(ident.ec.generate_private_key(ident.ec.SECP256R1()))


async def connect(
    host: RemoteHost, pin: str, peer: str = "127.0.0.1"
) -> tuple[SecureChannel, LoopPipe]:
    test_loop = asyncio.get_running_loop()
    to_client: asyncio.Queue[bytes | None] = asyncio.Queue()
    host_inbox: asyncio.Queue[bytes | None] = asyncio.Queue()
    client_wire = LoopPipe(host_inbox, host.loop, to_client)
    host_wire = LoopPipe(to_client, test_loop, host_inbox)
    host.accept_wire(host_wire, peer=peer)
    channel = await SecureChannel.connect(client_wire, pin)
    return channel, client_wire


async def send_json(channel: SecureChannel, payload: dict[str, Any]) -> None:
    await channel.send(json.dumps(payload).encode("utf-8"))


async def recv_json(channel: SecureChannel) -> dict[str, Any]:
    chunks: dict[str, list[bytes | None]] = {}
    while True:
        raw = await asyncio.wait_for(channel.receive(), timeout=5)
        msg = json.loads(raw.decode("utf-8"))
        if msg.get("type") != "chunk":
            return msg
        buf = chunks.setdefault(msg["chunk_id"], [None] * msg["total"])
        buf[msg["index"]] = base64.b64decode(msg["data_b64"])
        if all(part is not None for part in buf):
            assembled = b"".join(part for part in buf if part is not None)
            return json.loads(assembled.decode("utf-8"))


async def recv_result(channel: SecureChannel, request_id: str) -> dict[str, Any]:
    while True:
        msg = await recv_json(channel)
        if msg.get("type") == "command_result" and msg.get("request_id") == request_id:
            return msg


async def recv_answer(channel: SecureChannel) -> dict[str, Any]:
    """The next message that isn't a view pushed: a change's view may come
    before or after the answer to whoever asked for it."""
    while (msg := await recv_json(channel))["type"] == "view_update":
        pass
    return msg


@dataclass
class Computer:
    """A player's computer: what its app keeps between connections."""

    pin: str
    credential: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    seat_id: str = ""
    saga_id: str = ""

    async def redeem(
        self, channel: SecureChannel, invite: str, name: str = "Study"
    ) -> dict[str, Any]:
        parsed = decode_invite(invite)
        self.seat_id, self.saga_id = parsed.seat_id, parsed.saga_id
        await send_json(
            channel,
            {
                "type": "redeem_invite",
                "protocol": PROTOCOL_VERSION,
                "invite": invite,
                "credential_hash": hash_credential(self.credential),
                "computer": name,
            },
        )
        return await recv_json(channel)

    async def status(self, channel: SecureChannel) -> dict[str, Any]:
        return await self._ask(channel, "get_join_status")

    async def request_reset(self, channel: SecureChannel) -> dict[str, Any]:
        return await self._ask(channel, "request_reset", seat_id=self.seat_id)

    async def hello(self, channel: SecureChannel) -> dict[str, Any]:
        return await self._ask(channel, "hello", seat_id=self.seat_id)

    async def _ask(
        self, channel: SecureChannel, kind: str, **more: str
    ) -> dict[str, Any]:
        """The answer to a message that shows the Device credential."""
        await send_json(
            channel,
            {
                "type": kind,
                "protocol": PROTOCOL_VERSION,
                "saga_id": self.saga_id,
                "credential": self.credential,
                **more,
            },
        )
        return await recv_json(channel)

    async def sign_in(
        self, channel: SecureChannel, passcode: str = PASSCODE
    ) -> dict[str, Any]:
        """The host's answer to the proof."""
        challenge = await self.hello(channel)
        assert challenge["type"] == "challenge", challenge
        await send_json(
            channel, {"type": "prove", "proof": self.proof(challenge, passcode)}
        )
        return await recv_json(channel)

    async def change_passcode(
        self, channel: SecureChannel, new: Passcode, old: str = PASSCODE
    ) -> dict[str, Any]:
        """The host's answer to a change to `new`, proved with `old`."""
        await send_json(
            channel, {"type": "start_passcode_change", "request_id": "start"}
        )
        challenge = await recv_json(channel)
        if challenge["type"] != "challenge":
            return challenge
        assert challenge["request_id"] == "start"
        await send_json(
            channel,
            {
                "type": "change_passcode",
                "request_id": "change",
                "proof": self.proof(challenge, old),
                "salt": new.salt,
                "digest": new.digest,
            },
        )
        return await recv_json(channel)

    def proof(self, challenge: dict[str, Any], passcode: str = PASSCODE) -> str:
        digest = hash_passcode(passcode, bytes.fromhex(challenge["salt"]))
        return passcode_proof(digest, challenge["nonce"], self.pin)


def only_request(host: RemoteHost) -> JoinRequest:
    (asked,) = host.registry.join_requests()
    return asked


async def join(
    host: RemoteHost, pin: str, seat_id: str, channel: SecureChannel
) -> Computer:
    """A computer the storyguide has let in, for a Player already added."""
    computer = Computer(pin)
    invite = host.issue_invite(seat_id, "wss://example.invalid")
    assert invite.startswith(INVITE_PREFIX)
    assert (await computer.redeem(channel, invite))["status"] == "waiting"
    host.approve_computer(only_request(host).computer_id)
    assert (await computer.status(channel))["status"] == "approved"
    return computer


async def join_and_sign_in(
    host: RemoteHost,
    pin: str,
    seat_id: str,
    role: Role = "player",
    passcode: str = PASSCODE,
) -> tuple[SecureChannel, LoopPipe, dict[str, Any]]:
    """A new Player signed in at their first computer, and its welcome."""
    channel, pipe, _, welcome = await seat_player(host, pin, seat_id, role, passcode)
    return channel, pipe, welcome


async def seat_player(
    host: RemoteHost,
    pin: str,
    seat_id: str,
    role: Role = "player",
    passcode: str = PASSCODE,
) -> tuple[SecureChannel, LoopPipe, Computer, dict[str, Any]]:
    """As `join_and_sign_in`, with the computer too."""
    host.add_player(seat_id, role, passcode)
    channel, pipe = await connect(host, pin)
    computer = await join(host, pin, seat_id, channel)
    welcome = await computer.sign_in(channel, passcode)
    assert welcome["type"] == "welcome"
    return channel, pipe, computer, welcome


@pytest.fixture(name="identity")
def identity_fixture() -> ident.HostIdentity:
    return new_identity()


@pytest.fixture(name="saga_path")
def saga_path_fixture(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """The saga's file. A test may give it another SagaInfo as its parameter."""
    path, info = tmp_path / "Durenmar.armarius", getattr(request, "param", INFO)
    with SagaStore.create(path, info) as saga, saga.write() as tx:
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
                spells=(TakenEntry(id="spell_pilum_of_fire"),),
                virtues_and_flaws=(TakenEntry(id="vf_from_elsewhere"), *MAY_CAST),
                personality_traits=(PersonalityTrait(name="Brave", score=3),),
                reputations=(
                    Reputation(
                        content="Dragons",
                        type="table_reputation_local",
                        bad=True,
                        xp=30,
                    ),
                ),
                secrets=(Secret(id="s-1", title="Plot", text="Hidden."),),
                private_notes="Ana's note.",
            )
        )
        tx.put(watching("ch-ana"))
        tx.write_diary("", "Saga began.")
    return path


@pytest.fixture(name="writer")
def writer_fixture(saga_path: Path) -> Iterator[SingleWriter]:
    with writer_on(saga_path) as single:
        yield single


@pytest.fixture(name="host")
def host_fixture(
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


def edit_ana(writer: SingleWriter, saga_path: Path, **changed: Any) -> None:
    """The storyguide's own edit of Ana's character."""
    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana")
    edited = Put(
        actor=Desk(),
        read=RecordsRead({"ch-ana": ana.version}),
        record=replace(ana.record, **changed),
        words="Changed.",
    )
    assert isinstance(writer.submit(edited).result(5), Applied)


def place_ana(writer: SingleWriter, saga_path: Path, **changed: Any) -> None:
    """Set up what no edit of Ana's character could."""
    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana").record
    placed = writer.submit(KeepAsIs(record=replace(ana, **changed)))
    assert isinstance(placed.result(5), Applied)


LOOK: dict[str, Any] = {
    "type": "roll_ability",
    "character_id": "ch-ana",
    "read": {"ch-ana": 1},
    "realm": "faerie",
    "aura": 4,
    "mode": "stress",
    "ability_id": "ab_awareness",
    "characteristic": "perception",
    "specialty": False,
    "ease_factor": 9,
}

BRAVE: dict[str, Any] = {
    "type": "roll_personality",
    "character_id": "ch-ana",
    "read": {"ch-ana": 1},
    "trait": "Brave",
    "ease_factor": 6,
}

HEARD: dict[str, Any] = {
    "type": "roll_reputation",
    "character_id": "ch-ana",
    "read": {"ch-ana": 1},
    "content": "Dragons",
    "reputation_type": "table_reputation_local",
    "step": 6,
}
