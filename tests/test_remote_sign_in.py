"""How a player's computer joins the hosted saga and signs in
(docs/threat-model-remote-seats.md): what an Invite, a Device credential and a
passcode each let in, and what every refusal says."""

from __future__ import annotations

import itertools
import json
import re
from collections.abc import Iterator
from pathlib import Path
from threading import Thread
from typing import Any

import pytest
from seat_kit import (
    PASSCODE,
    Computer,
    LoopPipe,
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
    Passcode,
    RemoteHost,
    WireProtocolError,
    decode_client_message,
    decode_invite,
    encode_invite,
    hash_credential,
    suggest_passcode,
)
from armarius.remote.identity import HostIdentity
from armarius.remote.limits import Limits
from armarius.remote.protocol import PROTOCOL_VERSION
from armarius.remote.registry import Challenge, PasscodeChanged, SeatState
from armarius.remote.secure import ChannelError, SecureChannel
from armarius.seats import Role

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
    """The host's two clocks, which stand still until a test moves them."""

    def __init__(self) -> None:
        self.now = 100.0
        self.wall_now = 1_000_000.0

    def __call__(self) -> float:
        return self.now

    def wall(self) -> float:
        return self.wall_now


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
        wall_clock=clock.wall,
        audit_path=audit,
    )
    yield remote
    remote.stop()


_PEERS = itertools.count(1)


async def _hello(
    host: RemoteHost, computer: Computer
) -> tuple[SecureChannel, LoopPipe, dict[str, Any]]:
    """A new connection, from an address of its own, and the host's answer."""
    channel, pipe = await connect(
        host, host.registry.pin, peer=f"10.0.0.{next(_PEERS)}"
    )
    return channel, pipe, await computer.hello(channel)


async def _prove(
    channel: SecureChannel,
    computer: Computer,
    challenge: dict[str, Any],
    passcode: str = PASSCODE,
) -> dict[str, Any]:
    assert challenge["type"] == "challenge", challenge
    proof = computer.proof(challenge, passcode)
    await send_json(channel, {"type": "prove", "proof": proof})
    return await recv_json(channel)


async def _sign_in(
    host: RemoteHost, computer: Computer, passcode: str = PASSCODE
) -> dict[str, Any]:
    channel, pipe, challenge = await _hello(host, computer)
    answer = await _prove(channel, computer, challenge, passcode)
    pipe.close_peer()
    return answer


async def _waiting(host: RemoteHost, channel: SecureChannel, who: Computer) -> str:
    """The id of a computer of Ana's that now waits."""
    answer = await who.redeem(channel, host.issue_invite("ana", ADDRESS))
    assert answer["status"] == "waiting", answer
    return host.registry.join_requests()[-1].computer_id


async def _redeem(
    channel: SecureChannel, invite: str, credential: str
) -> dict[str, Any]:
    """The answer to an Invite sent as it stands, readable or not."""
    await send_json(
        channel,
        {
            "type": "redeem_invite",
            "protocol": PROTOCOL_VERSION,
            "invite": invite,
            "credential_hash": hash_credential(credential),
            "computer": "Study",
        },
    )
    return await recv_json(channel)


def _refused(answer: dict[str, Any], words: str, code: str) -> None:
    assert (answer["type"], answer["code"]) == ("error", code), answer
    assert re.search(words, answer["message"]), answer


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


async def test_a_refused_redeem_leaves_the_invite_for_the_computer_it_was_made_for(
    host: RemoteHost, identity: HostIdentity
) -> None:
    host.add_player("ana", "player", PASSCODE)
    host.add_player("ben", "player", PASSCODE)
    channel, pipe = await connect(host, identity.pin)
    mine, holder = Computer(identity.pin), Computer(identity.pin)
    invite = host.issue_invite("ana", ADDRESS)
    parsed = decode_invite(invite)
    code, saga = parsed.code, parsed.saga_id
    taken = await _waiting(host, channel, holder)
    for altered, words, error in (
        (
            encode_invite(ADDRESS, identity.pin, code, "ben", saga),
            "unknown or has already",
            "invalid_invite",
        ),
        (
            encode_invite(ADDRESS, identity.pin, code, "ana", "ffff"),
            "Another saga",
            "other_saga",
        ),
        (
            encode_invite(ADDRESS, "0" * 64, code, "ana", saga),
            "another host key",
            "invalid_invite",
        ),
        ("armarius://5.3/invite/abc", "5.x", "invalid_invite"),
    ):
        _refused(await _redeem(channel, altered, mine.credential), words, error)
    # Two computers that share a credential couldn't be told apart.
    shared = await _redeem(channel, invite, holder.credential)
    _refused(shared, "of its own", "invalid_invite")
    assert [asked.computer_id for asked in host.registry.join_requests()] == [taken]

    assert (await mine.redeem(channel, invite))["status"] == "waiting"
    again = await _redeem(channel, invite, "other")
    _refused(again, "already been used", "invalid_invite")
    pipe.close_peer()


