"""In-process Remote seat host at the Wire seam (ADR 0048,
docs/threat-model-remote-seats.md): TLS 1.3, fresh v6 Invites, strict
pydantic decoder, Command submission, seat view, and filtered event push."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import threading
from collections.abc import Iterator
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import aiohttp
import pytest
from conftest import INFO, bare, made_up_pack, writer_on
from hypothesis import given
from hypothesis import strategies as st

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    ChangeEvent,
    Create,
    Desk,
    FinishCreation,
    Put,
    RecordsRead,
    RollEvent,
    SingleWriter,
    SwitchRule,
)
from armarius.records import (
    Character,
    Covenant,
    PersonalityTrait,
    Reputation,
    Secret,
    TakenEntry,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost, client_peer_key
from armarius.remote.invites import (
    INVITE_PREFIX,
    MIN_PASSCODE_LENGTH,
    InviteError,
    SeatRegistry,
    decode_invite,
    encode_invite,
    hash_passcode,
    passcode_proof,
    pin_words,
)
from armarius.remote.limits import Limits
from armarius.remote.protocol import (
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.remote.secure import (
    CallableWire,
    ChannelClosed,
    ChannelError,
    SecureChannel,
)
from armarius.rules.dice import SeededDice
from armarius.seats import Role
from armarius.store import SagaReader, SagaStore, Stored
from armarius.store.boundary import adapter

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
                spells=(TakenEntry(id="spell_pilum_of_fire"),),
                virtues_and_flaws=(TakenEntry(id="vf_from_elsewhere"),),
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
        tx.write_diary("", "Saga began.")
    return path


@pytest.fixture
def writer(saga_path: Path) -> Iterator[SingleWriter]:
    with writer_on(saga_path) as single:
        yield single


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
    host_inbox: asyncio.Queue[bytes | None] = asyncio.Queue()
    client_wire = _LoopPipe(host_inbox, host.loop, to_client)
    host_wire = _LoopPipe(to_client, test_loop, host_inbox)
    host.accept_wire(host_wire, peer=peer)
    channel = await SecureChannel.connect(client_wire, pin)
    return channel, client_wire


async def _send_json(channel: SecureChannel, payload: dict[str, Any]) -> None:
    await channel.send(json.dumps(payload).encode("utf-8"))


async def _recv_json(channel: SecureChannel) -> dict[str, Any]:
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


async def _recv_result(channel: SecureChannel, request_id: str) -> dict[str, Any]:
    while True:
        msg = await _recv_json(channel)
        if msg.get("type") == "command_result" and msg.get("request_id") == request_id:
            return msg


async def _join_and_sign_in(
    host: RemoteHost,
    pin: str,
    seat_id: str,
    role: Role = "player",
    passcode: str = PASSCODE,
) -> tuple[SecureChannel, _LoopPipe, dict[str, Any]]:
    invite = host.issue_invite(seat_id, role, "wss://example.invalid")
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

    host.approve_seat(seat_id)
    approved = await _recv_json(channel)
    assert approved["type"] == "approved"
    assert approved["seat_id"] == seat_id
    await _send_json(
        channel,
        {"type": "hello", "seat_id": seat_id, "credential": approved["credential"]},
    )
    challenge = await _recv_json(channel)
    assert challenge["type"] == "challenge"
    proof = passcode_proof(digest, challenge["nonce"], pin)
    await _send_json(channel, {"type": "prove", "proof": proof})
    welcome = await _recv_json(channel)
    assert welcome["type"] == "welcome"
    return channel, pipe, welcome


async def test_threat_model_refusals_before_and_after_sign_in(
    host: RemoteHost,
    writer: SingleWriter,
    saga_path: Path,
    identity: ident.HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert len(pin_words(identity.pin).split()) == 6
    assert len(PASSCODE) >= MIN_PASSCODE_LENGTH

    # 1. Unauthenticated read and command, 5.x Invite, malformed, oversized.
    channel, pipe = await _connect(host, identity.pin)
    await _send_json(channel, {"type": "get_view", "request_id": "req-1"})
    assert (await _recv_json(channel))["code"] == "unauthenticated"
    await _send_json(
        channel,
        {
            "type": "create",
            "request_id": "req-2",
            "kind": "covenant",
            "fields": {"name": "Unauth"},
            "words": "No.",
            "as_role": "storyguide",
        },
    )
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
            "as_role": "player",
        },
    )
    stale = await _recv_json(seat_ch)
    assert (stale["type"], stale["status"], stale["reason"]) == (
        "command_result",
        "refused",
        "stale",
    )

    # Revoked seat's queued Command never applies: hold the writer on a desk
    # Command, wait until the seat's Command is queued, revoke, release, and
    # verify the persisted saga contains only the desk's change.
    entered, release, queued_at_writer = (
        threading.Event(),
        threading.Event(),
        threading.Event(),
    )
    real_submit = writer.submit

    def spy_submit(cmd: Any, **kwargs: Any) -> Any:
        fut = real_submit(cmd, **kwargs)
        if getattr(cmd.actor, "id", None) == "ana":
            queued_at_writer.set()
        return fut

    monkeypatch.setattr(writer, "submit", spy_submit)

    def hold(_: ChangeEvent) -> None:
        entered.set()
        release.wait(5)

    writer.on_change(hold)
    blocker = real_submit(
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
            "as_role": "player",
        },
    )
    assert queued_at_writer.wait(5)
    host.revoke_seat("ana")
    release.set()
    assert isinstance(blocker.result(5), Applied)
    writer.off_change(hold)
    monkeypatch.undo()
    assert isinstance(
        writer.submit(
            Create(actor=Desk(), record=Covenant(id="", name="Drain"), words="Drain.")
        ).result(5),
        Applied,
    )
    with SagaReader.open(saga_path) as saga:
        assert "Blocked Magus" not in [s.record.name for s in saga.find(Character)]
        assert (saga.change_counter, len(saga.diary())) == (3, 3)
    seat_pipe.close_peer()


@given(
    payload=st.binary(max_size=512),
    fields=st.dictionaries(
        st.text(max_size=12),
        st.one_of(
            st.none(),
            st.booleans(),
            st.integers(-10, 10),
            st.text(max_size=12),
            st.lists(st.integers(0, 5), max_size=3),
        ),
        max_size=5,
    ),
)
def test_wire_decoder_fuzz_never_raises_outside_protocol_error(
    payload: bytes, fields: dict[str, Any]
) -> None:
    try:
        decode_client_message(payload, max_bytes=256)
    except WireProtocolError as exc:
        assert exc.code in ("oversized", "malformed")
    raw_create = json.dumps(
        {
            "type": "create",
            "request_id": "fuzz-1",
            "kind": "character",
            "fields": fields,
            "words": "Fuzz.",
            "as_role": "player",
        }
    ).encode("utf-8")
    try:
        msg = decode_client_message(raw_create)
        assert msg.type == "create"
        build_command(msg, "ana")
    except WireProtocolError as exc:
        assert exc.code in ("oversized", "malformed")


def test_wire_decoder_refuses_bad_ids_and_id_in_create_fields() -> None:
    for bad in (
        {
            "type": "create",
            "request_id": "r1",
            "kind": "covenant",
            "fields": {"id": "x", "name": "A"},
            "words": "W.",
            "as_role": "storyguide",
        },
        {
            "type": "put",
            "request_id": "r1",
            "kind": "covenant",
            "id": "../etc",
            "fields": {"name": "A"},
            "read": {},
            "words": "W.",
            "as_role": "storyguide",
        },
        {
            "type": "put",
            "request_id": "r1",
            "kind": "covenant",
            "id": "cov-1",
            "fields": {"name": "A"},
            "read": {"BAD ID": 1},
            "words": "W.",
            "as_role": "storyguide",
        },
        {
            "type": "create",
            "request_id": "r1",
            "kind": "covenant",
            "fields": {"name": "A"},
            "words": "W.",
            "actor": "host",
            "as_role": "storyguide",
        },
        {
            "type": "create",
            "request_id": "r1",
            "kind": "covenant",
            "fields": {"name": "A"},
            "words": "W.",
        },
    ):
        with pytest.raises(WireProtocolError) as caught:
            decode_client_message(json.dumps(bad).encode("utf-8"))
        assert caught.value.code == "malformed"


def test_fresh_v6_invites_expire_are_single_use_and_rotate_with_host_key(
    identity: ident.HostIdentity,
) -> None:
    now = [100.0]
    reg = SeatRegistry(identity.pin, clock=lambda: now[0], invite_ttl=60.0)
    salt = os.urandom(16).hex()
    with pytest.raises(InviteError, match=str(MIN_PASSCODE_LENGTH)):
        hash_passcode("too-short", bytes.fromhex(salt))
    digest = hash_passcode(PASSCODE, bytes.fromhex(salt))

    invite = reg.issue_invite("ana", "player", "wss://example.invalid")
    parsed_invite = decode_invite(invite)
    wrong_seat = encode_invite(
        parsed_invite.address, parsed_invite.pin, parsed_invite.code, "other"
    )
    with pytest.raises(InviteError, match="unknown or has already been used"):
        reg.redeem_invite(wrong_seat, salt, digest)

    pending = reg.redeem_invite(invite, salt, digest)
    assert pending.seat_id == "ana"
    with pytest.raises(InviteError, match="already been used"):
        reg.redeem_invite(invite, salt, digest)

    expiring = reg.issue_invite("ben", "player", "wss://example.invalid")
    now[0] += 61.0
    with pytest.raises(InviteError, match="unknown or has already been used"):
        reg.redeem_invite(expiring, salt, digest)

    cred, role, _ = reg.approve("ana")
    assert role == "player"
    ben_invite = reg.issue_invite("ben", "player", "wss://example.invalid")
    reg.redeem_invite(ben_invite, salt, digest)
    ben_cred, _, _ = reg.approve("ben")

    with pytest.raises(InviteError, match="Sign-in refused"):
        reg.start_sign_in("ana", "wrong-credential")

    _, nonce = reg.start_sign_in("ana", cred)
    with pytest.raises(InviteError, match="Sign-in refused"):
        reg.finish_sign_in("ana", nonce, "00" * 32)
    with pytest.raises(InviteError, match="Too many wrong passcodes"):
        reg.start_sign_in("ana", cred)

    # Lockout on Ana does not block Ben from signing in.
    _, ben_nonce = reg.start_sign_in("ben", ben_cred)
    assert (
        reg.finish_sign_in(
            "ben", ben_nonce, passcode_proof(digest, ben_nonce, identity.pin)
        ).role
        == "player"
    )

    reg.request_reset("ana")
    assert "ana" in reg.pending_resets()
    new_digest = hash_passcode("a-brand-new-passcode", bytes.fromhex(salt))
    reg.reset_passcode("ana", salt, new_digest)
    _, nonce2 = reg.start_sign_in("ana", cred)
    assert (
        reg.finish_sign_in(
            "ana", nonce2, passcode_proof(new_digest, nonce2, identity.pin)
        ).role
        == "player"
    )

    other_id = ident.build(ident.ec.generate_private_key(ident.ec.SECP256R1()))
    reg.rotate_pin(other_id.pin)
    with pytest.raises(InviteError, match="Sign-in refused"):
        reg.start_sign_in("ana", cred)


async def test_seat_create_put_cast_switch_and_season_commands_over_wire(
    host: RemoteHost, identity: ident.HostIdentity
) -> None:
    ana_ch, ana_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "ana", role="player"
    )
    sg_ch, sg_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "sg", role="storyguide"
    )

    await _send_json(
        ana_ch,
        {
            "type": "create",
            "request_id": "c1",
            "kind": "character",
            "fields": {"name": "Trianoma", "owner": "ana"},
            "words": "Joined.",
            "as_role": "player",
        },
    )
    created = await _recv_result(ana_ch, "c1")
    assert created["status"] == "applied"
    new_id = created["created_id"]
    assert isinstance(new_id, str) and new_id.startswith("character-")

    await _send_json(
        ana_ch,
        {
            "type": "put",
            "request_id": "p1",
            "kind": "character",
            "id": new_id,
            "fields": {"name": "Trianoma the Wise", "owner": "ana"},
            "read": {new_id: created["change_counter"]},
            "words": "Renamed.",
            "as_role": "player",
        },
    )
    put_res = await _recv_result(ana_ch, "p1")
    assert put_res["status"] == "applied"
    while True:
        try:
            await asyncio.wait_for(sg_ch.receive(), timeout=0.05)
        except TimeoutError:
            break

    await _send_json(
        ana_ch,
        {
            "type": "cast_spell",
            "request_id": "cast1",
            "character_id": "ch-ana",
            "spell_id": "spell_pilum_of_fire",
            "read": {"ch-ana": 1},
            "realm": "mundane",
            "aura": 0,
            "mode": "simple",
            "botch_adjustment": 0,
            "cant_botch": False,
            "within_focus": False,
            "as_role": "player",
        },
    )
    cast_msg = await _recv_result(ana_ch, "cast1")
    assert cast_msg["status"] == "applied"
    assert len(cast_msg["rolls"]) == 1
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(sg_ch.receive(), timeout=0.15)

    await _send_json(
        sg_ch,
        {
            "type": "switch_rule",
            "request_id": "sw1",
            "key": "magical_focus",
            "on": False,
            "as_role": "storyguide",
        },
    )
    sw_msg = await _recv_result(sg_ch, "sw1")
    assert sw_msg["status"] == "applied"

    await _send_json(
        sg_ch,
        {
            "type": "advance_season",
            "request_id": "adv1",
            "change_counter": sw_msg["change_counter"],
            "as_role": "storyguide",
        },
    )
    adv_msg = await _recv_result(sg_ch, "adv1")
    assert adv_msg["status"] == "applied"

    await _send_json(
        sg_ch,
        {"type": "undo_season", "request_id": "undo1", "as_role": "storyguide"},
    )
    undo_msg = await _recv_result(sg_ch, "undo1")
    assert undo_msg["status"] == "applied"

    ana_pipe.close_peer()
    sg_pipe.close_peer()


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


async def test_ability_roll_and_its_base_botch_dice_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit = tmp_path / "audit.jsonl"
    monkeypatch.setattr(host, "_audit_path", audit)
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any]) -> dict[str, Any]:
        await _send_json(ana_ch, message)
        return await _recv_json(ana_ch)

    def question(request_id: str, **changed: Any) -> dict[str, Any]:
        return {
            "type": "base_botch_dice",
            "request_id": request_id,
            "roll": {**LOOK, **changed},
            "as_role": "player",
        }

    base = await ask(question("q1"))
    assert (base["type"], base["request_id"]) == ("botch_dice", "q1")
    assert base["can_botch"] is True
    lines = [(line["label"], line["amount"], line["page"]) for line in base["lines"]]
    assert lines == [("Base botch die", 1, 7), ("No Awareness", 3, 157)]

    rolled = await ask(
        {**LOOK, "request_id": "r1", "as_role": "player", "cant_botch": True}
    )
    assert (rolled["request_id"], rolled["status"]) == ("r1", "applied")
    (made,) = rolled["rolls"]
    assert made["botch_dice"] == base["lines"]
    assert (made["cant_botch"], made["botches"]) == (True, 0)
    assert [line["page"] for line in made["lines"]] == [158, 161]
    assert (
        made["ease_factor"]["label"],
        made["ease_factor"]["amount"],
        made["ease_factor"]["page"],
    ) == ("Ease Factor (Average)", 9, 8)
    assert made["margin"] == made["total"] - 9
    assert made["met"] == (made["margin"] >= 0)
    # A saved id the catalog lacks could be anything, so it isn't sent.
    assert "vf_from_elsewhere" not in json.dumps([base, rolled])

    # A character Ana can't roll for, and one that isn't there, alike.
    for character_id in ("cov-hidden", "nobody"):
        refused = await ask(
            question("q2", character_id=character_id, read={character_id: 1})
        )
        assert (refused["type"], refused["reason"], refused["words"]) == (
            "botch_dice_refused",
            "not permitted",
            "A player may not make that change.",
        )
    stale = await ask({**question("q3"), "as_role": "storyguide"})
    assert (stale["type"], stale["reason"]) == ("botch_dice_refused", "stale")
    assert (await _recv_json(ana_ch))["type"] == "view_update"

    # With stress dice switched off (DE p. 524) the answer says what was thrown.
    assert made["stress_switched_off"] is False
    switch = SwitchRule(actor=Desk(), key="stress_dice", on=False)
    assert isinstance(
        await asyncio.to_thread(writer.submit(switch).result, 10), Applied
    )
    assert (await _recv_json(ana_ch))["type"] == "view_update"
    assert (await ask(question("q5")))["can_botch"] is False
    rolled = await ask({**LOOK, "request_id": "r5", "as_role": "player"})
    (made,) = rolled["rolls"]
    assert (made["mode"], made["stress_switched_off"]) == ("simple", True)

    # Refused before the writer or the reader is asked anything.
    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in (
        {"botch_adjustment": 101},
        {"botch_adjustment": -101},
        {"ease_factor": 1001},
        {"ease_factor": -1001},
        {"cant_botch": "no"},
        {"characteristic": "encumbrance"},
        {"realm": "mundane"},
        {"total": 30},
    ):
        roll = {**LOOK, **bad, "request_id": "r4", "as_role": "player"}
        for message in (question("q4", **bad), roll):
            malformed = await ask(message)
            assert (malformed["type"], malformed["code"]) == ("error", "malformed")

    events = [json.loads(line) for line in audit.read_text("utf-8").splitlines()]
    assert [e["outcome"] for e in events if e["event"] == "roll_ability"] == [
        "applied"
    ] * 2
    ana_pipe.close_peer()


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


async def test_personality_and_reputation_rolls_over_wire(
    host: RemoteHost,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")

    async def ask(roll: dict[str, Any], **changed: Any) -> list[dict[str, Any]]:
        answers: list[dict[str, Any]] = []
        chosen = {**roll, **changed}
        envelope = {"request_id": "r1", "as_role": "player"}
        for message in (
            {**chosen, **envelope},
            {"type": "base_botch_dice", "roll": chosen, **envelope},
        ):
            await _send_json(ana_ch, message)
            answers.append(await _recv_json(ana_ch))
        return answers

    rolled, base = await ask(HEARD, cant_botch=True)
    (made,) = rolled["rolls"]
    assert [
        (line["label"], line["amount"], line["page"]) for line in made["lines"]
    ] == [("Reputation: Dragons", 3, 28)]
    assert (made["ease_factor"]["label"], made["ease_factor"]["page"]) == (
        "Ease Factor (Same town)",
        29,
    )
    assert (made["mode"], made["met"], made["margin"]) == (
        "stress",
        made["total"] >= 6,
        made["total"] - 6,
    )
    assert made["botch_dice"] == base["lines"]
    assert [line["label"] for line in base["lines"]] == ["Base botch die"]

    for answer in await ask(HEARD, step=3):
        assert (answer["reason"], answer["words"]) == (
            "invalid",
            "A Local Reputation has no distance at Ease Factor 3.",
        )
    dared, _ = await ask(BRAVE)
    (made,) = dared["rolls"]
    assert [(line["label"], line["amount"]) for line in made["lines"]] == [
        ("Personality Trait: Brave", 3)
    ]
    assert (made["ease_factor"]["amount"], made["ease_factor"]["page"]) == (6, 28)
    for answer in await ask(BRAVE, ease_factor=7):
        assert answer["words"] == "A Personality roll has no Ease Factor 7."
    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    # Its die and its place aren't the asker's to choose.
    for bad in (
        {"step": 1001},
        {"content": ""},
        {"given_by": {"id": "vf_x", "detail": " untrimmed"}},
        {"reputation_type": "Not Plain"},
        {"mode": "simple"},
        {"aura": 0},
        {"botch_adjustment": 101},
    ):
        for answer in await ask(HEARD, **bad):
            assert (answer["type"], answer["code"]) == ("error", "malformed")
    for bad in ({"ease_factor": 1001}, {"trait": ""}, {"mode": "simple"}, {"aura": 0}):
        for answer in await ask(BRAVE, **bad):
            assert (answer["type"], answer["code"]) == ("error", "malformed")
    # A Trait past 6 either way never reaches the writer, and one of 6 does.
    kept = {
        "type": "put",
        "request_id": "p1",
        "kind": "character",
        "id": "ch-ana",
        "read": {"ch-ana": 1},
        "words": "Changed.",
        "as_role": "player",
    }

    def saved() -> tuple[object, ...]:
        with SagaReader.open(saga_path) as saga:
            return saga.change_counter, saga.get(Character, "ch-ana"), saga.diary()

    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana").record
    before = saved()
    fields = adapter(Character).dump_python(ana, mode="json", exclude={"id"})
    (known,) = fields["reputations"]
    unsaid = {name: value for name, value in known.items() if name != "bad"}
    for changed, told in (
        ({"personality_traits": [{"name": "Brave", "score": 7}]}, "malformed"),
        ({"personality_traits": [{"name": "Brave", "score": -7}]}, "malformed"),
        ({"reputations": [unsaid]}, "malformed"),
        ({"reputations": [{**known, "bad": "no"}]}, "malformed"),
        ({"personality_traits": [{"name": "Brave", "score": 6}]}, "applied"),
    ):
        await _send_json(ana_ch, {**kept, "fields": {**fields, **changed}})
        while (answer := await _recv_json(ana_ch))["type"] == "view_update":
            pass
        assert answer.get("code", answer.get("status")) == told
        assert (saved() == before) == (told == "malformed")
    ana_pipe.close_peer()


def _edit_ana(writer: SingleWriter, saga_path: Path, **changed: Any) -> None:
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


async def test_buying_checking_and_finishing_creation_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    switched = writer.submit(SwitchRule(actor=Desk(), key="strict_creation", on=True))
    assert isinstance(switched.result(5), Applied)
    _edit_ana(writer, saga_path, play_state="In Creation")
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")

    def message(kind: str, request_id: str, **changed: Any) -> dict[str, Any]:
        with SagaReader.open(saga_path) as saga:
            version = saga.get(Character, "ch-ana").version
        return {
            "type": kind,
            "request_id": request_id,
            "character_id": "ch-ana",
            "read": {"ch-ana": version},
            "as_role": "player",
            **changed,
        }

    async def question(request_id: str, **changed: Any) -> dict[str, Any]:
        await _send_json(ana_ch, message("creation_checklist", request_id, **changed))
        while (got := await _recv_json(ana_ch)).get("request_id") != request_id:
            assert got["type"] == "view_update"
        return got

    async def command(kind: str, request_id: str, **changed: Any) -> dict[str, Any]:
        await _send_json(ana_ch, message(kind, request_id, **changed))
        return await _recv_result(ana_ch, request_id)

    def buying(name: str, score: object) -> dict[str, Any]:
        return {"characteristic": name, "score": score}

    # The strict saga holds back a creation nobody has begun, and says why.
    held_back = await command("finish_creation", "f1")
    asked = await question("q1")
    assert (held_back["status"], held_back["reason"]) == ("refused", "invalid")
    assert asked["type"] == "creation_checks"
    assert held_back["checks"] == asked["checks"]
    by_step = {check["step"]: check for check in asked["checks"]}
    check, traits, known = (
        by_step[step]
        for step in ("Characteristics", "Personality Traits", "Reputations")
    )
    assert (traits["mark"], traits["page"], traits["budget"]) == ("✔", 28, None)
    assert (known["mark"], known["page"]) == ("☞", 52)
    assert (check["mark"], check["page"], check["verified"]) == ("○", 48, True)
    assert check["budget"]["total"] == 7

    await command("buy_characteristic", "b1", **buying("stamina", 3))
    over = await command("buy_characteristic", "b2", **buying("presence", 2))
    check = over["checks"][0]
    assert (over["status"], check["mark"]) == ("applied", "✘")
    assert check["words"] == "2 points too many spent."
    assert [(line["label"], line["amount"]) for line in check["budget"]["lines"]] == [
        ("Points to spend", 7),
        ("Presence +2", -3),
        ("Stamina +3", -6),
    ]
    # A saved id the catalog lacks could be anything, so it isn't sent.
    assert "vf_from_elsewhere" not in json.dumps([asked, over])

    # A score with no price is refused in words that don't give it back.
    unpriced = await command("buy_characteristic", "b3", **buying("presence", 987))
    assert (unpriced["status"], unpriced["reason"]) == ("refused", "invalid")
    assert "987" not in unpriced["words"]
    # One Ana can't read, and one that isn't there, alike.
    for other in ("cov-hidden", "nobody"):
        elsewhere = {"character_id": other, "read": {other: 1}}
        refused = await question("q2", **elsewhere)
        assert (refused["type"], refused["reason"], refused["words"]) == (
            "creation_checks_refused",
            "not permitted",
            "A player may not make that change.",
        )

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for kind, bad in (
        ("buy_characteristic", buying("size", 1)),
        ("buy_characteristic", buying("stamina", "1")),
        ("buy_characteristic", buying("stamina", True)),
        ("finish_creation", {"steps": []}),
        ("creation_checklist", {"checks": []}),
    ):
        await _send_json(ana_ch, message(kind, "bad", **bad))
        while (got := await _recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")

    await command("buy_characteristic", "b4", **buying("presence", 1))
    finished = await command("finish_creation", "f2")
    # What the catalog lacks can't be priced, which is only advice.
    assert finished["status"] == "applied"
    assert "".join(check["mark"] for check in finished["checks"]) == ("☞☞✔☞✔✔✔✔✔☞☞☞✔☞")
    # In Play there is nothing to check, and the role is judged before that.
    for role, reason in (("player", "invalid"), ("storyguide", "stale")):
        refused = await question(f"q-{role}", as_role=role)
        assert (refused["type"], refused["reason"]) == (
            "creation_checks_refused",
            reason,
        )
    ana_pipe.close_peer()


async def _send_of_ana(
    channel: SecureChannel,
    saga_path: Path,
    message: dict[str, Any],
    version: int | None = None,
) -> int:
    """Ask for a change to Ana's character as their player, who read it at
    `version`, or as it is now. Returns the version it is at now."""
    with SagaReader.open(saga_path) as saga:
        now = saga.get(Character, "ch-ana").version
    read = {"ch-ana": version or now}
    of_ana = {"request_id": "x", "character_id": "ch-ana", "as_role": "player"}
    await _send_json(channel, {**of_ana, "read": read, **message})
    return now


async def test_creation_experience_is_spent_and_taken_back_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _edit_ana(writer, saga_path, play_state="In Creation", year_of_birth=1100)
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")
    spend = {
        "type": "spend_creation_xp",
        "budget": "stage_childhood",
        "target": "ab_swim",
        "amount": 60,
        "note": "The river",
        "specialty": "rivers",
    }
    refund = {"type": "refund_creation_xp", "line": 0}

    def ledger() -> list[str]:
        with SagaReader.open(saga_path) as saga:
            now = saga.get(Character, "ch-ana").record
        return [line.note for line in now.creation_ledger]

    def everything() -> object:
        with SagaReader.open(saga_path) as saga:
            return saga.change_counter, saga.get(Character, "ch-ana"), saga.diary()

    async def send(message: dict[str, Any], version: int | None = None) -> int:
        return await _send_of_ana(ana_ch, saga_path, message, version)

    await send(spend)
    spent = await _recv_result(ana_ch, "x")
    checks = {check["step"]: check for check in spent["checks"]}
    childhood, highest = checks["Early Childhood"], checks["Highest Ability"]
    assert (childhood["mark"], childhood["budget"]["total"]) == ("✘", -15)
    assert (highest["mark"], highest["limit"]["total"]) == ("✔", 9)
    assert "vf_from_elsewhere" not in json.dumps(spent)
    await send({**spend, "note": "The sea"})
    assert (await _recv_result(ana_ch, "x"))["status"] == "applied"
    assert ledger() == ["The river", "The sea"]
    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana").record
    assert [a.specialty for a in ana.abilities if a.id == "ab_swim"] == ["rivers"]

    # Sent twice from one view, a refund takes back one line and no more.
    version = await send(refund)
    assert (await _recv_result(ana_ch, "x"))["status"] == "applied"
    before = everything()
    await send(refund, version)
    assert (await _recv_result(ana_ch, "x"))["reason"] == "stale"
    assert ledger() == ["The sea"] and everything() == before
    await send(refund)
    assert (await _recv_result(ana_ch, "x"))["status"] == "applied"
    await send(refund)
    assert (await _recv_result(ana_ch, "x"))["reason"] == "invalid"
    await send({**spend, "target": "ab_elsewhere"})
    unknown = await _recv_result(ana_ch, "x")
    assert unknown["reason"] == "invalid" and "elsewhere" not in unknown["words"]

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in (
        {**spend, "amount": 0},
        {**spend, "amount": -5},
        {**spend, "amount": 10_001},
        {**spend, "amount": True},
        {**spend, "budget": "Not Plain!"},
        {**spend, "note": "x" * 201},
        {**spend, "specialty": "x" * 201},
        {**spend, "grants": []},
        {**refund, "line": -1},
        {**refund, "amount": 60},
    ):
        await send(bad)
        while (got := await _recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    ana_pipe.close_peer()


async def test_a_starting_spell_is_taken_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _edit_ana(writer, saga_path, play_state="In Creation", spells=())
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")
    take = {
        "type": "take_starting_spell",
        "budget": "stage_starting_spells",
        "spell": "spell_pilum_of_fire",
    }

    async def ask(message: dict[str, Any]) -> dict[str, Any]:
        await _send_of_ana(ana_ch, saga_path, message)
        return await _recv_result(ana_ch, "x")

    assert (await ask(take))["reason"] == "invalid"  # Ana's isn't a magus yet.
    _edit_ana(writer, saga_path, type="magus")
    unknown = await ask({**take, "spell": "spell_elsewhere"})
    assert unknown["reason"] == "invalid" and "elsewhere" not in unknown["words"]
    taken = await ask(take)
    checks = {check["step"]: check for check in taken["checks"]}
    assert checks["Starting Spells"]["budget"]["total"] == 100
    pilum = checks["Pilum of Fire"]
    assert (taken["status"], pilum["mark"], pilum["page"]) == ("applied", "✘", 44)
    assert pilum["limit"]["total"] < 20 and pilum["limit"]["lines"]
    assert "vf_from_elsewhere" not in json.dumps(taken)

    # Its level is the catalog's, so no message says one.
    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in ({**take, "spell": "Not Plain!"}, {**take, "level": 5}):
        await _send_of_ana(ana_ch, saga_path, bad)
        while (got := await _recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    ana_pipe.close_peer()


async def test_a_year_after_apprenticeship_is_spent_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _edit_ana(
        writer,
        saga_path,
        play_state="In Creation",
        type="magus",
        spells=(),
        year_of_birth=1100,
        apprenticed_at=10,
    )
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")
    year = {"budget": "stage_after_apprenticeship", "age": 26}
    work = {**year, "type": "declare_lab_seasons", "seasons": 1}
    take = {**year, "type": "take_starting_spell", "spell": "spell_pilum_of_fire"}
    spend = {**year, "type": "spend_creation_xp", "target": "creo", "amount": 1}
    for message, left in ((work, 20), (take, 0), (spend, -1)):
        await _send_of_ana(ana_ch, saga_path, message)
        done = await _recv_result(ana_ch, "x")
        checks = {check["step"]: check for check in done["checks"]}
        in_year = checks["After Apprenticeship: age 26"]
        assert (done["status"], in_year["budget"]["total"]) == ("applied", left)
    assert checks["After Apprenticeship: vis"]["limit"]["lines"]
    assert "vf_from_elsewhere" not in json.dumps(done)

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in (
        {**work, "seasons": 5},
        {**work, "seasons": -1},
        {**work, "seasons": True},
        {**work, "age": -1},
        {**work, "age": 1001},
        {**work, "points": 30},
        {**spend, "age": -1},
        {**take, "age": 1001},
    ):
        await _send_of_ana(ana_ch, saga_path, bad)
        while (got := await _recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    ana_pipe.close_peer()


async def test_choosing_a_house_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _edit_ana(writer, saga_path, play_state="In Creation")
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")
    pick = {"choice": "virtue", "id": "vf_puissant_art", "detail": "Ignem"}

    def stored() -> Stored[Character]:
        with SagaReader.open(saga_path) as saga:
            return saga.get(Character, "ch-ana")

    async def choose(house: str | None, *picks: object, **more: object) -> None:
        message = {
            "type": "choose_house",
            "request_id": "h",
            "character_id": "ch-ana",
            "read": {"ch-ana": stored().version},
            "as_role": "player",
            "house": house,
            "picks": list(picks),
            **more,
        }
        await _send_json(ana_ch, message)

    for house in ("house_flambeau", "house_elsewhere"):
        await choose(house)
        refused = await _recv_result(ana_ch, "h")
        assert (refused["status"], refused["reason"]) == ("refused", "invalid")
        assert "elsewhere" not in refused["words"]
    now = stored()
    magus = Put(
        actor=Desk(),
        read=RecordsRead({"ch-ana": now.version}),
        record=replace(now.record, type="magus"),
        words="Set.",
    )
    assert isinstance(writer.submit(magus).result(5), Applied)
    for house, picks, pending in (
        ("house_flambeau", (pick,), []),
        ("house_merinita", (), [(1, 46)]),
    ):
        await choose(house, *picks)
        joined = await _recv_result(ana_ch, "h")
        (check,) = joined["checks"]
        assert (check["step"], check["mark"], check["page"]) == ("House", "✔", 46)
        assert [(line["amount"], line["page"]) for line in check["pending"]] == pending
        assert "vf_from_elsewhere" not in json.dumps(joined)

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in (
        choose("Not Plain!"),
        choose("house_flambeau", {**pick, "grant": None}),
        choose("house_flambeau", {**pick, "detail": " a"}),
        choose("house_flambeau", *[pick] * 21),
        choose(None, opens=["house_flambeau"]),
    ):
        await bad
        while (got := await _recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    ana_pipe.close_peer()


async def test_choosing_a_mythic_companion_kind_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _edit_ana(writer, saga_path, play_state="In Creation")
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")
    pick = {"choice": "free_virtue", "id": "vf_demonic_might", "detail": ""}

    async def choose(kind: str | None, *picks: object, **more: object) -> None:
        with SagaReader.open(saga_path) as saga:
            version = saga.get(Character, "ch-ana").version
        message = {
            "type": "choose_mythic_kind",
            "request_id": "k",
            "character_id": "ch-ana",
            "read": {"ch-ana": version},
            "as_role": "player",
            "kind": kind,
            "picks": list(picks),
            **more,
        }
        await _send_json(ana_ch, message)

    def saved() -> object:
        with SagaReader.open(saga_path) as saga:
            return saga.get(Character, "ch-ana"), saga.diary()

    before = saved()
    for kind in ("kind_devil_child", "kind_elsewhere"):
        await choose(kind)
        refused = await _recv_result(ana_ch, "k")
        assert saved() == before
        assert (refused["status"], refused["reason"]) == ("refused", "invalid")
        assert "elsewhere" not in refused["words"]
    _edit_ana(writer, saga_path, type="Mythic Companion")
    await choose("kind_devil_child", pick)
    (check,) = (await _recv_result(ana_ch, "k"))["checks"]
    assert (check["mark"], check["page"]) == ("✔", 56)
    before = saved()

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for bad in (
        choose("Not Plain!"),
        choose("kind_devil_child", {**pick, "grant": None}),
        choose("kind_devil_child", *[pick] * 21),
        choose(None, opens=["kind_devil_child"]),
    ):
        await bad
        while (got := await _recv_json(ana_ch))["type"] == "view_update":
            pass
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert saved() == before
    ana_pipe.close_peer()


async def test_taking_and_dropping_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _edit_ana(writer, saga_path, play_state="In Creation", virtues_and_flaws=())
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")
    sg_ch, sg_pipe, _ = await _join_and_sign_in(host, identity.pin, "sg", "storyguide")

    def stored() -> Stored[Character]:
        with SagaReader.open(saga_path) as saga:
            return saga.get(Character, "ch-ana")

    async def ask(verb: str, role: Role = "player", **more: object) -> dict[str, Any]:
        message = {
            "type": f"{verb}_virtue_or_flaw",
            "request_id": "v",
            "character_id": "ch-ana",
            "read": {"ch-ana": stored().version},
            "as_role": role,
            **more,
        }
        channel = ana_ch if role == "player" else sg_ch
        await _send_json(channel, message)
        while (got := await _recv_json(channel))["type"] == "view_update":
            pass
        return got

    focus = {"id": "vf_minor_magical_focus", "detail": "candles"}
    assert (await ask("take", **focus))["status"] == "applied"
    (taken,) = stored().record.virtues_and_flaws
    assert taken.copy_id and bare([taken]) == (TakenEntry(**focus),)
    with SagaReader.open(saga_path) as saga:
        before = saga.change_counter, saga.diary(), saga.get(Character, "ch-ana")
    pick = {"choice": "not_offered", "id": "vf_tough"}
    for refused in (
        await ask("drop", copy_id="not_held"),
        await ask("take", id="vf_redcap", picks=[pick]),
    ):
        assert (refused["status"], refused["reason"]) == ("refused", "invalid")
        assert "_" not in refused["words"]
    with SagaReader.open(saga_path) as saga:
        now = saga.change_counter, saga.diary(), saga.get(Character, "ch-ana")
    assert now == before
    assert (await ask("drop", copy_id=taken.copy_id))["status"] == "applied"
    assert stored().record.virtues_and_flaws == ()

    _edit_ana(writer, saga_path, stamina=1)
    finishing = FinishCreation(
        actor=Desk(),
        read=RecordsRead({"ch-ana": stored().version}),
        character_id="ch-ana",
    )
    assert isinstance(writer.submit(finishing).result(5), Applied)
    refused = await ask("take", id="vf_tough")
    assert (refused["status"], refused["reason"]) == ("refused", "not permitted")
    assert stored().record.virtues_and_flaws == ()
    assert (await ask("take", "storyguide", id="vf_tough"))["status"] == "applied"
    (taken,) = stored().record.virtues_and_flaws
    assert taken.grant and taken.grant.gained == "gained In Play"

    monkeypatch.setattr(host, "_limits", Limits(max_message=4096, max_strikes=99))
    for more in (
        {"id": "Not Plain!"},
        {"detail": " a"},
        {"detail": "a" * 201},
        {"grant": None},
        {"gained": "in Twilight"},
        {"copy_id": "made_up"},
        {"by_copy": "made_up"},
        {"giver": "vf_redcap"},
        {"picks": [{**pick, "id": "Not Plain!"}]},
        {"picks": [{**pick, "grant": None}]},
        {"picks": [pick] * 21},
    ):
        got = await ask("take", **{"id": "vf_tough", **more})
        assert (got["type"], got["code"]) == ("error", "malformed")
    # A drop names the copy, so an entry's id is no part of it.
    for more in ({}, {"copy_id": ""}, {"copy_id": "held", "id": "vf_tough"}):
        got = await ask("drop", **more)
        assert (got["type"], got["code"]) == ("error", "malformed")
    ana_pipe.close_peer()
    sg_pipe.close_peer()


async def test_confidence_is_spent_and_awarded_over_wire(
    host: RemoteHost, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    """DE p. 29: a point adds 3 to a roll already made. The answer is the roll
    again, and goes to nobody else."""
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")
    sg_ch, sg_pipe, _ = await _join_and_sign_in(host, identity.pin, "sg", "storyguide")

    async def ask(
        channel: SecureChannel, version: int, message: dict[str, Any], role: Role
    ) -> dict[str, Any]:
        whole = {
            "character_id": "ch-ana",
            "read": {"ch-ana": version},
            "request_id": f"r-{message['type']}",
            "as_role": role,
            **message,
        }
        await _send_json(channel, whole)
        while (answer := await _recv_json(channel))["type"] == "view_update":
            pass
        return answer

    look = {**LOOK, "cant_botch": True}
    (rolled,) = (await ask(ana_ch, 1, look, "player"))["rolls"]
    spend = {"type": "spend_confidence", "roll_id": rolled["id"], "points": 1}
    award = {"type": "award_confidence", "points": 2, "difficult_task": 1, "bonus": 1}
    raised = {"type": "raise_confidence_score", "note": "A Gauntlet passed."}

    spent = await ask(ana_ch, 1, spend, "player")
    (amended,) = spent["rolls"]
    assert (rolled["confidence_points"], amended["confidence_points"]) == (0, 1)
    assert amended["id"] == rolled["id"] == heard[-1].id
    assert amended["total"] == rolled["total"] + 3
    assert amended["margin"] == rolled["margin"] + 3
    assert [(line["amount"], line["page"]) for line in amended["lines"][-1:]] == [
        (3, 29)
    ]
    version = spent["change_counter"]
    # Another seat hears that its view changed, and nothing of the roll.
    pushed = await _recv_json(sg_ch)
    assert pushed["type"] == "view_update"
    assert rolled["id"] not in json.dumps(pushed)
    assert "spent on" not in json.dumps(pushed)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(sg_ch.receive(), timeout=0.15)
    for message in (award, raised):
        refused = await ask(ana_ch, version, message, "player")
        assert refused["reason"] == "not permitted"
        given = await ask(sg_ch, version, message, "storyguide")
        assert (given["status"], given.get("rolls")) == ("applied", None)
        version = given["change_counter"]

    bad = (
        {**spend, "points": 0},
        {**spend, "points": 1001},
        {**spend, "roll_id": "../roll"},
        {**spend, "actor": "sg"},
        {**award, "points": 0},
        {**award, "points": 1001},
        {**award, "difficult_task": 2},
        {**award, "bonus": 2},
        {**raised, "note": ""},
        {**raised, "note": "x" * 501},
    )
    for message in bad:
        assert (await ask(ana_ch, version, message, "player"))["code"] == "malformed"
    ana_pipe.close_peer()
    sg_pipe.close_peer()


#: A magus whose voting sigil a companion is said to hold.
SIGIL_LENT = {
    "kind": "character",
    "fields": {"name": "A magus", "type": "magus", "sigil_holder_id": "ch-ana"},
    "read": {"ch-ana": 2},
    "words": "Set.",
    "as_role": "storyguide",
}


#: Said of a character still In Creation, which no edit can do.
PUT_IN_PLAY = {
    "type": "put",
    "id": "ch-ana",
    "fields": {"name": "Ana", "play_state": "In Play"},
}


#: A creation spend from a budget there isn't.
SPEND_NONE = {
    "type": "spend_creation_xp",
    "budget": "stage_none",
    "target": "ab_swim",
    "amount": 5,
}


#: Lab seasons in a year of no budget.
WORK_NONE = {
    "type": "declare_lab_seasons",
    "budget": "stage_none",
    "age": 26,
    "seasons": 1,
}


#: A spell there isn't, from no budget.
LEARN_NONE = {
    "type": "take_starting_spell",
    "budget": "stage_none",
    "spell": "spell_none",
}


async def test_a_seat_whose_role_changed_or_ended_isnt_told_what_it_asked_before(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A roll's lines, why Confidence or a sigil's holder is refused and how a
    creation stands say what is on a character its new role may not read."""
    _edit_ana(writer, saga_path, play_state="In Creation")
    sg_ch, sg_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "sg", role="storyguide"
    )

    async def quiet() -> None:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(sg_ch.receive(), timeout=0.15)

    # Made, refused and asked about, each answered just as the role changes.
    look = {**LOOK, "read": {"ch-ana": 2}}
    asked = {**look, "as_role": "storyguide"}
    question = {"type": "base_botch_dice", "roll": look, "as_role": "storyguide"}
    of_ana = {name: asked[name] for name in ("character_id", "read", "as_role")}
    buying = {"characteristic": "stamina", "score": 0}
    spend = {"type": "spend_confidence", "roll_id": "none", "points": 1}
    award = {"type": "award_confidence", "points": 1, "difficult_task": 1, "bonus": 1}
    raised = {"type": "raise_confidence_score", "note": " "}
    for method, message in (
        ("submit", asked),
        ("submit", {**asked, "specialty": True}),
        ("submit", {**of_ana, **spend}),
        ("submit", {**of_ana, **award}),
        ("submit", {**of_ana, **raised}),
        ("base_botch_dice", question),
        *(
            asking
            for roll in ({**each, "read": look["read"]} for each in (BRAVE, HEARD))
            for asking in (
                ("submit", {**roll, "as_role": "storyguide"}),
                ("base_botch_dice", {**question, "roll": roll}),
            )
        ),
        ("creation_checklist", {**of_ana, "type": "creation_checklist"}),
        ("submit", {**of_ana, **buying, "type": "buy_characteristic"}),
        ("submit", {**of_ana, "type": "choose_house", "house": None, "picks": []}),
        ("submit", {**of_ana, "type": "choose_mythic_kind", "kind": None}),
        ("submit", {**of_ana, **SPEND_NONE}),
        ("submit", {**of_ana, **LEARN_NONE}),
        ("submit", {**of_ana, **WORK_NONE}),
        ("submit", {**of_ana, "line": 0, "type": "refund_creation_xp"}),
        ("submit", {**of_ana, "type": "take_virtue_or_flaw", "id": "vf_none"}),
        ("submit", {**of_ana, "type": "drop_virtue_or_flaw", "copy_id": "none"}),
        ("submit", {**SIGIL_LENT, "type": "create"}),
        ("submit", {**SIGIL_LENT, **PUT_IN_PLAY}),
        ("submit", {**of_ana, "type": "finish_creation"}),
        ("submit", {**of_ana, "type": "finish_creation"}),
    ):
        with monkeypatch.context() as patched:
            answer = getattr(writer, method)

            def demoted(*args: Any, answer: Any = answer, **kwargs: Any) -> Any:
                answered = answer(*args, **kwargs)
                if isinstance(answered, Future):
                    cast("Future[Any]", answered).result(5)
                host.set_role("sg", "player")
                return answered

            patched.setattr(writer, method, demoted)
            await _send_json(sg_ch, {**message, "request_id": "r1"})
            # Finishing changes the character, which is pushed before the role is.
            while "role" not in (pushed := await _recv_json(sg_ch)):
                assert pushed["type"] == "view_update"
            assert (pushed["type"], pushed["role"]) == ("view_update", "player")
            await quiet()
        host.set_role("sg", "storyguide")
        assert (await _recv_json(sg_ch))["role"] == "storyguide"

    # Closed to questions before the writer's open transaction is waited for.
    revoke, still_open = writer.revoke, list[bool]()

    def waits(seat_id: str) -> None:
        still_open.append(host.registry.current_state(seat_id) is not None)
        revoke(seat_id)

    monkeypatch.setattr(writer, "revoke", waits)
    audit, closed = tmp_path / "audit.jsonl", threading.Event()
    monkeypatch.setattr(host, "_audit_path", audit)

    def end(_: RollEvent) -> None:
        host.revoke_seat("sg")
        closed.wait(5)

    writer.on_roll(end)
    # The character finished is one version on.
    await _send_json(sg_ch, {**asked, "read": {"ch-ana": 3}, "request_id": "r2"})
    assert (await _recv_json(sg_ch))["code"] == "revoked"
    with pytest.raises(ChannelClosed):
        await sg_ch.receive()
    assert still_open == [False]
    closed.set()
    # The roll was made, so it is in the audit log though nobody was told.
    writer.close()
    events = [json.loads(line) for line in audit.read_text("utf-8").splitlines()]
    assert [e["outcome"] for e in events if e["event"] == "roll_ability"] == ["applied"]
    sg_pipe.close_peer()


