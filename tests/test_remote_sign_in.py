"""How a player's computer joins the hosted saga and signs in
(docs/threat-model-remote-seats.md): what an Invite, a Device credential and a
passcode each let in, and what every refusal says."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from threading import Thread
from typing import Any

import pytest
from seat_kit import (
    PASSCODE,
    Computer,
    connect,
    join,
    new_identity,
    only_request,
    recv_json,
    recv_result,
    seat_player,
    send_json,
)

from armarius.commands import SingleWriter
from armarius.remote import (
    InviteError,
    LockedOut,
    Passcode,
    RemoteHost,
    SeatRegistry,
    WireProtocolError,
    decode_client_message,
    decode_invite,
    encode_invite,
    hash_credential,
    passcode_proof,
    suggest_passcode,
)
from armarius.remote.identity import HostIdentity
from armarius.remote.limits import Limits
from armarius.remote.protocol import PROTOCOL_VERSION
from armarius.remote.registry import Challenge, PasscodeChanged, SeatState
from armarius.remote.secure import ChannelError
from armarius.seats import Role

SAGA = "5a6a"
ADDRESS = "wss://example.invalid"
HOUR = 3600.0
FOUNDED = {
    "type": "create",
    "kind": "covenant",
    "fields": {"name": "Durenmar"},
    "words": "Founded.",
    "as_role": "storyguide",
}


@pytest.fixture
def identity() -> HostIdentity:
    return new_identity()


@pytest.fixture
def audit(tmp_path: Path) -> Path:
    return tmp_path / "audit.jsonl"


class _Clock:
    """The host's clock, which stands still until a test moves it."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> _Clock:
    return _Clock()


@pytest.fixture
def host(
    path: Path,
    writer: SingleWriter,
    identity: HostIdentity,
    audit: Path,
    clock: _Clock,
) -> Iterator[RemoteHost]:
    remote = RemoteHost(
        writer=writer,
        saga_path=path,
        identity=identity,
        limits=Limits(max_strikes=12, max_per_address=8),
        clock=clock,
        audit_path=audit,
    )
    yield remote
    remote.stop()


class _Clocks:
    """The registry's two clocks, and a registry with a Player, Ana."""

    def __init__(self) -> None:
        self.now = 100.0
        self.wall = 1_000_000.0
        self.pin = new_identity().pin
        self.registry = SeatRegistry(
            self.pin, SAGA, clock=lambda: self.now, wall_clock=lambda: self.wall
        )
        self.passcode = Passcode.of(PASSCODE)
        self.registry.add_player("ana", "player", self.passcode)

    def redeem(self, credential: str) -> str:
        """The id of a computer that now waits."""
        invite = self.registry.issue_invite("ana", ADDRESS)
        self.registry.redeem_invite(invite, hash_credential(credential), "Study")
        return self.registry.join_requests()[-1].computer_id

    def prove(self, credential: str, digest: str | None = None) -> None:
        challenge = self.registry.start_sign_in(SAGA, "ana", credential)
        self.registry.finish_sign_in(
            challenge,
            passcode_proof(digest or self.passcode.digest, challenge.nonce, self.pin),
        )


async def test_a_computer_joins_with_a_credential_the_host_is_never_sent_before(
    host: RemoteHost, identity: HostIdentity, audit: Path
) -> None:
    host.add_player("ana", "player", PASSCODE)
    invite = host.issue_invite("ana", ADDRESS)
    computer = Computer(identity.pin)
    lost, lost_pipe = await connect(host, identity.pin)
    for name in ("", " laptop", "Ana's\nlaptop", "x" * 61):
        assert (await computer.redeem(lost, invite, name))["code"] == "malformed"
    waiting = await computer.redeem(lost, invite, "Ana's laptop")
    assert (waiting["type"], waiting["status"]) == ("join_status", "waiting")
    assert len(waiting["words"]) == 3
    lost_pipe.close_peer()

    # The storyguide is shown the words the player reads out, and nothing that
    # signs in.
    asked = only_request(host)
    assert (asked.seat_id, asked.role, asked.computer, list(asked.words)) == (
        "ana",
        "player",
        "Ana's laptop",
        waiting["words"],
    )
    for secret in (computer.credential, hash_credential(computer.credential)):
        assert secret not in repr(asked)

    # On another connection, as after a lost reply or a restarted app.
    channel, pipe = await connect(host, identity.pin)
    assert await computer.status(channel) == waiting
    assert (await computer.hello(channel))["code"] == "unauthenticated"
    host.approve_computer(asked.computer_id)
    approved = await computer.status(channel)
    assert (approved["status"], approved["seat_id"]) == ("approved", "ana")
    welcome = await computer.sign_in(channel)
    assert (welcome["type"], welcome["seat_id"]) == ("welcome", "ana")
    pipe.close_peer()
    entries = [json.loads(line) for line in audit.read_text("utf-8").splitlines()]
    assert {entry["event"]: entry["computer_id"] for entry in entries} == {
        "add_player": "",
        "issue_invite": "",
        "redeem_invite": asked.computer_id,
        "approve": asked.computer_id,
        "sign_in": asked.computer_id,
    }

    said = json.dumps([waiting, approved, welcome]) + audit.read_text("utf-8")
    code = decode_invite(invite).code
    for secret in (computer.credential, code, PASSCODE, "laptop"):
        assert secret not in audit.read_text("utf-8")
    # A word can be part of "player", or be an event's name ("approve"), so
    # match it whole, outside the event names checked above.
    logged = " ".join(
        str(value)
        for entry in entries
        for key, value in entry.items()
        if key != "event"
    )
    for word in waiting["words"]:
        assert not re.search(rf"\b{word}\b", logged)
    assert computer.credential not in said