async def test_invites_and_requests_lapse_by_the_wall_clock(
    host: RemoteHost, identity: HostIdentity, clock: _Clock
) -> None:
    host.add_player("ana", "player", PASSCODE)
    channel, pipe = await connect(host, identity.pin)
    a, b, c, d = (Computer(identity.pin) for _ in range(4))
    invite = host.issue_invite("ana", ADDRESS)
    clock.wall_now += 24 * HOUR
    late = await _redeem(channel, invite, "late")
    _refused(late, "unknown or has already", "invalid_invite")

    waits = await _waiting(host, channel, a)
    turned_away = await _waiting(host, channel, b)
    let_in = await _waiting(host, channel, c)
    host.reject_computer(turned_away)
    host.approve_computer(let_in)
    assert [(await each.status(channel))["status"] for each in (a, b, c)] == [
        "waiting",
        "rejected",
        "approved",
    ]
    _refused(await b.hello(channel), "Sign-in refused", "unauthenticated")
    # Turned away by mistake, it may ask again with another Invite.
    turned_away = await _waiting(host, channel, b)
    assert (await b.status(channel))["status"] == "waiting"
    host.reject_computer(turned_away)
    clock.wall_now += HOUR
    # One never seen is told the same as one that lapsed.
    d.saga_id = a.saga_id
    assert [(await each.status(channel))["status"] for each in (a, b, c, d)] == [
        "lapsed",
        "lapsed",
        "approved",
        "lapsed",
    ]
    for computer_id in (waits, turned_away, let_in):
        with pytest.raises(InviteError, match="no longer waiting"):
            host.approve_computer(computer_id)
    pipe.close_peer()


async def test_a_wrong_passcode_locks_only_the_computer_that_sent_it(
    host: RemoteHost, identity: HostIdentity, clock: _Clock
) -> None:
    host.add_player("ana", "player", PASSCODE)
    channel, pipe = await connect(host, identity.pin)
    laptop, desktop = Computer(identity.pin), Computer(identity.pin)
    for each in (laptop, desktop):
        host.approve_computer(await _waiting(host, channel, each))
    pipe.close_peer()

    async def welcomed(computer: Computer) -> None:
        assert (await _sign_in(host, computer))["type"] == "welcome"

    async def wrong(computer: Computer, wait: int) -> None:
        answer = await _sign_in(host, computer, "not-the-passcode-at-all")
        _refused(answer, "Wrong passcode", "locked")
        assert answer["wait_seconds"] == wait

    for wait in (2, 4, 8, 16, 32, 64, 64):
        await wrong(laptop, wait)
        _, held, answer = await _hello(host, laptop)
        _refused(answer, "Too many", "locked")
        assert answer["wait_seconds"] == wait
        held.close_peer()
        await welcomed(desktop)
        clock.now += wait
    await welcomed(laptop)
    await wrong(laptop, 2)

    # A proof begun before the lock counts for nothing while it lasts.
    clock.now += 2
    early, held, challenge = await _hello(host, laptop)
    await wrong(laptop, 4)
    _refused(await _prove(early, laptop, challenge), "Too many", "locked")
    held.close_peer()


async def test_rotating_the_host_key_ends_every_invite_and_credential(
    host: RemoteHost, identity: HostIdentity
) -> None:
    host.add_player("ana", "player", PASSCODE)
    channel, pipe = await connect(host, identity.pin)
    laptop, desktop = Computer(identity.pin), Computer(identity.pin)
    host.approve_computer(await _waiting(host, channel, laptop))
    await _waiting(host, channel, desktop)
    old = host.issue_invite("ana", ADDRESS)
    pipe.close_peer()
    rotated = new_identity()
    host.rotate_host_key(rotated)
    channel, pipe = await connect(host, rotated.pin)
    _refused(await laptop.hello(channel), "Sign-in refused", "unauthenticated")
    assert host.registry.join_requests() == ()
    stale = await _redeem(channel, old, "new")
    _refused(stale, "another host key", "invalid_invite")
    parsed = decode_invite(old)
    remade = encode_invite(ADDRESS, rotated.pin, parsed.code, "ana", parsed.saga_id)
    answer = await _redeem(channel, remade, "new")
    _refused(answer, "unknown or has already", "invalid_invite")
    pipe.close_peer()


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
    host.set_passcode("ben", NEW_PASSCODE)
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