async def test_pushed_change_events_reach_only_seats_that_can_read_them(
    host: RemoteHost, writer: SingleWriter, identity: ident.HostIdentity
) -> None:
    ana_ch, ana_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "ana", role="player"
    )
    sg_ch, sg_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "sg", role="storyguide"
    )

    await _send_json(
        sg_ch,
        {
            "type": "put",
            "request_id": "hid1",
            "kind": "covenant",
            "id": "cov-hidden",
            "fields": {
                "name": "Secret Covenant II",
                "known": False,
                "storyguide_id": "sg",
            },
            "read": {"cov-hidden": 1},
            "words": "Hidden edit.",
            "as_role": "storyguide",
        },
    )
    seen_sg = [await _recv_json(sg_ch), await _recv_json(sg_ch)]
    sg_push = next(m for m in seen_sg if m["type"] == "view_update")
    assert any(
        r["fields"]["name"] == "Secret Covenant II" for r in sg_push["view"]["records"]
    )

    # Ana receives no push for a hidden record they cannot read.
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(ana_ch.receive(), timeout=0.2)

    # Host edits Ana's character: Ana receives the update, still without hidden secrets.
    res2 = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-ana": 1}),
            record=Character(
                id="ch-ana",
                name="Tytalus Updated",
                owner="ana",
                covenant_id="cov-1",
                secrets=(Secret(id="s-1", title="Plot", text="Hidden."),),
                private_notes="Ana's note.",
            ),
            words="Renamed.",
        )
    ).result(5)
    assert isinstance(res2, Applied)

    ana_push = await _recv_json(ana_ch)
    assert ana_push["type"] == "view_update"
    raw_text = json.dumps(ana_push)
    assert "Tytalus Updated" in raw_text
    assert "Secret Covenant" not in raw_text
    assert "Hidden." not in raw_text

    ana_pipe.close_peer()
    sg_pipe.close_peer()


