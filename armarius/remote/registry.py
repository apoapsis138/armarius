"""Who may sit at the hosted saga: its Players, their computers and the
Invites that bring a computer in.

A Player (who) has a name, a role and an optional passcode; a computer (which
device) has a Device credential of its own, known here only by its hash, and
lockouts of its own. A computer waits for the storyguide until its request
lapses. This registry mirrors the saga's saved Players, computers, Invites and
requests for the active host key alongside in-memory lockout counts and seat
generations under one lock, which nothing slow or blocking is done under.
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

from ..records import NOT_PLAYER_IDS, check_plain_id
from ..seats import Role
from ..store import (
    SavedDevice,
    SavedInvite,
    SavedJoinRequest,
    SavedPasscodeRequest,
    SavedSeatsState,
)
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


class PasscodeChanged(InviteError):
    """A proof of a passcode that was replaced after the challenge for it."""

    def __init__(self) -> None:
        super().__init__("Your passcode changed on the host.")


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
    name: str
    role: Role
    passcode: Passcode | None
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
    last_seen: float | None = None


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
        #: Unused Invites keyed by SHA-256 of the Invite code.
        self._invites: dict[str, _Invite] = {}
        self._players: dict[str, _Player] = {}
        self._computers: dict[str, _Computer] = {}
        self._generations = itertools.count(1)
        self._resets: set[str] = set()
        #: Computer ids whose revocation is waiting on the single writer.
        self._revoking: set[str] = set()

    @property
    def pin(self) -> str:
        with self._lock:
            return self._pin

    def load(self, saved: SavedSeatsState) -> tuple[tuple[str, Role], ...]:
        """Populate in-memory state from `saved`, loading only devices,
        Invites, join requests and passcode requests bound to this host key.
        Returns `(player_id, role)` for each Player with a live computer to
        re-admit at the single writer."""
        with self._lock:
            now = self._wall_clock()
            self._invites.clear()
            self._players.clear()
            self._computers.clear()
            self._resets.clear()
            self._revoking.clear()
            for player in saved.players:
                passcode = (
                    Passcode(player.passcode_salt, player.passcode_digest)
                    if player.passcode_salt is not None
                    and player.passcode_digest is not None
                    else None
                )
                self._players[player.id] = _Player(player.name, player.role, passcode)
            live_seats: dict[str, Role] = {}
            for device in saved.devices:
                if device.revoked or not secrets.compare_digest(
                    device.host_pin, self._pin
                ):
                    continue
                if device.player_id not in self._players:
                    continue
                self._computers[device.id] = _Computer(
                    id=device.id,
                    seat_id=device.player_id,
                    name=device.name,
                    words=device.words,
                    credential_hash=device.credential_hash,
                    expires_at=0.0,
                    state="approved",
                    generation=next(self._generations),
                    last_seen=device.last_seen,
                )
                live_seats[device.player_id] = self._players[device.player_id].role
            for invite in saved.invites:
                if (
                    secrets.compare_digest(invite.host_pin, self._pin)
                    and now < invite.expires_at
                    and invite.player_id in self._players
                ):
                    self._invites[invite.code_hash] = _Invite(
                        invite.player_id, invite.expires_at
                    )
            for req in saved.join_requests:
                if (
                    secrets.compare_digest(req.host_pin, self._pin)
                    and now < req.expires_at
                    and req.player_id in self._players
                ):
                    self._computers[req.id] = _Computer(
                        id=req.id,
                        seat_id=req.player_id,
                        name=req.name,
                        words=req.words,
                        credential_hash=req.credential_hash,
                        expires_at=req.expires_at,
                        state=req.state,
                    )
            for reset in saved.passcode_requests:
                if (
                    secrets.compare_digest(reset.host_pin, self._pin)
                    and reset.player_id in self._players
                ):
                    self._resets.add(reset.player_id)
            return tuple(live_seats.items())

    def add_player(
        self,
        seat_id: str,
        role: Role,
        passcode: Passcode | None,
        *,
        name: str | None = None,
    ) -> None:
        """A Player with no computer yet, and an optional passcode."""
        if seat_id in NOT_PLAYER_IDS or not seat_id.strip():
            raise InviteError(f"A seat can't be called {seat_id!r}.")
        check_plain_id(seat_id, "seat_id")
        with self._lock:
            if seat_id in self._players:
                raise InviteError(f"There is already a seat {seat_id!r}.")
            self._players[seat_id] = _Player(name or seat_id, role, passcode)

    def rename_player(self, seat_id: str, name: str) -> None:
        with self._lock:
            self._players[seat_id] = replace(self._player(seat_id), name=name)

    def remove_player(self, seat_id: str) -> None:
        """Remove a Player and end all of their Invites, requests and seats."""
        with self._lock:
            self._revoke_locked(seat_id)
            self._players.pop(seat_id, None)

    def prepare_invite(self, seat_id: str, address: str) -> tuple[str, SavedInvite]:
        """Build a fresh single-use Invite token and its hashed saved record
        without adding it to memory yet."""
        code = secrets.token_urlsafe(24)
        code_hash = hash_credential(code)
        with self._lock:
            player = self._player(seat_id)
            if player.passcode is None:
                raise InviteError(
                    "Set a passcode for this Player before issuing an Invite."
                )
            token = encode_invite(address, self._pin, code, seat_id, self._saga_id)
            expires_at = self._wall_clock() + INVITE_TTL_SECONDS
            saved = SavedInvite(
                code_hash=code_hash,
                player_id=seat_id,
                host_pin=self._pin,
                expires_at=expires_at,
            )
        return token, saved

    def record_invite(self, invite: SavedInvite) -> None:
        with self._lock:
            self._sweep()
            self._invites[invite.code_hash] = _Invite(
                invite.player_id, invite.expires_at
            )

    def issue_invite(self, seat_id: str, address: str) -> str:
        """A single-use Invite for one computer of a Player's."""
        token, saved = self.prepare_invite(seat_id, address)
        self.record_invite(saved)
        return token

    def prepare_redeem(
        self, token: str, credential_hash: str, computer: str
    ) -> tuple[str, SavedJoinRequest]:
        """Validate an Invite redemption after sweeping lapsed entries and
        return `(code_hash, request)`. A refusal leaves the presented Invite
        unspent."""
        parsed = decode_invite(token)
        code_hash = hash_credential(parsed.code)
        with self._lock:
            self._sweep()
            if not secrets.compare_digest(parsed.pin, self._pin):
                raise InviteError("That Invite is for another host key.")
            self._check_saga(parsed.saga_id)
            invite = self._invites.get(code_hash)
            if invite is None or invite.seat_id != parsed.seat_id:
                raise InviteError("That Invite is unknown or has already been used.")
            known = self._by_credential(credential_hash)
            if known is not None and known.state != "rejected":
                raise InviteError("Each computer needs a Device credential of its own.")
            request = SavedJoinRequest(
                id=secrets.token_hex(8),
                player_id=invite.seat_id,
                credential_hash=credential_hash,
                name=computer,
                words=random_words(3),
                host_pin=self._pin,
                state="waiting",
                expires_at=self._wall_clock() + JOIN_TTL_SECONDS,
            )
            return code_hash, request

    def commit_redeem(self, code_hash: str, request: SavedJoinRequest) -> JoinStatus:
        """Apply a validated Invite redemption in memory."""
        with self._lock:
            self._invites.pop(code_hash, None)
            known = self._by_credential(request.credential_hash)
            if known is not None and known.state == "rejected":
                del self._computers[known.id]
            asked = _Computer(
                id=request.id,
                seat_id=request.player_id,
                name=request.name,
                words=request.words,
                credential_hash=request.credential_hash,
                expires_at=request.expires_at,
            )
            self._computers[asked.id] = asked
            return _join_status(asked)

    def redeem_invite(
        self, token: str, credential_hash: str, computer: str
    ) -> JoinStatus:
        """Spend an Invite, and hold the computer that sent it for the
        storyguide. A refusal leaves the Invite unspent."""
        code_hash, request = self.prepare_redeem(token, credential_hash, computer)
        return self.commit_redeem(code_hash, request)

    def join_status(self, saga_id: str, credential: str) -> JoinStatus:
        """How the request of the computer holding `credential` stands."""
        with self._lock:
            self._check_saga(saga_id)
            self._sweep()
            asked = self._by_credential(hash_credential(credential))
            if asked is None or asked.id in self._revoking:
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
            self._approve_locked(asked, admission)

    def commit_approve(self, device: SavedDevice, admission: int) -> None:
        """Commit an approval already persisted by the single writer,
        rebuilding the approved computer from `device` so an intervening
        wall-clock sweep cannot drop it."""
        with self._lock:
            self._computers[device.id] = _Computer(
                id=device.id,
                seat_id=device.player_id,
                name=device.name,
                words=device.words,
                credential_hash=device.credential_hash,
                expires_at=0.0,
                state="approved",
                generation=next(self._generations),
                last_seen=device.last_seen,
            )
            self._players[device.player_id] = replace(
                self._player(device.player_id), admission=admission
            )

    def _approve_locked(self, asked: _Computer, admission: int) -> None:
        self._computers[asked.id] = replace(
            asked, state="approved", generation=next(self._generations)
        )
        self._players[asked.seat_id] = replace(
            self._player(asked.seat_id), admission=admission
        )

    def commit_reject(self, computer_id: str, seat_id: str) -> str:
        """Commit a rejection already persisted by the single writer without
        re-sweeping the wall clock."""
        with self._lock:
            asked = self._computers.get(computer_id)
            if asked is not None and asked.state == "waiting":
                self._computers[computer_id] = replace(asked, state="rejected")
            return seat_id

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
            self._computers[computer.id] = replace(
                self._computers[computer.id], last_seen=self._wall_clock()
            )
            self._resets.discard(computer.seat_id)
            return self._state(self._computers[computer.id])

    def current_state(self, computer_id: str) -> SeatState | None:
        """How an approved computer's seat stands, or None if it has none."""
        with self._lock:
            if computer_id in self._revoking:
                return None
            computer = self._computers.get(computer_id)
            if computer is None or computer.state != "approved":
                return None
            return self._state(computer)

    def current_state_for(
        self, computer_id: str, get_generation: Callable[[], int]
    ) -> SeatState | None:
        """Current seat state only when `computer_id` is still approved at the
        generation returned by `get_generation()`, checked under the registry
        lock so a concurrent passcode change cannot be observed half-applied."""
        with self._lock:
            if computer_id in self._revoking:
                return None
            computer = self._computers.get(computer_id)
            if (
                computer is None
                or computer.state != "approved"
                or computer.generation != get_generation()
            ):
                return None
            return self._state(computer)

    def check_reset_request(
        self, saga_id: str, seat_id: str, credential: str
    ) -> tuple[str, SavedPasscodeRequest]:
        """Validate a forgotten-passcode request without mutating memory yet."""
        with self._lock:
            self._check_saga(saga_id)
            computer = self._signing_in(seat_id, credential)
            saved = SavedPasscodeRequest(
                player_id=seat_id,
                computer_id=computer.id,
                host_pin=self._pin,
                requested_at=self._wall_clock(),
            )
            return computer.id, saved

    def commit_reset_request(self, seat_id: str) -> None:
        with self._lock:
            self._resets.add(seat_id)

    def request_reset(self, saga_id: str, seat_id: str, credential: str) -> str:
        """Hold a forgotten passcode for the storyguide to replace; returns
        the id of the computer that asked. One locked out by wrong passcodes
        may ask."""
        computer_id, _ = self.check_reset_request(saga_id, seat_id, credential)
        self.commit_reset_request(seat_id)
        return computer_id

    def reject_reset(self, seat_id: str) -> None:
        """Drop a pending forgotten-passcode request."""
        with self._lock:
            self._resets.discard(seat_id)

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
            if computer_id in self._revoking:
                raise InviteError("Passcode change refused.")
            computer = self._computers.get(computer_id)
            if (
                computer is None
                or computer.state != "approved"
                or computer.generation != generation
            ):
                raise InviteError("Passcode change refused.")
            return self._challenge(computer)

    def verify_passcode_change(
        self, challenge: Challenge, proof: str, passcode: Passcode
    ) -> tuple[str, str, str]:
        """Verify the old passcode proof and salt uniqueness for a passcode
        change without committing the new passcode yet; returns
        `(seat_id, computer_id, current_digest)`."""
        with self._lock:
            computer = self._prove(challenge, proof)
            if passcode.salt == challenge.salt:
                raise InviteError("A new passcode needs a salt of its own.")
            player = self._players.get(computer.seat_id)
            if player is None or player.passcode is None:
                raise InviteError("Passcode change refused.")
            return computer.seat_id, computer.id, player.passcode.digest

    def commit_passcode_change(
        self,
        computer_id: str,
        passcode: Passcode,
        *,
        expected_generation: int | None = None,
        on_committed: Callable[[int], None] | None = None,
    ) -> int:
        """Commit a verified passcode change and return the connection's new
        generation. When given, `on_committed(generation)` runs before the
        registry lock is released so callers can update session state with no
        visibility gap."""
        with self._lock:
            computer = self._computers.get(computer_id)
            if (
                computer is None
                or computer.state != "approved"
                or computer_id in self._revoking
                or (
                    expected_generation is not None
                    and computer.generation != expected_generation
                )
            ):
                raise InviteError("Passcode change refused.")
            self._new_passcode(computer.seat_id, passcode)
            generation = self._computers[computer.id].generation
            if on_committed is not None:
                on_committed(generation)
            return generation

    def change_passcode(
        self, challenge: Challenge, proof: str, passcode: Passcode
    ) -> int:
        """Take a Player's own new passcode if `proof` shows the old one. It
        ends every sign-in of theirs; the connection it was changed on goes on
        under the generation returned. A wrong proof counts as one at sign-in
        does."""
        _, computer_id, _ = self.verify_passcode_change(challenge, proof, passcode)
        return self.commit_passcode_change(computer_id, passcode)

    def set_role(self, seat_id: str, role: Role) -> None:
        with self._lock:
            self._players[seat_id] = replace(self._player(seat_id), role=role)

    def mark_revoking_computer(self, computer_id: str) -> str:
        """Close `computer_id` to new questions while waiting on the writer;
        returns its seat id. Idempotent when a prior persistence attempt
        failed and left the computer marked revoking."""
        with self._lock:
            computer = self._computers.get(computer_id)
            if computer is None or computer.state != "approved":
                raise InviteError("That computer is not an active seat.")
            self._revoking.add(computer_id)
            return computer.seat_id

    def unmark_revoking_computer(self, computer_id: str) -> None:
        with self._lock:
            self._revoking.discard(computer_id)

    def commit_revoke_computer(
        self,
        computer_id: str,
        admission: int,
        *,
        cleared_reset: bool = False,
    ) -> str:
        """Finish revoking one computer and bind the Player's refreshed
        admission for any remaining computers."""
        with self._lock:
            self._revoking.discard(computer_id)
            computer = self._computers.pop(computer_id, None)
            if computer is None:
                raise InviteError("That computer is not an active seat.")
            if cleared_reset:
                self._resets.discard(computer.seat_id)
            player = self._players.get(computer.seat_id)
            if player is not None:
                self._players[computer.seat_id] = replace(player, admission=admission)
            return computer.seat_id

    def revoke(self, seat_id: str) -> None:
        """End every computer, request and Invite of a Player's."""
        with self._lock:
            self._revoke_locked(seat_id)

    def rotate_pin(self, new_pin: str) -> None:
        """Rotating the host key ends every Invite and Device credential."""
        clean = normalise_pin(new_pin)
        with self._lock:
            self._pin = clean
            self._invites.clear()
            self._computers.clear()
            self._resets.clear()
            self._revoking.clear()
            self._players = {
                seat_id: replace(player, admission=0)
                for seat_id, player in self._players.items()
            }

    # The rest is called with `_lock` held.

    def _revoke_locked(self, seat_id: str) -> None:
        self._resets.discard(seat_id)
        self._invites = {
            code_hash: invite
            for code_hash, invite in self._invites.items()
            if invite.seat_id != seat_id
        }
        for cid, computer in tuple(self._computers.items()):
            if computer.seat_id == seat_id:
                self._revoking.discard(cid)
                del self._computers[cid]
        player = self._players.get(seat_id)
        if player is not None:
            self._players[seat_id] = replace(player, admission=0)

    def _check_saga(self, saga_id: str) -> None:
        if saga_id != self._saga_id:
            raise OtherSaga

    def _sweep(self) -> None:
        now = self._wall_clock()
        self._invites = {
            code_hash: invite
            for code_hash, invite in self._invites.items()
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
            raise InviteError("That player is no longer in the saga.")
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
            or computer.id in self._revoking
        ):
            raise InviteError("Sign-in refused.")
        if self._player(seat_id).passcode is None:
            raise InviteError("Sign-in refused.")
        return computer

    def _challenge(self, computer: _Computer) -> Challenge:
        self._check_lock(computer)
        passcode = self._player(computer.seat_id).passcode
        if passcode is None:
            raise InviteError("Sign-in refused.")
        return Challenge(
            computer.id,
            computer.generation,
            computer.seat_id,
            passcode.salt,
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
        player = self._players.get(challenge.seat_id)
        passcode = player.passcode if player is not None else None
        if computer is None or computer.id in self._revoking or passcode is None:
            raise InviteError("Sign-in refused.")
        # A new passcode brings a new generation, so a proof of the one before
        # isn't judged as a wrong guess.
        if computer.generation != challenge.generation:
            if passcode.salt != challenge.salt:
                raise PasscodeChanged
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