_Asked = tuple[SecureChannel, LoopPipe, dict[str, Any]]


async def _lock_and_ask(
    host: RemoteHost, channel: SecureChannel, computer: Computer
) -> _Asked:
    """Lock a computer out and have it say the passcode is forgotten; returns
    the sign-in it had begun before."""
    early = await _hello(host, computer)
    answer = await _sign_in(host, computer, "not-the-passcode-at-all")
    assert answer["code"] == "locked"
    assert (await computer.request_reset(channel))["type"] == "reset_requested"
    return early


async def _begun_before(
    host: RemoteHost, computer: Computer, early: _Asked, passcode: str
) -> None:
    """Refused, and no guess at the passcode it never met."""
    channel, pipe, _ = early
    assert host.registry.pending_resets() == ()
    await send_json(channel, {"type": "prove", "proof": "0" * 64})
    _refused(await recv_json(channel), "passcode changed", "signed_out")
    pipe.close_peer()
    assert (await _sign_in(host, computer, passcode))["type"] == "welcome"


async def test_a_new_passcode_clears_every_lock_and_the_request_for_one(
    host: RemoteHost, identity: HostIdentity
) -> None:
    host.add_player("ana", "player", PASSCODE)
    registry = host.registry
    channel, pipe = await connect(host, identity.pin)
    ana, other, tablet = (Computer(identity.pin) for _ in range(3))
    laptop = await _waiting(host, channel, ana)
    host.approve_computer(laptop)
    desktop = await _waiting(host, channel, other)
    host.approve_computer(desktop)
    waits = await _waiting(host, channel, tablet)
    # Signed in before anything is forgotten, as signing in drops the request.
    seat, seat_pipe = await connect(host, identity.pin, peer="10.1.0.1")
    assert (await ana.sign_in(seat))["type"] == "welcome"

    def generation() -> int:
        """Of the laptop's sign-in."""
        state = registry.current_state(laptop)
        assert state is not None
        return state.generation

    early = await _lock_and_ask(host, channel, other)
    first = generation()
    # A new passcode voids every challenge begun before it.
    nonce = registry.start_passcode_change(laptop, first)
    await send_json(seat, {"type": "start_passcode_change", "request_id": "start"})
    challenge = await recv_json(seat)
    await send_json(
        seat,
        {
            "type": "change_passcode",
            "request_id": "change",
            "proof": ana.proof(challenge),
            "salt": challenge["salt"],
            "digest": "0" * 64,
        },
    )
    _refused(await recv_json(seat), "salt of its own", "unauthenticated")
    assert registry.pending_resets() == ("ana",)
    new = Passcode.of(NEW_PASSCODE)
    assert (await ana.change_passcode(seat, new))["type"] == "passcode_changed"
    await _begun_before(host, other, early, NEW_PASSCODE)
    second = generation()
    assert second != first
    await send_json(seat, {"type": "get_view", "request_id": "still"})
    assert (await recv_json(seat))["type"] == "view"
    # A sign-in that ended meanwhile is told nothing of the new passcode.
    with pytest.raises(InviteError, match="refused"):
        registry.start_passcode_change(laptop, first)
    proof = ana.proof({"salt": nonce.salt, "nonce": nonce.nonce})
    with pytest.raises(PasscodeChanged):
        registry.verify_passcode_change(nonce, proof, new)

    early = await _lock_and_ask(host, channel, other)
    host.set_passcode("ana", PASSCODE)
    await _begun_before(host, other, early, PASSCODE)
    assert generation() != second
    # One that waits is neither let in by it nor turned away.
    assert registry.current_state(waits) is None
    assert registry.waiting(waits).seat_id == "ana"
    with pytest.raises(InviteError, match="refused"):
        registry.start_passcode_change(waits, 0)
    # A revoked computer is refused alike, whatever became of the passcode.
    early_channel, early_pipe, challenge = await _hello(host, other)
    host.set_passcode("ana", NEW_PASSCODE)
    registry.mark_revoking_computer(desktop)
    answer = await _prove(early_channel, other, challenge)
    _refused(answer, "Sign-in refused", "unauthenticated")
    for each in (pipe, seat_pipe, early_pipe):
        each.close_peer()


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