async def test_role_change_pushes_new_view_and_readmitting_closes_old_device(
    host: RemoteHost,
    saga_path: Path,
    identity: ident.HostIdentity,
) -> None:
    ana_ch, ana_pipe, _ = await _join_and_sign_in(
        host, identity.pin, "ana", role="player"
    )

    # set_role pushes the storyguide view first; an in-flight Put built
    # from the player view (as_role="player") is still refused as stale and
    # never wipes ch-ana's hidden secrets.
    host.set_role("ana", "storyguide")
    update = await _recv_json(ana_ch)
    assert update["type"] == "view_update"
    assert update["role"] == "storyguide"
    assert "Hidden." in json.dumps(update["view"])

    await _send_json(
        ana_ch,
        {
            "type": "put",
            "request_id": "race-role",
            "kind": "character",
            "id": "ch-ana",
            "fields": {"name": "Tytalus Race", "owner": "ana", "covenant_id": "cov-1"},
            "read": {"ch-ana": 1},
            "words": "Stale player edit.",
            "as_role": "player",
        },
    )
    race_res = await _recv_result(ana_ch, "race-role")
    assert race_res["status"] == "refused"
    assert race_res["reason"] == "stale"
    with SagaReader.open(saga_path) as saga:
        assert len(saga.get(Character, "ch-ana").record.secrets) == 1
        assert saga.get(Character, "ch-ana").record.name == "Tytalus"

    _ = await _recv_json(ana_ch)

    # Re-inviting and calling approve_seat closes the old device's live session.
    invite2 = host.issue_invite("ana", "player", "wss://example.invalid")
    salt = os.urandom(16).hex()
    digest = hash_passcode(PASSCODE, bytes.fromhex(salt))
    new_ch, new_pipe = await _connect(host, identity.pin)
    await _send_json(
        new_ch,
        {
            "type": "redeem_invite",
            "invite": invite2,
            "passcode_salt": salt,
            "passcode_digest": digest,
        },
    )
    assert (await _recv_json(new_ch))["type"] == "pending_approval"
    host.approve_seat("ana")

    approved_new = await _recv_json(new_ch)
    assert approved_new["type"] == "approved"
    closed_msg = await _recv_json(ana_ch)
    assert closed_msg["type"] == "error"
    assert closed_msg["code"] == "revoked"

    ana_pipe.close_peer()
    new_pipe.close_peer()


