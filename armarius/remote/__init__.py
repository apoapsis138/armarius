"""Remote seats transport and in-process host: pinned TLS 1.3 (`secure.py`),
host keychain identity (`identity.py`), abuse/rate limits (`limits.py`), fresh
v6 Invites and passcode proofs (`invites.py`), who may sit at the saga
(`registry.py`), strict pydantic wire protocol (`protocol.py`), and
the dedicated-thread asyncio host (`host.py`).

Nothing here draws a screen: the core never imports a UI library.
"""

from .host import RemoteHost, client_peer_key
from .invites import (
    INVITE_PREFIX,
    MIN_PASSCODE_LENGTH,
    InviteError,
    InviteToken,
    Passcode,
    decode_invite,
    encode_invite,
    hash_credential,
    hash_passcode,
    passcode_proof,
    pin_words,
    suggest_passcode,
)
from .protocol import WireProtocolError, build_command, decode_client_message
from .registry import JoinRequest, LockedOut, SeatRegistry

__all__ = [
    "INVITE_PREFIX",
    "MIN_PASSCODE_LENGTH",
    "InviteError",
    "InviteToken",
    "JoinRequest",
    "LockedOut",
    "Passcode",
    "RemoteHost",
    "SeatRegistry",
    "WireProtocolError",
    "build_command",
    "client_peer_key",
    "decode_client_message",
    "decode_invite",
    "encode_invite",
    "hash_credential",
    "hash_passcode",
    "passcode_proof",
    "pin_words",
    "suggest_passcode",
]
