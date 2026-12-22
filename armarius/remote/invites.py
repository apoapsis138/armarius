"""Fresh Armarius 6 Invites, Device credentials, and passcode proofs.

Invites from 5.x are refused outright; every player joins with a fresh v6
Invite bound to the host's public-key pin. Passcodes never cross the wire
(ADR 0013): the seat proves knowledge of its scrypt digest with an HMAC bound
to a fresh nonce and the host's pin. Device credentials are handed over once
after storyguide approval and kept on the host only as their SHA-256 hash.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import itertools
import json
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import NamedTuple, cast

from ..records import check_plain_id
from ..seats import HOST, Role
from .identity import normalise_pin

INVITE_PREFIX = "armarius6:"
INVITE_VERSION = 6
INVITE_TTL_SECONDS = 24 * 3600.0
MIN_PASSCODE_LENGTH = 14
_OLD_INVITE = (
    "Invites from Armarius 5.x are no longer valid; "
    "ask the storyguide for a fresh Invite."
)
_WORDS_PATH = (
    Path(__file__).resolve().parent.parent / "assets" / "words" / "english.txt"
)


class InviteError(ValueError):
    """An Invite or sign-in proof was refused."""


@cache
def _word_list() -> tuple[str, ...]:
    words = tuple(
        line.strip()
        for line in _WORDS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )
    if len(words) < 2048:
        raise RuntimeError("The bundled word list is incomplete.")
    return words


def pin_words(pin: str) -> str:
    """Six words (~66 bits) derived from the host's pin for voice comparison."""
    raw = int(normalise_pin(pin), 16)
    words = _word_list()
    picked = [words[(raw >> (11 * i)) & 0x7FF] for i in range(6)]
    return " ".join(picked)


def hash_passcode(passcode: str, salt: bytes) -> str:
    """Derive a 32-byte scrypt digest for a player's passcode."""
    if len(passcode) < MIN_PASSCODE_LENGTH:
        raise InviteError(
            f"Passcode must be at least {MIN_PASSCODE_LENGTH} characters."
        )
    if len(salt) < 16:
        raise InviteError("Passcode salt must be at least 16 bytes.")
    return hashlib.scrypt(
        passcode.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32
    ).hex()


def passcode_proof(digest_hex: str, nonce: str, pin: str) -> str:
    """HMAC-SHA256 proving the passcode digest against `nonce` and host `pin`."""
    try:
        key = bytes.fromhex(digest_hex)
    except ValueError as exc:
        raise InviteError("Passcode digest must be hexadecimal.") from exc
    if len(key) != 32:
        raise InviteError("Passcode digest must be 32 bytes.")
    bound = f"{nonce}:{normalise_pin(pin)}".encode("ascii")
    return hmac.new(key, bound, "sha256").hexdigest()


def hash_credential(credential: str) -> str:
    """SHA-256 of a Device credential; only this hash is kept on the host."""
    return hashlib.sha256(credential.encode("utf-8")).hexdigest()


def _check_hex(value: str, byte_length: int, what: str) -> str:
    try:
        raw = bytes.fromhex(value)
    except ValueError as exc:
        raise InviteError(f"{what} must be hexadecimal.") from exc
    if len(raw) != byte_length:
        raise InviteError(f"{what} must be {byte_length} bytes.")
    return raw.hex()


@dataclass(frozen=True, slots=True)
class InviteToken:
    """The decoded fields of a fresh Armarius 6 Invite."""

    address: str
    pin: str
    code: str
    seat_id: str