def test_a_refused_redeem_leaves_the_invite_for_the_computer_it_was_made_for() -> None:
    held = _Clocks()
    registry, mine = held.registry, hash_credential("mine")
    invite = registry.issue_invite("ana", ADDRESS)
    code = decode_invite(invite).code
    registry.add_player("ben", "player", Passcode.of(PASSCODE))
    taken = held.redeem("taken")
    for altered, words in (
        (encode_invite(ADDRESS, held.pin, code, "ben", SAGA), "unknown or has already"),
        (encode_invite(ADDRESS, held.pin, code, "ana", "ffff"), "Another saga"),
        (encode_invite(ADDRESS, "0" * 64, code, "ana", SAGA), "another host key"),
        ("armarius://5.3/invite/abc", "5.x"),
    ):
        with pytest.raises(InviteError, match=words):
            registry.redeem_invite(altered, mine, "Study")
    # Two computers that share a credential couldn't be told apart.
    with pytest.raises(InviteError, match="of its own"):
        registry.redeem_invite(invite, hash_credential("taken"), "Study")
    assert [asked.computer_id for asked in registry.join_requests()] == [taken]

    assert registry.redeem_invite(invite, mine, "Study").state == "waiting"
    with pytest.raises(InviteError, match="already been used"):
        registry.redeem_invite(invite, hash_credential("other"), "Study")


def test_invites_and_requests_lapse_by_the_wall_clock() -> None:
    held = _Clocks()
    registry = held.registry
    invite = registry.issue_invite("ana", ADDRESS)
    held.wall += 24 * HOUR
    with pytest.raises(InviteError, match="unknown or has already"):
        registry.redeem_invite(invite, hash_credential("late"), "Study")

    waits, turned_away, let_in = (held.redeem(name) for name in ("a", "b", "c"))
    registry.reject(turned_away)
    registry.approve(let_in, admission=1)
    assert [registry.join_status(SAGA, name).state for name in ("a", "b", "c")] == [
        "waiting",
        "rejected",
        "approved",
    ]
    with pytest.raises(InviteError, match="Sign-in refused"):
        registry.start_sign_in(SAGA, "ana", "b")
    # Turned away by mistake, it may ask again with another Invite.
    turned_away = held.redeem("b")
    assert registry.join_status(SAGA, "b").state == "waiting"
    registry.reject(turned_away)
    held.wall += HOUR
    # One never seen is told the same as one that lapsed.
    assert [
        registry.join_status(SAGA, name).state for name in ("a", "b", "c", "d")
    ] == [
        "lapsed",
        "lapsed",
        "approved",
        "lapsed",
    ]
    for computer_id in (waits, turned_away, let_in):
        with pytest.raises(InviteError, match="no longer waiting"):
            registry.approve(computer_id, admission=1)


