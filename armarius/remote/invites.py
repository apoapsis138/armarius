"""Fresh Armarius 6 Invites, and what a seat proves itself with.

Invites from 5.x are refused outright; every player joins with a fresh v6
Invite bound to the host's public-key pin and to one saga. Passcodes never
cross the wire (ADR 0013): the seat proves knowledge of its scrypt digest with
an HMAC bound to a fresh nonce and the host's pin. A player's app makes its
own Device credential. An Invite is redeemed with its SHA-256 hash, which is
all the host keeps; the app shows the credential itself only to ask how that
request stands, to sign in and to say the passcode is forgotten. `registry.py`
keeps who has been let in.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import cast

from ..host_desk import MIN_PASSCODE_LENGTH
from ..records import check_plain_id
from .identity import normalise_pin

INVITE_PREFIX = "armarius6:"
INVITE_VERSION = 6
_OLD_INVITE = (
    "Invites from Armarius 5.x are no longer valid; "
    "ask the storyguide for a fresh Invite."
)
_SALT = re.compile("[0-9a-f]{32}")
_DIGEST = re.compile("[0-9a-f]{64}")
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


def random_words(count: int) -> tuple[str, ...]:
    """Words drawn with `secrets`, at least 11 bits each."""
    return tuple(secrets.choice(_word_list()) for _ in range(count))


def suggest_passcode() -> str:
    """Four random words: 44 bits, and at least 15 characters, since the
    list's shortest word has three letters."""
    return "-".join(random_words(4))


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


@dataclass(frozen=True, slots=True)
class Passcode:
    """A passcode in its scrambled form (ADR 0013), as hexadecimal. The digest
    signs in as well as the passcode would, so it stays out of the repr."""

    salt: str
    digest: str = field(repr=False)

    def __post_init__(self) -> None:
        if not _SALT.fullmatch(self.salt) or not _DIGEST.fullmatch(self.digest):
            raise InviteError(
                "A passcode's salt and digest are 16 and 32 bytes of hexadecimal."
            )

    @classmethod
    def of(cls, passcode: str) -> Passcode:
        """`passcode` under a fresh salt; InviteError if it is too short."""
        salt = secrets.token_bytes(16)
        return cls(salt.hex(), hash_passcode(passcode, salt))


@dataclass(frozen=True, slots=True)
class InviteToken:
    """The decoded fields of a fresh Armarius 6 Invite."""

    address: str
    pin: str
    code: str
    seat_id: str
    saga_id: str


def encode_invite(address: str, pin: str, code: str, seat_id: str, saga_id: str) -> str:
    """Encode a fresh v6 Invite string."""
    check_plain_id(seat_id, "seat_id")
    check_plain_id(saga_id, "saga_id")
    if not address.strip() or not code.strip():
        raise InviteError("Invite address and code must not be empty.")
    payload = {
        "v": INVITE_VERSION,
        "address": address.strip(),
        "pin": normalise_pin(pin),
        "code": code,
        "seat_id": seat_id,
        "saga_id": saga_id,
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
    address, pin, code = obj.get("address"), obj.get("pin"), obj.get("code")
    if (
        not isinstance(address, str)
        or not address.strip()
        or not isinstance(pin, str)
        or not isinstance(code, str)
        or not code.strip()
    ):
        raise InviteError("That Invite is incomplete.")
    try:
        return InviteToken(
            address=address.strip(),
            pin=normalise_pin(pin),
            code=code,
            seat_id=check_plain_id(obj.get("seat_id"), "seat_id"),
            saga_id=check_plain_id(obj.get("saga_id"), "saga_id"),
        )
    except ValueError as exc:
        raise InviteError(str(exc)) from exc