def encode_invite(address: str, pin: str, code: str, seat_id: str) -> str:
    """Encode a fresh v6 Invite string."""
    check_plain_id(seat_id, "seat_id")
    if not address.strip() or not code.strip():
        raise InviteError("Invite address and code must not be empty.")
    payload = {
        "v": INVITE_VERSION,
        "address": address.strip(),
        "pin": normalise_pin(pin),
        "code": code,
        "seat_id": seat_id,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{INVITE_PREFIX}{encoded}"


def decode_invite(token: str) -> InviteToken:
    """Decode a fresh v6 Invite, refusing 5.x Invites and malformed tokens."""
    if not token.startswith(INVITE_PREFIX):
        raise InviteError(_OLD_INVITE)
    body = token[len(INVITE_PREFIX) :]
    padded = body + "=" * (-len(body) % 4)
    try:
        data: object = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except ValueError as exc:
        raise InviteError("That Invite cannot be read.") from exc
    if not isinstance(data, dict):
        raise InviteError("That Invite cannot be read.")
    obj = cast(dict[str, object], data)
    if obj.get("v") != INVITE_VERSION:
        raise InviteError(_OLD_INVITE)
    address, pin, code, seat_id = (
        obj.get("address"),
        obj.get("pin"),
        obj.get("code"),
        obj.get("seat_id"),
    )
    if (
        not isinstance(address, str)
        or not address.strip()
        or not isinstance(pin, str)
        or not isinstance(code, str)
        or not code.strip()
        or not isinstance(seat_id, str)
    ):
        raise InviteError("That Invite is incomplete.")
    try:
        clean_seat = check_plain_id(seat_id, "seat_id")
        clean_pin = normalise_pin(pin)
    except ValueError as exc:
        raise InviteError(str(exc)) from exc
    return InviteToken(
        address=address.strip(), pin=clean_pin, code=code, seat_id=clean_seat
    )


@dataclass(frozen=True, slots=True)
class _IssuedInvite:
    seat_id: str
    role: Role
    pin: str
    expires_at: float


@dataclass(frozen=True, slots=True)
class PendingApproval:
    """A redeemed Invite waiting for the storyguide's approval."""

    seat_id: str
    role: Role
    passcode_salt: str
    passcode_digest: str
    pin: str


class SeatState(NamedTuple):
    """Current admission state of a seat: generation, role, and writer admission."""

    generation: int
    role: Role
    admission: int


@dataclass(frozen=True, slots=True)
class _SeatRecord:
    seat_id: str
    role: Role
    generation: int
    admission: int
    credential_hash: str
    passcode_salt: str
    passcode_digest: str
    pin: str
    failures: int = 0
    locked_until: float = 0.0


class SeatRegistry:
    """Host-side state for active Invites, pending approvals, and Device
    credentials, bound to the host's current key pin."""

    def __init__(
        self,
        pin: str,
        *,
        clock: Callable[[], float] = time.monotonic,
        invite_ttl: float = INVITE_TTL_SECONDS,
    ) -> None:
        self._pin = normalise_pin(pin)
        self._clock = clock
        self._invite_ttl = invite_ttl
        self._lock = threading.Lock()
        self._invites: dict[str, _IssuedInvite] = {}
        self._pending: dict[str, PendingApproval] = {}
        self._seats: dict[str, _SeatRecord] = {}
        self._generations = itertools.count(1)
        self._resets: set[str] = set()

    @property
    def pin(self) -> str:
        with self._lock:
            return self._pin

    def _sweep_expired(self, now: float) -> None:
        expired = [code for code, inv in self._invites.items() if now > inv.expires_at]
        for code in expired:
            del self._invites[code]

    def issue_invite(self, seat_id: str, role: Role, address: str) -> str:
        """Issue a single-use v6 Invite valid for `invite_ttl` seconds."""
        if seat_id in (HOST, "") or not seat_id.strip():
            raise InviteError(f"A seat can't be called {seat_id!r}.")
        check_plain_id(seat_id, "seat_id")
        code = secrets.token_urlsafe(24)
        with self._lock:
            now = self._clock()
            self._sweep_expired(now)
            pin = self._pin
            self._invites[code] = _IssuedInvite(
                seat_id=seat_id,
                role=role,
                pin=pin,
                expires_at=now + self._invite_ttl,
            )
        return encode_invite(address, pin, code, seat_id)

    def redeem_invite(
        self, token: str, passcode_salt: str, passcode_digest: str
    ) -> PendingApproval:
        """Consume a fresh v6 Invite and queue the seat for host approval."""
        parsed = decode_invite(token)
        clean_salt = _check_hex(passcode_salt, 16, "passcode_salt")
        clean_digest = _check_hex(passcode_digest, 32, "passcode_digest")
        with self._lock:
            now = self._clock()
            self._sweep_expired(now)
            if not secrets.compare_digest(parsed.pin, self._pin):
                raise InviteError("That Invite is for another host key.")
            issued = self._invites.get(parsed.code)
            if issued is None or issued.seat_id != parsed.seat_id:
                raise InviteError("That Invite is unknown or has already been used.")
            del self._invites[parsed.code]
            if not secrets.compare_digest(issued.pin, self._pin):
                raise InviteError("That Invite is no longer valid.")
            pending = PendingApproval(
                seat_id=issued.seat_id,
                role=issued.role,
                passcode_salt=clean_salt,
                passcode_digest=clean_digest,
                pin=self._pin,
            )
            self._pending[issued.seat_id] = pending
            return pending

    def approve(self, seat_id: str, *, admission: int = 0) -> tuple[str, Role]:
        """Approve a pending seat; returns its one-time Device credential and role."""
        credential = secrets.token_urlsafe(32)
        with self._lock:
            pending = self._pending.pop(seat_id, None)
            if pending is None or not secrets.compare_digest(pending.pin, self._pin):
                raise InviteError(f"No pending approval for seat {seat_id!r}.")
            self._seats[seat_id] = _SeatRecord(
                seat_id=seat_id,
                role=pending.role,
                generation=next(self._generations),
                admission=admission,
                credential_hash=hash_credential(credential),
                passcode_salt=pending.passcode_salt,
                passcode_digest=pending.passcode_digest,
                pin=self._pin,
            )
            return credential, pending.role

    def bind_admission(self, seat_id: str, admission: int) -> None:
        with self._lock:
            rec = self._seats.get(seat_id)
            if rec is not None:
                self._seats[seat_id] = replace(rec, admission=admission)

    def start_sign_in(self, seat_id: str, credential: str) -> tuple[str, str]:
        """Verify Device credential and lockout state; returns `(salt, nonce)`."""
        presented = hash_credential(credential)
        with self._lock:
            rec = self._seats.get(seat_id)
            if rec is None or not secrets.compare_digest(rec.pin, self._pin):
                raise InviteError("Sign-in refused.")
            if not secrets.compare_digest(presented, rec.credential_hash):
                raise InviteError("Sign-in refused.")
            now = self._clock()
            if now < rec.locked_until:
                raise InviteError("Too many wrong passcodes; wait before trying again.")
            return rec.passcode_salt, secrets.token_hex(16)

    def finish_sign_in(self, seat_id: str, nonce: str, proof: str) -> SeatState:
        """Verify HMAC passcode proof; returns `SeatState` and locks out this
        device on failure."""
        with self._lock:
            rec = self._seats.get(seat_id)
            if rec is None or not secrets.compare_digest(rec.pin, self._pin):
                raise InviteError("Sign-in refused.")
            now = self._clock()
            if now < rec.locked_until:
                raise InviteError("Too many wrong passcodes; wait before trying again.")
            expected = passcode_proof(rec.passcode_digest, nonce, self._pin)
            if not secrets.compare_digest(proof, expected):
                failures = rec.failures + 1
                delay = float(2 ** min(failures, 6))
                self._seats[seat_id] = replace(
                    rec, failures=failures, locked_until=now + delay
                )
                raise InviteError("Sign-in refused.")
            self._seats[seat_id] = replace(rec, failures=0, locked_until=0.0)
            return SeatState(rec.generation, rec.role, rec.admission)

    def current_state(self, seat_id: str) -> SeatState | None:
        """Current `SeatState` for `seat_id`, or None if revoked."""
        with self._lock:
            rec = self._seats.get(seat_id)
            return (
                SeatState(rec.generation, rec.role, rec.admission)
                if rec is not None
                else None
            )

    def role_of(self, seat_id: str) -> Role | None:
        with self._lock:
            rec = self._seats.get(seat_id)
            return rec.role if rec is not None else None

    def set_role(self, seat_id: str, role: Role) -> None:
        with self._lock:
            rec = self._seats.get(seat_id)
            if rec is None:
                raise InviteError(f"Unknown seat {seat_id!r}.")
            self._seats[seat_id] = replace(rec, role=role)

    def revoke(self, seat_id: str) -> None:
        with self._lock:
            self._seats.pop(seat_id, None)
            self._pending.pop(seat_id, None)
            self._resets.discard(seat_id)
            self._invites = {
                code: inv
                for code, inv in self._invites.items()
                if inv.seat_id != seat_id
            }

    def rotate_pin(self, new_pin: str) -> None:
        """Rotating the host key ends every Invite and Device credential."""
        clean = normalise_pin(new_pin)
        with self._lock:
            self._pin = clean
            self._invites.clear()
            self._pending.clear()
            self._seats.clear()
            self._resets.clear()

    def request_reset(self, seat_id: str) -> None:
        with self._lock:
            if seat_id in self._seats:
                self._resets.add(seat_id)

    def pending_resets(self) -> frozenset[str]:
        with self._lock:
            return frozenset(self._resets)

    def reset_passcode(self, seat_id: str, salt: str, digest: str) -> None:
        """Storyguide out-of-band passcode reset after voice check."""
        clean_salt = _check_hex(salt, 16, "passcode_salt")
        clean_digest = _check_hex(digest, 32, "passcode_digest")
        with self._lock:
            rec = self._seats.get(seat_id)
            if rec is None:
                raise InviteError(f"Unknown seat {seat_id!r}.")
            self._seats[seat_id] = replace(
                rec,
                passcode_salt=clean_salt,
                passcode_digest=clean_digest,
                failures=0,
                locked_until=0.0,
            )
            self._resets.discard(seat_id)