async def test_picture_serving_and_read_only_saga_never_leak_secrets_or_paths(
    tmp_path: Path, identity: ident.HostIdentity
) -> None:
    path = tmp_path / "SecretSaga.armarius"
    large_png = b"\x89PNG\r\n\x1a\n" + b"\x42" * 80_000
    with SagaStore.create(path, INFO) as saga, saga.write() as tx:
        shown = tx.keep_picture("portraits", large_png)
        hidden = tx.keep_picture("portraits", b"\x89PNG\r\n\x1a\nhidden")
        tx.put(Character(id="ch-ana", name="Tytalus", owner="ana", portrait=shown))
        tx.put(Character(id="ch-spy", name="Spy", known=False, portrait=hidden))
        tx.write_diary("", "Started.")

    audit_path = tmp_path / "audit.jsonl"
    writer = SingleWriter(path, dice=SeededDice(1220))
    remote = RemoteHost(
        writer=writer, saga_path=path, identity=identity, audit_path=audit_path
    )
    try:
        ch, pipe, _ = await _join_and_sign_in(
            remote, identity.pin, "ana", role="player"
        )
        await _send_json(
            ch, {"type": "get_picture", "request_id": "pic1", "name": shown}
        )
        pic = await _recv_json(ch)
        assert pic["type"] == "picture"
        assert base64.b64decode(pic["data_b64"]) == large_png

        await _send_json(
            ch, {"type": "get_picture", "request_id": "pic2", "name": hidden}
        )
        hidden_reply = await _recv_json(ch)
        await _send_json(
            ch, {"type": "get_picture", "request_id": "pic3", "name": "0" * 64 + ".png"}
        )
        missing_reply = await _recv_json(ch)
        assert hidden_reply["type"] == missing_reply["type"] == "picture_error"
        assert hidden_reply["message"] == missing_reply["message"]

        audit_text = audit_path.read_text(encoding="utf-8")
        assert (
            '"event":"sign_in"' in audit_text
            and PASSCODE not in audit_text
            and "SecretSaga" not in audit_text
        )
        pipe.close_peer()
    finally:
        remote.stop()
        writer.close()

    path.chmod(0o444)
    try:
        ro_writer = SingleWriter(path, dice=SeededDice(1220))
        ro_remote = RemoteHost(writer=ro_writer, saga_path=path, identity=identity)
        try:
            ro_ch, ro_pipe, _ = await _join_and_sign_in(
                ro_remote, identity.pin, "ana", role="player"
            )
            await _send_json(
                ro_ch,
                {
                    "type": "create",
                    "request_id": "ro1",
                    "kind": "character",
                    "fields": {"name": "Blocked", "owner": "ana"},
                    "words": "Should fail.",
                    "as_role": "player",
                },
            )
            ro_res = await _recv_result(ro_ch, "ro1")
            assert (ro_res["status"], ro_res["reason"]) == ("refused", "invalid")
            assert (
                "SecretSaga" not in ro_res["words"]
                and "readonly" not in ro_res["words"].lower()
            )
            ro_pipe.close_peer()
        finally:
            ro_remote.stop()
            ro_writer.close()
    finally:
        path.chmod(0o666)


