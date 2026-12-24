"""Who may sit at the hosted saga: its Players, their computers and the
Invites that bring a computer in.

A Player (who) has a role and one passcode; a computer (which device) has a
Device credential of its own, known here only by its hash, and lockouts of its
own. A computer waits for the storyguide until its request lapses. Everything
is held in memory under one lock, which nothing slow or blocking is done under.
"""

from __future__ import annotations

import itertools
import math
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal, NamedTuple

from ..records import check_plain_id
from ..seats import HOST, Role
from .identity import normalise_pin
from .invites import (
    InviteError,
    Passcode,
    decode_invite,
    encode_invite,
    hash_credential,
    passcode_proof,
    random_words,
)

INVITE_TTL_SECONDS = 24 * 3600.0
JOIN_TTL_SECONDS = 3600.0

#: `lapsed` is also what a computer the host doesn't know is told.
JoinState = Literal["waiting", "approved", "rejected", "lapsed"]


class LockedOut(InviteError):
    """A computer that has to wait before it may prove its passcode again."""

    def __init__(self, words: str, wait_seconds: int) -> None:
        super().__init__(f"{words}; wait {wait_seconds} seconds before trying again.")
        self.wait_seconds = wait_seconds


class OtherSaga(InviteError):
    """The saga asked for isn't the one open here."""

    def __init__(self) -> None:
        super().__init__("Another saga is open at that address.")


class SeatState(NamedTuple):
    """How a computer's seat stands: a sign-in held under another `generation`
    has ended, and `admission` is the Player's at the single writer."""

    generation: int
    role: Role
    admission: int


class Challenge(NamedTuple):
    """What a computer proves its passcode against, once, and which of its
    sign-ins may."""

    computer_id: str
    generation: int
    seat_id: str
    salt: str
    nonce: str


@dataclass(frozen=True, slots=True)
class JoinStatus:
    """What a computer that asked to join is told."""

    state: JoinState
    #: For the audit log. The computer isn't told its own id.
    computer_id: str = ""
    seat_id: str | None = None
    #: The words its player reads to the storyguide.
    words: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class JoinRequest:
    """What the storyguide is shown of a computer that waits."""

    computer_id: str
    seat_id: str
    role: Role
    #: As its player called it.
    computer: str
    words: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Invite:
    seat_id: str
    expires_at: float


@dataclass(frozen=True, slots=True)
class _Player:
    role: Role
    passcode: Passcode
    admission: int = 0


@dataclass(frozen=True, slots=True)
class _Computer:
    id: str
    seat_id: str
    name: str
    words: tuple[str, ...]
    credential_hash: str
    #: When it lapses unless approved. A rejected one is told so until then.
    expires_at: float
    state: Literal["waiting", "approved", "rejected"] = "waiting"
    generation: int = 0
    failures: int = 0
    locked_until: float = 0.0