def test_a_wrong_passcode_locks_only_the_computer_that_sent_it() -> None:
    held = _Clocks()
    registry = held.registry
    for name in ("laptop", "desktop"):
        registry.approve(held.redeem(name), admission=1)

    for wait in (2, 4, 8, 16, 32, 64, 64):
        with pytest.raises(LockedOut, match="Wrong passcode") as caught:
            held.prove("laptop", digest="00" * 32)
        assert caught.value.wait_seconds == wait
        with pytest.raises(LockedOut, match="Too many") as caught:
            registry.start_sign_in(SAGA, "ana", "laptop")
        assert caught.value.wait_seconds == wait
        held.prove("desktop")
        held.now += wait
    held.prove("laptop")
    with pytest.raises(LockedOut) as caught:
        held.prove("laptop", digest="00" * 32)
    assert caught.value.wait_seconds == 2

    # A proof begun before the lock counts for nothing while it lasts.
    held.now += 2
    early = registry.start_sign_in(SAGA, "ana", "laptop")
    with pytest.raises(LockedOut):
        held.prove("laptop", digest="00" * 32)
    with pytest.raises(LockedOut, match="Too many"):
        registry.finish_sign_in(
            early, passcode_proof(held.passcode.digest, early.nonce, held.pin)
        )


def test_rotating_the_host_key_ends_every_invite_and_credential() -> None:
    held = _Clocks()
    registry = held.registry
    registry.approve(held.redeem("laptop"), admission=1)
    held.redeem("desktop")
    old = registry.issue_invite("ana", ADDRESS)
    registry.rotate_pin(new_identity().pin)
    with pytest.raises(InviteError, match="Sign-in refused"):
        registry.start_sign_in(SAGA, "ana", "laptop")
    assert registry.join_requests() == ()
    with pytest.raises(InviteError, match="another host key"):
        registry.redeem_invite(old, hash_credential("new"), "Study")
    code = decode_invite(old).code
    with pytest.raises(InviteError, match="unknown or has already"):
        registry.redeem_invite(
            encode_invite(ADDRESS, registry.pin, code, "ana", SAGA),
            hash_credential("new"),
            "Study",
        )


@pytest.mark.parametrize(
    "opening", ["redeem_invite", "get_join_status", "hello", "request_reset"]
)
def test_an_app_of_another_version_is_told_which_side_is_older(opening: str) -> None:
    shapes: tuple[dict[str, Any], ...] = ({}, {"something": ["from", "a later one"]})
    for extra in shapes:
        for protocol, older in (
            ({"protocol": PROTOCOL_VERSION + 1}, "host"),
            ({"protocol": PROTOCOL_VERSION - 1}, "seat"),
            ({}, "seat"),
        ):
            with pytest.raises(WireProtocolError) as caught:
                decode_client_message(
                    json.dumps({"type": opening, **protocol, **extra}).encode()
                )
            assert (caught.value.code, caught.value.older) == ("other_version", older)
    for unreadable in (PROTOCOL_VERSION, str(PROTOCOL_VERSION + 1), True):
        with pytest.raises(WireProtocolError) as caught:
            decode_client_message(
                json.dumps({"type": opening, "protocol": unreadable}).encode()
            )
        assert caught.value.code == "malformed"


async def test_sign_in_refusals_over_the_wire(
    host: RemoteHost, identity: HostIdentity, clock: _Clock
) -> None:
    host.add_player("ana", "player", PASSCODE)
    channel, pipe = await connect(host, identity.pin)
    ana = await join(host, identity.pin, "ana", channel)

    # An address kept from another evening may lead to another saga.
    saga_id, ana.saga_id = ana.saga_id, "ffff"
    for ask in (ana.hello, ana.status, ana.request_reset):
        assert (await ask(channel))["code"] == "other_saga"
    ana.saga_id = saga_id

    hello = {"type": "hello", "protocol": PROTOCOL_VERSION + 1}
    await send_json(channel, hello)
    refused = await recv_json(channel)
    assert (refused["code"], refused["older"]) == ("other_version", "host")

    stranger = Computer(identity.pin, seat_id="ana", saga_id=saga_id)
    assert (await stranger.hello(channel))["code"] == "unauthenticated"
    assert (await stranger.status(channel))["status"] == "lapsed"

    # Only a computer let in may say the passcode is forgotten.
    assert (await stranger.request_reset(channel))["code"] == "unauthenticated"
    assert host.registry.pending_resets() == ()
    assert (await ana.request_reset(channel))["type"] == "reset_requested"
    assert host.registry.pending_resets() == ("ana",)

    wrong = await ana.sign_in(channel, "not-the-passcode-at-all")
    assert (wrong["code"], wrong["wait_seconds"]) == ("locked", 2)
    # The lock is penalty enough: asking again doesn't end the connection.
    for _ in range(14):
        assert (await ana.hello(channel))["code"] == "locked"
    clock.now += 2
    assert (await ana.sign_in(channel))["type"] == "welcome"
    # The passcode wasn't forgotten after all.
    assert host.registry.pending_resets() == ()
    pipe.close_peer()