async def test_abuse_limits_peer_key_and_loopback_websocket_over_wire(
    writer: SingleWriter, saga_path: Path, identity: ident.HostIdentity
) -> None:
    assert client_peer_key("127.0.0.1", "10.0.0.1, 203.0.113.7") == "203.0.113.7"
    assert (
        client_peer_key("127.0.0.1", "2001:db8:abcd:1234::5678")
        == "2001:db8:abcd:1234::/64"
    )

    remote = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(
            max_strikes=2,
            max_message=4096,
            max_connections=3,
            max_per_address=2,
            max_creates_per_window=1,
        ),
        max_in_flight=1,
    )
    try:
        with pytest.raises(ValueError, match="loopback"):
            remote.start_websocket(host="0.0.0.0")

        # Exercise max_in_flight cap on a signed-in seat while the writer is held.
        seat_ch, seat_pipe, _ = await _join_and_sign_in(
            remote, identity.pin, "ana", role="player"
        )
        entered, release = threading.Event(), threading.Event()

        def hold(_: ChangeEvent) -> None:
            entered.set()
            release.wait(5)

        writer.on_change(hold)
        blocker = writer.submit(
            Create(actor=Desk(), record=Covenant(id="", name="Hold"), words="Hold.")
        )
        assert entered.wait(5)
        await _send_json(
            seat_ch,
            {
                "type": "create",
                "request_id": "inflight-1",
                "kind": "character",
                "fields": {"name": "One", "owner": "ana"},
                "words": "One.",
                "as_role": "player",
            },
        )
        await _send_json(
            seat_ch,
            {
                "type": "create",
                "request_id": "inflight-2",
                "kind": "character",
                "fields": {"name": "Two", "owner": "ana"},
                "words": "Two.",
                "as_role": "player",
            },
        )
        rate_err = await _recv_json(seat_ch)
        assert (rate_err["type"], rate_err["code"], rate_err["request_id"]) == (
            "error",
            "rate_limited",
            "inflight-2",
        )
        release.set()
        writer.off_change(hold)
        assert isinstance(blocker.result(5), Applied)
        assert (await _recv_result(seat_ch, "inflight-1"))["status"] == "applied"

        # Second create in the same window hits max_creates_per_window.
        await _send_json(
            seat_ch,
            {
                "type": "create",
                "request_id": "cap-2",
                "kind": "character",
                "fields": {"name": "OverCap", "owner": "ana"},
                "words": "Over cap.",
                "as_role": "player",
            },
        )
        cap_err = await _recv_json(seat_ch)
        assert (cap_err["type"], cap_err["code"], cap_err["request_id"]) == (
            "error",
            "rate_limited",
            "cap-2",
        )
        seat_pipe.close_peer()

        # Real WebSocket listener on 127.0.0.1 carrying pinned TLS 1.3 over Wire.
        port = remote.start_websocket(host="127.0.0.1", port=0)
        async with (
            aiohttp.ClientSession() as client,
            client.ws_connect(f"http://127.0.0.1:{port}/ws") as ws,
        ):

            async def _recv() -> bytes:
                msg = await ws.receive()
                if msg.type is aiohttp.WSMsgType.BINARY:
                    return bytes(msg.data)
                raise ChannelClosed("closed")

            wire = CallableWire(send=ws.send_bytes, receive=_recv)
            channel = await SecureChannel.connect(wire, identity.pin)
            assert channel.version() == "TLSv1.3"
            await channel.send(b"{bad1")
            assert (await _recv_json(channel))["code"] == "malformed"
            await channel.send(b"{bad2")
            assert (await _recv_json(channel))["code"] == "malformed"
            with pytest.raises(ChannelError):
                await asyncio.wait_for(channel.receive(), timeout=2)
    finally:
        remote.stop()