class SeatRegistry:
    """The Players, computers and Invites of one saga under one host key."""

    def __init__(
        self,
        pin: str,
        saga_id: str,
        *,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        """Lockouts are timed by `clock`; an Invite and a request to join
        lapse by `wall_clock`, which goes on while the computer sleeps."""
        self._pin = normalise_pin(pin)
        self._saga_id = saga_id
        self._clock = clock
        self._wall_clock = wall_clock
        self._lock = threading.Lock()
        self._invites: dict[str, _Invite] = {}
        self._players: dict[str, _Player] = {}
        self._computers: dict[str, _Computer] = {}
        self._generations = itertools.count(1)
        self._resets: set[str] = set()

    @property
    def pin(self) -> str:
        with self._lock:
            return self._pin

    def add_player(self, seat_id: str, role: Role, passcode: Passcode) -> None:
        """A Player with no computer yet, and the passcode the storyguide
        chose for them."""
        if seat_id in (HOST, "") or not seat_id.strip():
            raise InviteError(f"A seat can't be called {seat_id!r}.")
        check_plain_id(seat_id, "seat_id")
        with self._lock:
            if seat_id in self._players:
                raise InviteError(f"There is already a seat {seat_id!r}.")
            self._players[seat_id] = _Player(role, passcode)

    def issue_invite(self, seat_id: str, address: str) -> str:
        """A single-use Invite for one computer of a Player's."""
        code = secrets.token_urlsafe(24)
        with self._lock:
            self._player(seat_id)
            token = encode_invite(address, self._pin, code, seat_id, self._saga_id)
            self._invites[code] = _Invite(
                seat_id, self._wall_clock() + INVITE_TTL_SECONDS
            )
        return token

    def redeem_invite(
        self, token: str, credential_hash: str, computer: str
    ) -> JoinStatus:
        """Spend an Invite, and hold the computer that sent it for the
        storyguide. A refusal leaves the Invite unspent."""
        parsed = decode_invite(token)
        with self._lock:
            self._sweep()
            if not secrets.compare_digest(parsed.pin, self._pin):
                raise InviteError("That Invite is for another host key.")
            self._check_saga(parsed.saga_id)
            invite = self._invites.get(parsed.code)
            if invite is None or invite.seat_id != parsed.seat_id:
                raise InviteError("That Invite is unknown or has already been used.")
            known = self._by_credential(credential_hash)
            if known is not None and known.state != "rejected":
                raise InviteError("Each computer needs a Device credential of its own.")
            asked = _Computer(
                id=secrets.token_hex(8),
                seat_id=invite.seat_id,
                name=computer,
                words=random_words(3),
                credential_hash=credential_hash,
                expires_at=self._wall_clock() + JOIN_TTL_SECONDS,
            )
            del self._invites[parsed.code]
            if known is not None:
                del self._computers[known.id]
            self._computers[asked.id] = asked
            return _join_status(asked)

    def join_status(self, saga_id: str, credential: str) -> JoinStatus:
        """How the request of the computer holding `credential` stands."""
        with self._lock:
            self._check_saga(saga_id)
            self._sweep()
            asked = self._by_credential(hash_credential(credential))
            if asked is None:
                return JoinStatus("lapsed")
            return _join_status(asked)

    def join_requests(self) -> tuple[JoinRequest, ...]:
        """The computers waiting for the storyguide, longest first."""
        with self._lock:
            self._sweep()
            return tuple(
                self._request(asked)
                for asked in self._computers.values()
                if asked.state == "waiting"
            )

    def waiting(self, computer_id: str) -> JoinRequest:
        """One of `join_requests`; InviteError once it no longer waits."""
        with self._lock:
            return self._request(self._waiting(computer_id))

    def approve(self, computer_id: str, admission: int) -> None:
        """Let a waiting computer sign in, as the Player whom the single
        writer admitted as `admission`."""
        with self._lock:
            asked = self._waiting(computer_id)
            self._computers[computer_id] = replace(
                asked, state="approved", generation=next(self._generations)
            )
            self._players[asked.seat_id] = replace(
                self._player(asked.seat_id), admission=admission
            )

    def reject(self, computer_id: str) -> str:
        """Turn a waiting computer away; returns the seat it asked for."""
        with self._lock:
            asked = self._waiting(computer_id)
            self._computers[computer_id] = replace(asked, state="rejected")
            return asked.seat_id

    def bind_admission(self, seat_id: str, admission: int) -> None:
        with self._lock:
            player = self._players.get(seat_id)
            if player is not None:
                self._players[seat_id] = replace(player, admission=admission)

    def start_sign_in(self, saga_id: str, seat_id: str, credential: str) -> Challenge:
        """What the computer holding `credential` proves its passcode against."""
        with self._lock:
            self._check_saga(saga_id)
            return self._challenge(self._signing_in(seat_id, credential))

    def finish_sign_in(self, challenge: Challenge, proof: str) -> SeatState:
        """Judge the proof; a wrong one locks that computer alone. Whoever
        signs in hasn't forgotten the passcode, so a request for another one
        is dropped."""
        with self._lock:
            computer = self._prove(challenge, proof)
            self._resets.discard(computer.seat_id)
            return self._state(computer)

    def current_state(self, computer_id: str) -> SeatState | None:
        """How an approved computer's seat stands, or None if it has none."""
        with self._lock:
            computer = self._computers.get(computer_id)
            if computer is None or computer.state != "approved":
                return None
            return self._state(computer)

    def request_reset(self, saga_id: str, seat_id: str, credential: str) -> str:
        """Hold a forgotten passcode for the storyguide to replace; returns
        the id of the computer that asked. One locked out by wrong passcodes
        may ask."""
        with self._lock:
            self._check_saga(saga_id)
            computer = self._signing_in(seat_id, credential)
            self._resets.add(seat_id)
            return computer.id

    def pending_resets(self) -> tuple[str, ...]:
        """The seats whose passcode was said to be forgotten."""
        with self._lock:
            return tuple(sorted(self._resets))

    def set_passcode(self, seat_id: str, passcode: Passcode) -> None:
        """Give a Player another passcode, which signs out all their computers."""
        with self._lock:
            self._new_passcode(seat_id, passcode)

    def start_passcode_change(self, computer_id: str, generation: int) -> Challenge:
        """What a computer signed in under `generation` proves the old
        passcode against."""
        with self._lock:
            computer = self._computers.get(computer_id)
            if (
                computer is None
                or computer.state != "approved"
                or computer.generation != generation
            ):
                raise InviteError("Passcode change refused.")
            return self._challenge(computer)

    def change_passcode(
        self, challenge: Challenge, proof: str, passcode: Passcode
    ) -> int:
        """Take a Player's own new passcode if `proof` shows the old one. It
        ends every sign-in of theirs; the connection it was changed on goes on
        under the generation returned. A wrong proof counts as one at sign-in
        does."""
        with self._lock:
            computer = self._prove(challenge, proof)
            if passcode.salt == challenge.salt:
                raise InviteError("A new passcode needs a salt of its own.")
            self._new_passcode(computer.seat_id, passcode)
            return self._computers[computer.id].generation

    def set_role(self, seat_id: str, role: Role) -> None:
        with self._lock:
            self._players[seat_id] = replace(self._player(seat_id), role=role)

    def revoke(self, seat_id: str) -> None:
        """End every computer, request and Invite of a Player's."""
        with self._lock:
            self._resets.discard(seat_id)
            self._invites = {
                code: invite
                for code, invite in self._invites.items()
                if invite.seat_id != seat_id
            }
            self._computers = {
                computer_id: computer
                for computer_id, computer in self._computers.items()
                if computer.seat_id != seat_id
            }

    def rotate_pin(self, new_pin: str) -> None:
        """Rotating the host key ends every Invite and Device credential."""
        clean = normalise_pin(new_pin)
        with self._lock:
            self._pin = clean
            self._invites.clear()
            self._computers.clear()
            self._resets.clear()

    # The rest is called with `_lock` held.

    def _check_saga(self, saga_id: str) -> None:
        if saga_id != self._saga_id:
            raise OtherSaga

    def _sweep(self) -> None:
        now = self._wall_clock()
        self._invites = {
            code: invite
            for code, invite in self._invites.items()
            if now < invite.expires_at
        }
        self._computers = {
            computer_id: computer
            for computer_id, computer in self._computers.items()
            if computer.state == "approved" or now < computer.expires_at
        }

    def _player(self, seat_id: str) -> _Player:
        player = self._players.get(seat_id)
        if player is None:
            raise InviteError(f"Unknown seat {seat_id!r}.")
        return player

    def _request(self, asked: _Computer) -> JoinRequest:
        return JoinRequest(
            computer_id=asked.id,
            seat_id=asked.seat_id,
            role=self._player(asked.seat_id).role,
            computer=asked.name,
            words=asked.words,
        )

    def _waiting(self, computer_id: str) -> _Computer:
        self._sweep()
        asked = self._computers.get(computer_id)
        if asked is None or asked.state != "waiting":
            raise InviteError("That computer is no longer waiting.")
        return asked

    def _by_credential(self, credential_hash: str) -> _Computer | None:
        for computer in self._computers.values():
            if secrets.compare_digest(computer.credential_hash, credential_hash):
                return computer
        return None

    def _signing_in(self, seat_id: str, credential: str) -> _Computer:
        """The approved computer; whatever is wrong is refused alike."""
        computer = self._by_credential(hash_credential(credential))
        if (
            computer is None
            or computer.state != "approved"
            or computer.seat_id != seat_id
        ):
            raise InviteError("Sign-in refused.")
        return computer

    def _challenge(self, computer: _Computer) -> Challenge:
        self._check_lock(computer)
        salt = self._player(computer.seat_id).passcode.salt
        return Challenge(
            computer.id,
            computer.generation,
            computer.seat_id,
            salt,
            secrets.token_hex(16),
        )

    def _check_lock(self, computer: _Computer) -> None:
        left = computer.locked_until - self._clock()
        if left > 0:
            raise LockedOut("Too many wrong passcodes", math.ceil(left))

    def _prove(self, challenge: Challenge, proof: str) -> _Computer:
        """The computer, its failures forgotten, if `proof` answers
        `challenge` with the Player's passcode as it is now."""
        computer = self._computers.get(challenge.computer_id)
        passcode = self._player(challenge.seat_id).passcode
        # A new passcode brings a new generation, so a proof of the one before
        # isn't judged as a wrong guess.
        if computer is None or computer.generation != challenge.generation:
            raise InviteError("Sign-in refused.")
        self._check_lock(computer)
        right = secrets.compare_digest(
            proof, passcode_proof(passcode.digest, challenge.nonce, self._pin)
        )
        failures = 0 if right else computer.failures + 1
        delay = 0 if right else 2 ** min(failures, 6)
        computer = replace(
            computer, failures=failures, locked_until=self._clock() + delay
        )
        self._computers[computer.id] = computer
        if not right:
            raise LockedOut("Wrong passcode", delay)
        return computer

    def _new_passcode(self, seat_id: str, passcode: Passcode) -> None:
        """End what was signed in, locked or asked with the old passcode."""
        self._players[seat_id] = replace(self._player(seat_id), passcode=passcode)
        self._resets.discard(seat_id)
        for computer in tuple(self._computers.values()):
            if computer.seat_id != seat_id or computer.state != "approved":
                continue
            self._computers[computer.id] = replace(
                computer,
                failures=0,
                locked_until=0.0,
                generation=next(self._generations),
            )

    def _state(self, computer: _Computer) -> SeatState:
        player = self._player(computer.seat_id)
        return SeatState(computer.generation, player.role, player.admission)


def _join_status(computer: _Computer) -> JoinStatus:
    return JoinStatus(computer.state, computer.id, computer.seat_id, computer.words)