async def test_a_players_computers_come_and_go_without_ending_each_other(
    host: RemoteHost, identity: HostIdentity
) -> None:
    host.add_player("sg", "storyguide", PASSCODE)
    first, first_pipe = await connect(host, identity.pin)
    await (await join(host, identity.pin, "sg", first)).sign_in(first)
    second, second_pipe = await connect(host, identity.pin)
    await (await join(host, identity.pin, "sg", second)).sign_in(second)

    for channel, name in ((first, "c1"), (second, "c2")):
        await send_json(channel, {**FOUNDED, "request_id": name})
        assert (await recv_result(channel, name))["status"] == "applied"

    turned_away = Computer(identity.pin)
    third, third_pipe = await connect(host, identity.pin)
    await turned_away.redeem(third, host.issue_invite("sg", ADDRESS))
    host.reject_computer(only_request(host).computer_id)
    assert (await turned_away.status(third))["status"] == "rejected"
    assert (await turned_away.hello(third))["code"] == "unauthenticated"

    unspent = host.issue_invite("sg", ADDRESS)
    host.revoke_seat("sg")
    for channel in (first, second):
        while (ended := await recv_json(channel))["type"] != "error":
            assert ended["type"] == "view_update"
        assert ended["code"] == "revoked"
    late = await Computer(identity.pin).redeem(third, unspent)
    assert late["code"] == "invalid_invite"
    for pipe in (first_pipe, second_pipe, third_pipe):
        pipe.close_peer()


def test_a_suggested_passcode_is_long_enough_and_drawn_afresh() -> None:
    drawn = {suggest_passcode() for _ in range(50)}
    assert len(drawn) == 50
    for salt, digest in (("0" * 31, "0" * 64), ("0" * 32, "A" * 64)):
        with pytest.raises(InviteError, match="hexadecimal"):
            Passcode(salt, digest)
    for passcode in drawn:
        assert len(passcode.split("-")) == 4
        Passcode.of(passcode)


NEW_PASSCODE = "criamon-walks-the-enigma"


async def test_a_changed_passcode_signs_the_players_other_computers_out(
    host: RemoteHost, identity: HostIdentity, audit: Path
) -> None:
    laptop, laptop_pipe, ana, _ = await seat_player(host, identity.pin, "ana")
    # A connection the laptop left open proved the old passcode too.
    left, left_pipe = await connect(host, identity.pin)
    assert (await ana.sign_in(left))["type"] == "welcome"
    desktop, desktop_pipe = await connect(host, identity.pin)
    other = await join(host, identity.pin, "ana", desktop)
    assert (await other.sign_in(desktop))["type"] == "welcome"
    ben, ben_pipe, _, _ = await seat_player(host, identity.pin, "ben")

    new = Passcode.of(NEW_PASSCODE)
    changed = await ana.change_passcode(laptop, new)
    assert changed == {"type": "passcode_changed", "request_id": "change"}
    for channel in (desktop, left):
        ended = await recv_json(channel)
        assert (ended["type"], ended["code"]) == ("error", "signed_out")
    for channel in (laptop, ben):
        await send_json(channel, {"type": "get_view", "request_id": "still"})
        assert (await recv_json(channel))["type"] == "view"

    again, again_pipe = await connect(host, identity.pin)
    assert (await other.sign_in(again, NEW_PASSCODE))["type"] == "welcome"
    late, late_pipe = await connect(host, identity.pin)
    assert (await ana.sign_in(late))["code"] == "locked"

    entries = audit.read_text("utf-8")
    asked = [entry for line in entries.splitlines() if (entry := json.loads(line))]
    (kept,) = [entry for entry in asked if entry["event"] == "change_passcode"]
    first_in = next(entry for entry in asked if entry["event"] == "sign_in")
    assert (kept["seat_id"], kept["outcome"]) == ("ana", "ok")
    assert kept["computer_id"] == first_in["computer_id"] != ""
    assert any(
        entry["event"] == "sign_in" and entry["outcome"] == "refused" for entry in asked
    )
    for secret in (PASSCODE, NEW_PASSCODE, new.salt, new.digest):
        assert secret not in entries

    # The storyguide's own, between a challenge and its proof, signs out too.
    between, between_pipe = await connect(host, identity.pin)
    challenge = await other.hello(between)
    host.set_passcode("ana", PASSCODE)
    proof = other.proof(challenge, NEW_PASSCODE)
    await send_json(between, {"type": "prove", "proof": proof})
    refused = await recv_json(between)
    assert (refused["type"], refused["code"]) == ("error", "signed_out")
    assert refused["message"] == "Your passcode changed on the host."
    between_pipe.close_peer()

    # That choice of the storyguide's signs every one of them out.
    for channel in (laptop, again):
        assert (await recv_json(channel))["code"] == "signed_out"
    back, back_pipe = await connect(host, identity.pin)
    assert (await ana.sign_in(back))["type"] == "welcome"
    pipes = (laptop_pipe, desktop_pipe, ben_pipe, again_pipe, late_pipe, back_pipe)
    for pipe in (*pipes, left_pipe):
        pipe.close_peer()