async def test_connection_gate_message_rate_limit_and_open_saga_close(
    saga_path: Path, identity: ident.HostIdentity
) -> None:
    from armarius.gui.open_saga import OpenSaga

    open_saga = OpenSaga(saga_path)
    remote = RemoteHost(
        writer=open_saga.writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(
            max_connections=3,
            max_per_address=1,
            messages_per_window=2,
            max_strikes=10,
        ),
    )
    open_saga.on_close(remote.stop)
    try:
        ch1, pipe1 = await _connect(remote, identity.pin, peer="203.0.113.9")
        # Second connection from the same address is dropped by ConnectionGate.
        with pytest.raises((ChannelError, TimeoutError)):
            await asyncio.wait_for(
                _connect(remote, identity.pin, peer="203.0.113.9"), timeout=1.0
            )

        # Third message in the same window hits messages_per_window.
        await _send_json(ch1, {"type": "get_view", "request_id": "m1"})
        assert (await _recv_json(ch1))["code"] == "unauthenticated"
        await _send_json(ch1, {"type": "get_view", "request_id": "m2"})
        assert (await _recv_json(ch1))["code"] == "unauthenticated"
        await _send_json(ch1, {"type": "get_view", "request_id": "m3"})
        rate_msg = await _recv_json(ch1)
        assert rate_msg["code"] == "rate_limited"
        assert "Too many messages" in rate_msg["message"]
        pipe1.close_peer()
    finally:
        open_saga.close()

    assert not remote._thread.is_alive()