async def test_an_audit_log_that_cant_be_written_leaves_no_ended_seat_connected(
    host: RemoteHost, identity: HostIdentity, audit: Path
) -> None:
    laptop, laptop_pipe, ana, _ = await seat_player(host, identity.pin, "ana")
    desktop, desktop_pipe = await connect(host, identity.pin)
    other = await join(host, identity.pin, "ana", desktop)
    assert (await other.sign_in(desktop))["type"] == "welcome"
    ben, ben_pipe, _, _ = await seat_player(host, identity.pin, "ben")
    cy, cy_pipe, _, _ = await seat_player(host, identity.pin, "cy")
    audit.unlink()
    audit.mkdir()

    with pytest.raises(ChannelError):
        await ana.change_passcode(laptop, Passcode.of(NEW_PASSCODE))
    with pytest.raises(OSError):
        host.set_passcode("ben", NEW_PASSCODE)
    with pytest.raises(OSError):
        host.revoke_seat("cy")
    for channel, code in (
        (desktop, "signed_out"),
        (ben, "signed_out"),
        (cy, "revoked"),
    ):
        assert (await recv_json(channel))["code"] == code
    for pipe in (laptop_pipe, desktop_pipe, ben_pipe, cy_pipe):
        pipe.close_peer()


async def test_a_passcode_changes_only_for_a_seat_that_proves_the_old_one(
    host: RemoteHost, identity: HostIdentity, clock: _Clock
) -> None:
    host.add_player("ana", "player", PASSCODE)
    channel, pipe = await connect(host, identity.pin)
    ana = await join(host, identity.pin, "ana", channel)
    new = Passcode.of(NEW_PASSCODE)
    change: dict[str, Any] = {
        "type": "change_passcode",
        "request_id": "c1",
        "proof": "0" * 64,
        "salt": new.salt,
        "digest": new.digest,
    }
    for early in ({"type": "start_passcode_change", "request_id": "c0"}, change):
        await send_json(channel, early)
        assert (await recv_json(channel))["code"] == "unauthenticated"
    assert (await ana.sign_in(channel))["type"] == "welcome"

    # With no nonce to answer, there is nothing to prove it against.
    await send_json(channel, change)
    refused = await recv_json(channel)
    assert (refused["code"], refused["request_id"]) == ("unauthenticated", "c1")
    for part in ("proof", "salt", "digest"):
        await send_json(channel, {**change, part: change[part][:-1]})
        assert (await recv_json(channel))["code"] == "malformed"
        await send_json(channel, {**change, part: "Z" * len(change[part])})
        assert (await recv_json(channel))["code"] == "malformed"

    wrong = await ana.change_passcode(channel, new, old=NEW_PASSCODE)
    assert (wrong["code"], wrong["wait_seconds"]) == ("locked", 2)
    assert wrong["request_id"] == "change"
    locked = await ana.change_passcode(channel, new)
    assert (locked["code"], locked["request_id"]) == ("locked", "start")
    clock.now += 2
    wrong = await ana.change_passcode(channel, new, old=NEW_PASSCODE)
    assert (wrong["code"], wrong["wait_seconds"]) == ("locked", 4)
    # The seat plays on, and the old passcode holds.
    await send_json(channel, {"type": "get_view", "request_id": "still"})
    assert (await recv_json(channel))["type"] == "view"
    second, second_pipe = await connect(host, identity.pin)
    other = await join(host, identity.pin, "ana", second)
    assert (await other.sign_in(second))["type"] == "welcome"
    for each in (pipe, second_pipe):
        each.close_peer()


def test_a_new_passcode_clears_every_lock_and_the_request_for_one() -> None:
    held = _Clocks()
    registry = held.registry
    laptop, desktop = held.redeem("laptop"), held.redeem("desktop")
    waits = held.redeem("tablet")
    for computer_id in (laptop, desktop):
        registry.approve(computer_id, admission=1)

    def generation() -> int:
        """Of the laptop's sign-in."""
        state = registry.current_state(laptop)
        assert state is not None
        return state.generation

    def lock_and_ask() -> Challenge:
        early = registry.start_sign_in(SAGA, "ana", "desktop")
        with pytest.raises(LockedOut):
            held.prove("desktop", digest="00" * 32)
        registry.request_reset(SAGA, "ana", "desktop")
        return early

    def begun_before(early: Challenge) -> None:
        """Refused, and no guess at the passcode it never met."""
        assert registry.pending_resets() == ()
        with pytest.raises(PasscodeChanged):
            registry.finish_sign_in(early, "0" * 64)
        held.prove("desktop")

    early = lock_and_ask()
    first = generation()
    nonce = registry.start_passcode_change(laptop, first)
    proof = passcode_proof(held.passcode.digest, nonce.nonce, held.pin)
    same_salt = replace(held.passcode, digest="0" * 64)
    with pytest.raises(InviteError, match="salt of its own"):
        registry.change_passcode(nonce, proof, same_salt)
    held.passcode = Passcode.of(NEW_PASSCODE)
    second = registry.change_passcode(nonce, proof, held.passcode)
    begun_before(early)
    assert second == generation() != first
    # A sign-in that ended meanwhile is told nothing of the new passcode.
    with pytest.raises(InviteError, match="refused"):
        registry.start_passcode_change(laptop, first)
    with pytest.raises(PasscodeChanged):
        registry.change_passcode(nonce, proof, held.passcode)

    early = lock_and_ask()
    held.passcode = Passcode.of(PASSCODE)
    registry.set_passcode("ana", held.passcode)
    begun_before(early)
    assert generation() != second
    # One that waits is neither let in by it nor turned away.
    assert registry.current_state(waits) is None
    assert registry.waiting(waits).seat_id == "ana"
    with pytest.raises(InviteError, match="refused"):
        registry.start_passcode_change(waits, 0)
    # A revoked computer is refused alike, whatever became of the passcode.
    early = registry.start_sign_in(SAGA, "ana", "desktop")
    registry.set_passcode("ana", Passcode.of(NEW_PASSCODE))
    registry.mark_revoking_computer(early.computer_id)
    with pytest.raises(InviteError, match="Sign-in refused"):
        registry.finish_sign_in(early, "0" * 64)


@pytest.mark.parametrize("role", ["player", None])
async def test_a_seat_changed_as_it_signs_in_is_shown_only_what_it_may_see(
    host: RemoteHost,
    identity: HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
    role: Role | None,
) -> None:
    host.add_player("sg", "storyguide", PASSCODE)
    channel, pipe = await connect(host, identity.pin)
    computer = await join(host, identity.pin, "sg", channel)
    prove = host.registry.finish_sign_in

    def changed_meanwhile(challenge: Challenge, proof: str) -> SeatState:
        proved = prove(challenge, proof)
        if role is None:
            host.registry.revoke("sg")
        else:
            host.registry.set_role("sg", role)
        return proved

    monkeypatch.setattr(host.registry, "finish_sign_in", changed_meanwhile)
    answer = await computer.sign_in(channel)
    if role is None:
        assert (answer["type"], answer["code"]) == ("error", "revoked")
    else:
        assert (answer["type"], answer["role"]) == ("welcome", role)
    pipe.close_peer()


async def test_a_role_changed_during_an_approval_holds_at_the_writer_too(
    host: RemoteHost,
    writer: SingleWriter,
    identity: HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    host.add_player("sg", "player", PASSCODE)
    channel, pipe = await connect(host, identity.pin)
    computer = Computer(identity.pin)
    await computer.redeem(channel, host.issue_invite("sg", ADDRESS))
    promote = Thread(target=host.set_role, args=("sg", "storyguide"))
    admit = writer.admit

    def promoted_meanwhile(seat: str, role: Role) -> int:
        monkeypatch.setattr(writer, "admit", admit)
        promote.start()
        promote.join(timeout=0.3)
        return admit(seat, role)

    monkeypatch.setattr(writer, "admit", promoted_meanwhile)
    host.approve_computer(only_request(host).computer_id)
    promote.join()
    await computer.sign_in(channel)
    await send_json(channel, {**FOUNDED, "request_id": "c1"})
    assert (await recv_result(channel, "c1"))["status"] == "applied"
    pipe.close_peer()