async def test_bare_characteristic_roll_and_older_ability_message_over_wire(
    host: RemoteHost,
    identity: ident.HostIdentity,
) -> None:
    """Omitting `ability_id` rolls a bare Characteristic over wire with no
    untrained botch dice, refuses `detail` or `specialty=True` in both
    `roll_ability` and `base_botch_dice`, rejects empty `ability_id` or an
    Ability roll omitting `specialty`, and rolls that Ability when `ability_id`
    and `specialty` are given."""
    ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")

    async def ask(message: dict[str, Any]) -> dict[str, Any]:
        await _send_json(ana_ch, message)
        return await _recv_json(ana_ch)

    bare: dict[str, Any] = {
        "type": "roll_ability",
        "character_id": "ch-ana",
        "read": {"ch-ana": 1},
        "realm": "mundane",
        "aura": 0,
        "mode": "stress",
        "characteristic": "perception",
        "ease_factor": 9,
    }
    base = await ask(
        {
            "type": "base_botch_dice",
            "request_id": "bq1",
            "roll": bare,
            "as_role": "player",
        }
    )
    assert (base["type"], base["can_botch"]) == ("botch_dice", True)
    assert [(line["source_id"], line["amount"]) for line in base["lines"]] == [
        ("base", 1)
    ]

    rolled = await ask(
        {**bare, "request_id": "br1", "as_role": "player", "cant_botch": True}
    )
    assert (rolled["request_id"], rolled["status"]) == ("br1", "applied")
    (made,) = rolled["rolls"]
    assert [line["source_id"] for line in made["lines"]] == ["perception"]
    assert made["botch_dice"] == base["lines"]
    assert made["margin"] == made["total"] - 9
    assert made["met"] == (made["margin"] >= 0)

    # Refusals on bare Characteristic roll in both roll_ability and base_botch_dice.
    for extra, words in (
        ({"detail": "Normandy"}, "A Characteristic roll takes no Ability detail."),
        ({"specialty": True}, "A Characteristic roll takes no specialty."),
    ):
        bad_roll = await ask(
            {**bare, **extra, "request_id": "br2", "as_role": "player"}
        )
        assert (bad_roll["status"], bad_roll["reason"], bad_roll["words"]) == (
            "refused",
            "invalid",
            words,
        )
        bad_q = await ask(
            {
                "type": "base_botch_dice",
                "request_id": "bq2",
                "roll": {**bare, **extra},
                "as_role": "player",
            }
        )
        assert (bad_q["type"], bad_q["reason"], bad_q["words"]) == (
            "botch_dice_refused",
            "invalid",
            words,
        )

    # Empty string ability_id and an Ability roll omitting specialty are malformed.
    for bad_msg in (
        {**bare, "ability_id": "", "request_id": "br3", "as_role": "player"},
        {
            **bare,
            "ability_id": "ab_awareness",
            "request_id": "br4",
            "as_role": "player",
        },
    ):
        malformed = await ask(bad_msg)
        assert (malformed["type"], malformed["code"]) == ("error", "malformed")

    # A message naming `ability_id` and `specialty` rolls that Ability.
    older = await ask(
        {**LOOK, "request_id": "old1", "as_role": "player", "cant_botch": True}
    )
    assert (older["request_id"], older["status"]) == ("old1", "applied")
    assert [line["page"] for line in older["rolls"][0]["lines"]] == [158, 161]
    ana_pipe.close_peer()


async def test_claimed_circumstances_over_wire(
    saga_path: Path,
    identity: ident.HostIdentity,
    tmp_path: Path,
) -> None:
    """A claim changes every message that rolls or asks about a roll; one
    nothing declares is refused without naming it, and a bad list is malformed.
    A message without the field rolls with none (`LOOK` has none)."""
    pack = tmp_path / "pack"
    sight = {"kind": "circumstance", "circumstance": "sight"}
    ability = {"total": "ability", "when": sight}
    entry = {
        "id": "vf_from_elsewhere",
        "kind": "virtue",
        "name": "Eagle Eyes",
        "size": "minor",
        "category": "general",
        "page": 8,
        "modifiers": [
            {**ability, "amount": 3},
            {**ability, "amount": 1, "affects": "botch_dice"},
            {"total": "formulaic_casting", "amount": 3, "when": sight},
        ],
    }
    catalog = made_up_pack(pack, entry, base=load_definitive_edition())
    writer = SingleWriter(saga_path, dice=SeededDice(1220), catalog=catalog)
    host = RemoteHost(
        writer=writer,
        saga_path=saga_path,
        identity=identity,
        limits=Limits(max_message=4096, max_strikes=99),
    )
    cast: dict[str, Any] = {
        "type": "cast_spell",
        "character_id": "ch-ana",
        "read": {"ch-ana": 1},
        "realm": "mundane",
        "aura": 0,
        "mode": "simple",
        "spell_id": "spell_pilum_of_fire",
        "within_focus": False,
    }
    try:
        ana_ch, ana_pipe, _ = await _join_and_sign_in(host, identity.pin, "ana")

        async def ask(roll: dict[str, Any], *claimed: Any) -> list[dict[str, Any]]:
            chosen = {**roll, "claimed_circumstances": claimed} if claimed else roll
            envelope = {"request_id": "r1", "as_role": "player"}
            answers: list[dict[str, Any]] = []
            for message in (
                {**chosen, **envelope},
                {"type": "base_botch_dice", "roll": chosen, **envelope},
            ):
                await _send_json(ana_ch, message)
                answers.append(await _recv_json(ana_ch))
            return answers

        def added(lines: list[dict[str, Any]]) -> list[tuple[str, int, int]]:
            return [
                (line["label"], line["amount"], line["page"])
                for line in lines
                if line["book"] == "House Rules"
            ]

        for roll, more_botch_dice in ((LOOK, [("Eagle Eyes", 1, 8)]), (cast, [])):
            rolled, base = await ask(roll, "sight")
            (made,) = rolled["rolls"]
            assert made["claimed_circumstances"] == ["sight"]
            assert added(made["lines"]) == [("Eagle Eyes", 3, 8)]
            assert added(base["lines"]) == more_botch_dice
            rolled, base = await ask(roll)
            (made,) = rolled["rolls"]
            assert made["claimed_circumstances"] == []
            assert added([*made["lines"], *base["lines"]]) == []

        for roll in (LOOK, cast, BRAVE, HEARD):
            for answer in await ask(roll, "moonlight"):
                assert (answer["reason"], answer["words"]) == (
                    "invalid",
                    "A circumstance claimed on this roll changes nothing on it.",
                )
            for bad in (
                ["sight", "sight"],
                ["Not Plain!"],
                [1],
                [f"c{n}" for n in range(51)],
            ):
                for answer in await ask(roll, *bad):
                    assert (answer["type"], answer["code"]) == ("error", "malformed")
                    assert "Not Plain!" not in answer["message"]
        ana_pipe.close_peer()
    finally:
        host.stop()
        writer.close()
