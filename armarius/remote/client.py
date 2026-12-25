"""Player-side Remote seat client over `Wire` and pinned TLS 1.3 (ADR 0009,
ADR 0013, ADR 0048, docs/threat-model-remote-seats.md).

Pattern: Ports and Adapters. `WireOpener` adapts any transport (aiohttp
WebSocket in production, in-memory `LoopPipe` in tests) to `SecureChannel`.
The client runs its asyncio loop on a dedicated daemon thread and never
touches Qt; the desktop attaches an Observer (`ClientCallbacks`) that bridges
events onto Qt's thread.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import ipaddress
import json
import logging
import re
import secrets
import threading
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any, Self, cast
from urllib.parse import urlsplit, urlunsplit

import aiohttp
from pydantic import TypeAdapter, ValidationError

from ..records import Character, Covenant, SagaInfo, Season, check_plain_id
from ..seats import Role
from ..store import InvalidRecord
from ..store.boundary import validate
from ..store.kinds import BY_NAME, SAGA
from .identity import KeychainStore, KeyStore, normalise_pin
from .invites import (
    InviteError,
    Passcode,
    decode_invite,
    hash_credential,
    hash_passcode,
    passcode_proof,
)
from .protocol import (
    PROTOCOL_VERSION,
    ChallengeMsg,
    ChunkMsg,
    ErrorCode,
    ErrorServerMsg,
    JoinStatusMsg,
    PasscodeChangedMsg,
    ResetRequestedMsg,
    ServerMessage,
    Side,
    ViewUpdateMsg,
    WelcomeMsg,
)
from .registry import JoinState
from .secure import (
    MAX_FRAME,
    ChannelClosed,
    ChannelError,
    HostKeyMismatch,
    SecureChannel,
    Wire,
)

log = logging.getLogger(__name__)

#: Bounds on chunked server replies (host-to-seat DoS guard).
MAX_ASSEMBLED_BYTES = 8 * 1024 * 1024
MAX_CHUNKS = 300
MAX_OPEN_CHUNKS = 4
#: Default heartbeat so dropped connections are detected within seconds.
WEBSOCKET_HEARTBEAT = 10.0

_HEX16 = re.compile(r"^[0-9a-f]{32}$")
_SEASONS: frozenset[str] = frozenset({"Spring", "Summer", "Autumn", "Winter"})
_SERVER_ADAPTER: TypeAdapter[ServerMessage] = TypeAdapter(ServerMessage)

WireOpener = Callable[[str], Awaitable[Wire]]


class SeatClientError(Exception):
    """Base error for player-side Remote seat failures."""


class UnreadableReply(SeatClientError):
    """The host sent a reply that failed size, shape or protocol checks."""


class HostUnreachableError(SeatClientError):
    """The host could not be reached over the network."""


class SeatEndedError(SeatClientError):
    """This computer's seat has ended (revoked, rotated key or missing)."""


class StillWaitingError(SeatClientError):
    """This computer's join request is still waiting for storyguide approval."""

    def __init__(self, words: tuple[str, ...]) -> None:
        super().__init__(
            "Your storyguide hasn't approved this computer yet. "
            "Read them your three words on your call."
        )
        self.words = words


class RefusalError(SeatClientError):
    """The host refused the request with a protocol error code."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        wait_seconds: int | None = None,
        older: Side | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.wait_seconds = wait_seconds
        self.older = older


class LockedOutError(RefusalError):
    """Too many wrong passcodes on this computer."""

    def __init__(self, message: str, wait_seconds: int) -> None:
        super().__init__("locked", message, wait_seconds=wait_seconds)
        self.wait_seconds: int = wait_seconds


class VersionMismatchError(RefusalError):
    """Host and player apps run different protocol versions."""

    def __init__(self, message: str, older: Side) -> None:
        super().__init__("other_version", message, older=older)
        self.older: Side = older


class OtherSagaError(RefusalError):
    """Another saga is hosted at the saved address."""

    def __init__(self, message: str) -> None:
        super().__init__("other_saga", message)


class SignedOutError(RefusalError):
    """The passcode changed on the host; the player must sign in again."""

    def __init__(self, message: str) -> None:
        super().__init__("signed_out", message)


class InviteRefusedError(RefusalError):
    """The Invite was refused locally or by the host."""

    def __init__(self, message: str) -> None:
        super().__init__("invalid_invite", message)


@dataclass(frozen=True, slots=True)
class StoredCredential:
    """One computer's Device credential and seat id in the OS keychain."""

    credential: str = field(repr=False)
    seat_id: str

    def __post_init__(self) -> None:
        if not self.credential.strip():
            raise ValueError("Device credential must not be empty.")
        check_plain_id(self.seat_id, "seat_id")


class DeviceVault:
    """Player Device credentials kept only in the OS keychain, keyed per
    `(host_pin, saga_id)` so one storyguide hosting multiple sagas never
    collides and v6 entries stay apart from 5.x."""

    KEY_PREFIX = "v6-credential:"
    _PROBE = "v6-probe"

    def __init__(self, store: KeyStore | None = None) -> None:
        self._store: KeyStore = store if store is not None else KeychainStore()

    @classmethod
    def entry_name(cls, pin: str, saga_id: str) -> str:
        return (
            f"{cls.KEY_PREFIX}{normalise_pin(pin)}:{check_plain_id(saga_id, 'saga_id')}"
        )

    def ensure_available(self) -> None:
        """Raise `NoKeychainError` now if this computer has no OS keychain."""
        self._store.get(self._PROBE)

    def save(self, pin: str, saga_id: str, credential: StoredCredential) -> None:
        payload = json.dumps(
            {"credential": credential.credential, "seat_id": credential.seat_id},
            separators=(",", ":"),
        )
        self._store.set(self.entry_name(pin, saga_id), payload)

    def load(self, pin: str, saga_id: str) -> StoredCredential | None:
        raw = self._store.get(self.entry_name(pin, saga_id))
        if raw is None:
            return None
        try:
            data: object = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        obj = cast("dict[str, object]", data)
        cred, seat_id = obj.get("credential"), obj.get("seat_id")
        if not isinstance(cred, str) or not isinstance(seat_id, str):
            return None
        try:
            return StoredCredential(credential=cred, seat_id=seat_id)
        except ValueError:
            return None

    def forget(self, pin: str, saga_id: str) -> None:
        self._store.delete(self.entry_name(pin, saga_id))


def _is_loopback_host(hostname: str) -> bool:
    if hostname.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def normalize_host_url(address: str) -> str:
    """Turn a pasted or Invite host address into its WebSocket `/ws` URL.
    Accepts `https://` and `wss://` anywhere, and `http://`/`ws://` only on
    loopback; refuses userinfo, query strings and fragments so nothing secret
    ever reaches tunnel logs."""
    cleaned = address.strip()
    if not cleaned:
        raise ValueError("Host address must not be empty.")
    parts = urlsplit(cleaned)
    if parts.username is not None or parts.password is not None:
        raise ValueError("Host address must not contain credentials.")
    if parts.query or parts.fragment:
        raise ValueError("Host address must not contain a query or fragment.")
    hostname = parts.hostname
    if not hostname:
        raise ValueError("Host address must name a host.")
    scheme = parts.scheme.lower()
    if scheme in ("https", "wss"):
        ws_scheme = "wss"
    elif scheme in ("http", "ws"):
        if not _is_loopback_host(hostname):
            raise ValueError("Host address must use https:// or wss://.")
        ws_scheme = "ws"
    else:
        raise ValueError("Host address must use https:// or wss://.")
    path = parts.path.rstrip("/")
    if not path.endswith("/ws"):
        path = f"{path}/ws"
    return urlunsplit((ws_scheme, parts.netloc, path, "", ""))


@dataclass
class _ChunkBuffer:
    total: int
    parts: list[bytes | None]
    size: int = 0


class ChunkAssembler:
    """Bounded reassembler for `ChunkMsg` frames from the host."""

    def __init__(
        self,
        *,
        max_assembled_bytes: int = MAX_ASSEMBLED_BYTES,
        max_chunks: int = MAX_CHUNKS,
        max_open: int = MAX_OPEN_CHUNKS,
    ) -> None:
        self._max_bytes = max_assembled_bytes
        self._max_chunks = max_chunks
        self._max_open = max_open
        self._buffers: dict[str, _ChunkBuffer] = {}

    def clear(self) -> None:
        self._buffers.clear()

    def feed(self, chunk: ChunkMsg) -> bytes | None:
        if chunk.total < 1 or chunk.total > self._max_chunks:
            raise UnreadableReply("Host sent an invalid chunk count.")
        if chunk.index < 0 or chunk.index >= chunk.total:
            raise UnreadableReply("Host sent an out-of-range chunk index.")
        try:
            data = base64.b64decode(chunk.data_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise UnreadableReply("Host sent unreadable chunk data.") from exc
        buf = self._buffers.get(chunk.chunk_id)
        if buf is None:
            if len(self._buffers) >= self._max_open:
                raise UnreadableReply("Host sent too many unfinished chunked replies.")
            buf = _ChunkBuffer(total=chunk.total, parts=[None] * chunk.total)
            self._buffers[chunk.chunk_id] = buf
        elif buf.total != chunk.total:
            raise UnreadableReply("Host sent conflicting chunk totals.")
        if buf.parts[chunk.index] is not None:
            raise UnreadableReply("Host sent a duplicate chunk.")
        if buf.size + len(data) > self._max_bytes:
            raise UnreadableReply("Host reply exceeds the maximum allowed size.")
        buf.parts[chunk.index] = data
        buf.size += len(data)
        if all(part is not None for part in buf.parts):
            del self._buffers[chunk.chunk_id]
            return b"".join(part for part in buf.parts if part is not None)
        return None


def decode_server_message(
    raw: bytes, *, max_bytes: int = MAX_ASSEMBLED_BYTES
) -> ServerMessage:
    """Size- and shape-check a host-to-seat message strictly before use."""
    if len(raw) > max_bytes:
        raise UnreadableReply("Host reply exceeds the size limit.")
    try:
        return _SERVER_ADAPTER.validate_json(raw)
    except (ValidationError, ValueError) as exc:
        raise UnreadableReply("Host sent an unreadable reply.") from exc


@dataclass(frozen=True, slots=True)
class RemoteDiaryEntry:
    """One Diary entry received from the host."""

    year: int
    season: Season
    actor: str
    words: str


@dataclass(frozen=True, slots=True)
class RemoteView:
    """Validated snapshot of the saga as this seat may read it."""

    change_counter: int
    info: SagaInfo
    covenants: tuple[Covenant, ...]
    characters: tuple[Character, ...]
    versions: Mapping[str, int]
    pictures: frozenset[str]
    diary: tuple[RemoteDiaryEntry, ...]


def _as_strict_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise UnreadableReply(f"Host view has invalid {name}.")
    return value


def _parse_records(
    raw_records: object,
) -> tuple[tuple[Covenant, ...], tuple[Character, ...], dict[str, int]]:
    if not isinstance(raw_records, list):
        raise UnreadableReply("Host view records must be a list.")
    covenants: list[Covenant] = []
    characters: list[Character] = []
    versions: dict[str, int] = {}
    for entry in cast("list[object]", raw_records):
        if not isinstance(entry, dict):
            raise UnreadableReply("Host view record entry must be an object.")
        item = cast("dict[str, object]", entry)
        kind_name = item.get("kind")
        if not isinstance(kind_name, str) or kind_name not in BY_NAME:
            raise UnreadableReply("Host view named an unknown record kind.")
        version = _as_strict_int(item.get("version"), "record version")
        if version < 1:
            raise UnreadableReply("Host view record version must be positive.")
        fields = item.get("fields")
        if not isinstance(fields, dict):
            raise UnreadableReply("Host view record fields must be an object.")
        field_map = cast("dict[str, Any]", fields)
        try:
            record = validate(BY_NAME[kind_name], field_map, found_in="host view")
            check_plain_id(record.id, "id")
        except (InvalidRecord, ValueError) as exc:
            raise UnreadableReply(str(exc)) from exc
        if record.id in versions:
            raise UnreadableReply("Host view listed a record id twice.")
        versions[record.id] = version
        if isinstance(record, Covenant):
            covenants.append(record)
        elif isinstance(record, Character):
            characters.append(record)
    return tuple(covenants), tuple(characters), versions


def _parse_diary(raw_diary: object) -> tuple[RemoteDiaryEntry, ...]:
    if not isinstance(raw_diary, list):
        raise UnreadableReply("Host view diary must be a list.")
    entries: list[RemoteDiaryEntry] = []
    for entry in cast("list[object]", raw_diary):
        if not isinstance(entry, dict):
            raise UnreadableReply("Host view diary entry must be an object.")
        item = cast("dict[str, object]", entry)
        year = _as_strict_int(item.get("year"), "diary year")
        season, actor, words = item.get("season"), item.get("actor"), item.get("words")
        if (
            not isinstance(season, str)
            or season not in _SEASONS
            or not isinstance(actor, str)
            or not isinstance(words, str)
        ):
            raise UnreadableReply("Host view diary entry is malformed.")
        entries.append(
            RemoteDiaryEntry(
                year=year,
                season=cast("Season", season),
                actor=actor,
                words=words,
            )
        )
    return tuple(entries)


def parse_remote_view(raw: object) -> RemoteView:
    """Validate a `SeatView` payload sent by the host at the boundary."""
    if not isinstance(raw, dict):
        raise UnreadableReply("Host view must be an object.")
    obj = cast("dict[str, object]", raw)
    counter = _as_strict_int(obj.get("change_counter"), "change_counter")
    if counter < 0:
        raise UnreadableReply("Host view change_counter must not be negative.")
    raw_info = obj.get("info")
    if not isinstance(raw_info, dict):
        raise UnreadableReply("Host view info must be an object.")
    try:
        info = validate(SAGA, cast("dict[str, Any]", raw_info), found_in="host view")
    except InvalidRecord as exc:
        raise UnreadableReply(str(exc)) from exc
    covenants, characters, versions = _parse_records(obj.get("records"))
    raw_pictures = obj.get("pictures")
    if not isinstance(raw_pictures, list) or not all(
        isinstance(name, str) and bool(name)
        for name in cast("list[object]", raw_pictures)
    ):
        raise UnreadableReply("Host view pictures must be a list of names.")
    pictures = frozenset(cast("list[str]", raw_pictures))
    diary = _parse_diary(obj.get("diary"))
    return RemoteView(
        change_counter=counter,
        info=info,
        covenants=covenants,
        characters=characters,
        versions=versions,
        pictures=pictures,
        diary=diary,
    )


@dataclass(frozen=True, slots=True)
class JoinPollResult:
    """Outcome of redeeming an Invite or polling a waiting join request."""

    status: JoinState
    seat_id: str | None = None
    words: tuple[str, ...] = ()
    saga_id: str = ""
    pin: str = ""
    address: str = ""


@dataclass(frozen=True, slots=True)
class SignedIn:
    """Outcome of signing in to a hosted saga."""

    seat_id: str
    role: Role
    view: RemoteView


@dataclass(frozen=True, slots=True)
class ClientCallbacks:
    """Observer hooks called from the client's background thread."""

    on_view: Callable[[RemoteView, Role], None] | None = None
    on_connection_lost: Callable[[], None] | None = None
    on_reconnected: Callable[[RemoteView, Role], None] | None = None
    on_ended: Callable[[str], None] | None = None
    on_signed_out: Callable[[str], None] | None = None
    on_error: Callable[[SeatClientError], None] | None = None


@dataclass(frozen=True, slots=True)
class _DerivedKey:
    """Derived scrypt passcode key kept in memory alone for auto-reconnect."""

    salt: str
    digest: str = field(repr=False)


class _ClientWebSocketWire:
    """Adapter presenting an outbound aiohttp WebSocket as a `Wire`."""

    def __init__(
        self, session: aiohttp.ClientSession, ws: aiohttp.ClientWebSocketResponse
    ) -> None:
        self._session = session
        self._ws = ws

    async def send(self, data: bytes) -> None:
        if self._ws.closed:
            raise ChannelClosed("WebSocket closed.")
        try:
            await self._ws.send_bytes(data)
        except (aiohttp.ClientError, OSError) as exc:
            raise ChannelClosed("WebSocket send failed.") from exc

    async def receive(self) -> bytes:
        try:
            msg = await self._ws.receive()
        except (aiohttp.ClientError, OSError) as exc:
            raise ChannelClosed("WebSocket receive failed.") from exc
        if msg.type is aiohttp.WSMsgType.BINARY:
            return bytes(msg.data)
        raise ChannelClosed("WebSocket closed.")

    async def aclose(self) -> None:
        try:
            if not self._ws.closed:
                await self._ws.close()
        finally:
            await self._session.close()


async def _open_websocket(url: str) -> Wire:
    session = aiohttp.ClientSession()
    try:
        ws = await session.ws_connect(
            url,
            max_msg_size=MAX_FRAME,
            heartbeat=WEBSOCKET_HEARTBEAT,
        )
    except Exception:
        await session.close()
        raise
    return _ClientWebSocketWire(session, ws)


def _error_from_server(msg: ErrorServerMsg) -> SeatClientError:
    if msg.code == "locked":
        wait = msg.wait_seconds if msg.wait_seconds is not None else 2
        return LockedOutError(msg.message, wait)
    if msg.code == "other_version":
        older: Side = msg.older if msg.older is not None else "seat"
        return VersionMismatchError(msg.message, older)
    if msg.code == "other_saga":
        return OtherSagaError(msg.message)
    if msg.code == "signed_out":
        return SignedOutError(msg.message)
    if msg.code == "revoked":
        return SeatEndedError(msg.message)
    if msg.code == "invalid_invite":
        return InviteRefusedError(msg.message)
    return RefusalError(
        msg.code, msg.message, wait_seconds=msg.wait_seconds, older=msg.older
    )


def _validate_challenge(msg: ChallengeMsg) -> tuple[str, str]:
    if not _HEX16.fullmatch(msg.salt) or not msg.nonce or len(msg.nonce) > 128:
        raise UnreadableReply("Host sent an invalid sign-in challenge.")
    return msg.salt, msg.nonce


def _check_computer_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned or len(cleaned) > 60 or not cleaned.isprintable():
        raise InviteRefusedError("Give this computer a short plain-text name.")
    return cleaned


class SeatClient:
    """Player-side Remote seat client on a dedicated asyncio thread.

    Handles redeeming an Invite, polling for approval, signing in with the
    derived key kept only in memory, automatic reconnection with capped
    exponential back-off on lost connections, forgotten-passcode requests,
    and changing the passcode.
    """

    def __init__(
        self,
        *,
        vault: DeviceVault | None = None,
        opener: WireOpener | None = None,
        callbacks: ClientCallbacks | None = None,
        timeout: float = 15.0,
        backoff_base: float = 1.0,
        backoff_max: float = 30.0,
    ) -> None:
        self._vault = vault if vault is not None else DeviceVault()
        self._opener: WireOpener = opener if opener is not None else _open_websocket
        self._callbacks = callbacks if callbacks is not None else ClientCallbacks()
        self._timeout = timeout
        self._backoff_base = backoff_base
        self._backoff_max = backoff_max

        self._state_lock = threading.Lock()
        self._signed_in = False
        self._view: RemoteView | None = None
        self._role: Role | None = None
        self._seat_id: str | None = None
        self._saga_id: str | None = None
        self._pin: str | None = None
        self._address: str | None = None
        self._derived_key: _DerivedKey | None = None
        self._closed = False

        # Loop-owned state.
        self._channel: SecureChannel | None = None
        self._wire: Wire | None = None
        self._channel_target: tuple[str, str] | None = None
        self._assembler = ChunkAssembler()
        self._send_lock: asyncio.Lock | None = None
        self._pending: dict[str, asyncio.Future[ServerMessage]] = {}
        self._reader_task: asyncio.Task[None] | None = None

        ready: Future[asyncio.AbstractEventLoop] = Future()
        self._thread = threading.Thread(
            target=self._run_loop, args=(ready,), name="remote-seat-client", daemon=True
        )
        self._thread.start()
        self._loop = ready.result(timeout=10)

    def __repr__(self) -> str:
        with self._state_lock:
            return (
                f"SeatClient(signed_in={self._signed_in!r}, "
                f"seat_id={self._seat_id!r}, saga_id={self._saga_id!r})"
            )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @property
    def signed_in(self) -> bool:
        with self._state_lock:
            return self._signed_in

    @property
    def view(self) -> RemoteView | None:
        with self._state_lock:
            return self._view

    @property
    def role(self) -> Role | None:
        with self._state_lock:
            return self._role

    @property
    def seat_id(self) -> str | None:
        with self._state_lock:
            return self._seat_id

    @property
    def saga_id(self) -> str | None:
        with self._state_lock:
            return self._saga_id

    @property
    def pin(self) -> str | None:
        with self._state_lock:
            return self._pin

    @property
    def address(self) -> str | None:
        with self._state_lock:
            return self._address

    @property
    def has_derived_key(self) -> bool:
        with self._state_lock:
            return self._derived_key is not None

    def _run_loop(self, ready: Future[asyncio.AbstractEventLoop]) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._send_lock = asyncio.Lock()
        ready.set_result(loop)
        try:
            loop.run_forever()
        finally:
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(
                    asyncio.gather(*pending, return_exceptions=True)
                )
            loop.close()

    def _submit[T](self, coro: Coroutine[Any, Any, T]) -> T:
        if self._closed or not self._loop.is_running():
            raise SeatClientError("The seat client is closed.")
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result()

    # -- Public synchronous operations -----------------------------------------

    def redeem(self, invite_token: str, computer_name: str) -> JoinPollResult:
        """Redeem a fresh v6 Invite after generating and storing a Device
        credential in the OS keychain. Refuses before spending if no OS
        keychain is available."""
        try:
            invite = decode_invite(invite_token.strip())
        except InviteError as exc:
            raise InviteRefusedError(str(exc)) from exc
        clean_name = _check_computer_name(computer_name)
        try:
            normalize_host_url(invite.address)
        except ValueError as exc:
            raise InviteRefusedError(str(exc)) from exc
        self._vault.ensure_available()
        previous = self._vault.load(invite.pin, invite.saga_id)
        credential = StoredCredential(
            credential=secrets.token_urlsafe(32), seat_id=invite.seat_id
        )
        self._vault.save(invite.pin, invite.saga_id, credential)
        try:
            return self._submit(
                self._redeem_async(
                    invite.address,
                    invite.pin,
                    invite.saga_id,
                    invite.seat_id,
                    invite_token.strip(),
                    hash_credential(credential.credential),
                    clean_name,
                )
            )
        except BaseException:
            if previous is None:
                self._vault.forget(invite.pin, invite.saga_id)
            else:
                self._vault.save(invite.pin, invite.saga_id, previous)
            raise

    def poll_join_status(self, address: str, pin: str, saga_id: str) -> JoinPollResult:
        """Ask the host how this computer's redeemed Invite stands."""
        clean_pin = normalise_pin(pin)
        clean_saga = check_plain_id(saga_id, "saga_id")
        stored = self._vault.load(clean_pin, clean_saga)
        if stored is None:
            return JoinPollResult(
                status="lapsed", saga_id=clean_saga, pin=clean_pin, address=address
            )
        result = self._submit(
            self._poll_status_async(address, clean_pin, clean_saga, stored.credential)
        )
        if result.status in ("rejected", "lapsed"):
            self._vault.forget(clean_pin, clean_saga)
        return result

    def sign_in(self, address: str, pin: str, saga_id: str, passcode: str) -> SignedIn:
        """Sign in with `passcode`, keeping only the derived scrypt key in
        memory for auto-reconnection, and start receiving live view updates."""
        clean_pin = normalise_pin(pin)
        clean_saga = check_plain_id(saga_id, "saga_id")
        stored = self._vault.load(clean_pin, clean_saga)
        if stored is None:
            raise SeatEndedError(
                "This computer has no saved seat for that saga. "
                "Ask your storyguide for a new invite."
            )
        return self._submit(
            self._sign_in_async(address, clean_pin, clean_saga, stored, passcode)
        )

    def request_reset(self, address: str, pin: str, saga_id: str) -> None:
        """Tell the host that this player has forgotten their passcode."""
        clean_pin = normalise_pin(pin)
        clean_saga = check_plain_id(saga_id, "saga_id")
        stored = self._vault.load(clean_pin, clean_saga)
        if stored is None:
            raise SeatEndedError(
                "This computer has no saved seat for that saga. "
                "Ask your storyguide for a new invite."
            )
        self._submit(self._request_reset_async(address, clean_pin, clean_saga, stored))

    def change_passcode(self, old_passcode: str, new_passcode: str) -> None:
        """Change the player's passcode on an already signed-in connection,
        updating the in-memory derived key on success (ADR 0013)."""
        try:
            new_hashed = Passcode.of(new_passcode)
        except InviteError as exc:
            raise RefusalError("malformed", str(exc)) from exc
        self._submit(self._change_passcode_async(old_passcode, new_hashed))

    def change_passcode_with_sign_in(
        self,
        address: str,
        pin: str,
        saga_id: str,
        old_passcode: str,
        new_passcode: str,
    ) -> None:
        """Sign in on a temporary connection, change the passcode, and close."""
        try:
            new_hashed = Passcode.of(new_passcode)
        except InviteError as exc:
            raise RefusalError("malformed", str(exc)) from exc
        clean_pin = normalise_pin(pin)
        clean_saga = check_plain_id(saga_id, "saga_id")
        stored = self._vault.load(clean_pin, clean_saga)
        if stored is None:
            raise SeatEndedError(
                "This computer has no saved seat for that saga. "
                "Ask your storyguide for a new invite."
            )
        self._submit(
            self._change_passcode_offline_async(
                address, clean_pin, clean_saga, stored, old_passcode, new_hashed
            )
        )

    def close(self) -> None:
        """Stop auto-reconnect, close the connection, and wipe the derived key."""
        with self._state_lock:
            if self._closed:
                return
            self._closed = True
            self._signed_in = False
            self._derived_key = None
            self._view = None
            self._role = None
        if self._loop.is_running():
            try:
                asyncio.run_coroutine_threadsafe(
                    self._shutdown_async(), self._loop
                ).result(timeout=5)
            except TimeoutError, RuntimeError:
                pass
            self._loop.call_soon_threadsafe(self._loop.stop)
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout=5)

    # -- Loop-owned transport helpers ------------------------------------------

    async def _shutdown_async(self) -> None:
        if self._reader_task is not None:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
            self._reader_task = None
        self._fail_pending(SeatClientError("The seat client closed."))
        await self._close_channel()

    async def _close_channel(self) -> None:
        channel, self._channel = self._channel, None
        wire, self._wire = self._wire, None
        self._channel_target = None
        self._assembler.clear()
        if channel is not None:
            try:
                await channel.close()
            except ChannelError:
                pass
        if isinstance(wire, _ClientWebSocketWire):
            try:
                await wire.aclose()
            except aiohttp.ClientError, OSError:
                pass

    async def _ensure_channel(self, address: str, pin: str) -> SecureChannel:
        url = normalize_host_url(address)
        if self._channel is not None and self._channel_target == (url, pin):
            return self._channel
        await self._close_channel()
        try:
            async with asyncio.timeout(self._timeout):
                wire = await self._opener(url)
                try:
                    channel = await SecureChannel.connect(wire, pin)
                except Exception:
                    if isinstance(wire, _ClientWebSocketWire):
                        await wire.aclose()
                    raise
        except HostKeyMismatch as exc:
            raise SeatEndedError(str(exc)) from exc
        except (
            ChannelError,
            ConnectionError,
            TimeoutError,
            OSError,
            aiohttp.ClientError,
        ) as exc:
            raise HostUnreachableError(
                "The host can't be reached. Check the storyguide is hosting, "
                "and try again."
            ) from exc
        self._channel = channel
        self._wire = wire
        self._channel_target = (url, pin)
        self._assembler.clear()
        return channel

    async def _send_raw(self, channel: SecureChannel, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        assert self._send_lock is not None
        try:
            async with self._send_lock:
                async with asyncio.timeout(self._timeout):
                    await channel.send(encoded)
        except (ChannelError, ConnectionError, TimeoutError, OSError) as exc:
            await self._close_channel()
            raise HostUnreachableError("The connection to the host was lost.") from exc

    async def _recv_message(
        self, channel: SecureChannel, *, timeout: float | None = None
    ) -> ServerMessage:
        while True:
            try:
                if timeout is None:
                    raw = await channel.receive()
                else:
                    async with asyncio.timeout(timeout):
                        raw = await channel.receive()
            except (
                ChannelClosed,
                ChannelError,
                ConnectionError,
                TimeoutError,
                OSError,
            ) as exc:
                raise HostUnreachableError(
                    "The connection to the host was lost."
                ) from exc
            msg = decode_server_message(raw)
            if isinstance(msg, ChunkMsg):
                assembled = self._assembler.feed(msg)
                if assembled is None:
                    continue
                inner = decode_server_message(assembled)
                if isinstance(inner, ChunkMsg):
                    raise UnreadableReply("Host sent nested chunked replies.")
                return inner
            return msg

    async def _exchange_pre_auth(
        self, address: str, pin: str, payload: dict[str, Any]
    ) -> ServerMessage:
        channel = await self._ensure_channel(address, pin)
        try:
            await self._send_raw(channel, payload)
            return await self._recv_message(channel, timeout=self._timeout)
        except UnreadableReply, HostUnreachableError:
            await self._close_channel()
            raise

    # -- Protocol flows --------------------------------------------------------

    async def _redeem_async(
        self,
        address: str,
        pin: str,
        saga_id: str,
        seat_id: str,
        invite_token: str,
        credential_hash: str,
        computer: str,
    ) -> JoinPollResult:
        reply = await self._exchange_pre_auth(
            address,
            pin,
            {
                "type": "redeem_invite",
                "protocol": PROTOCOL_VERSION,
                "invite": invite_token,
                "credential_hash": credential_hash,
                "computer": computer,
            },
        )
        if isinstance(reply, ErrorServerMsg):
            await self._close_channel()
            raise _error_from_server(reply)
        if not isinstance(reply, JoinStatusMsg) or reply.status != "waiting":
            await self._close_channel()
            raise UnreadableReply("Host sent an unexpected reply to the Invite.")
        if (
            not reply.words
            or len(reply.words) != 3
            or not all(word.strip() for word in reply.words)
        ):
            await self._close_channel()
            raise UnreadableReply("Host did not send three verification words.")
        return JoinPollResult(
            status="waiting",
            seat_id=reply.seat_id or seat_id,
            words=tuple(reply.words),
            saga_id=saga_id,
            pin=pin,
            address=address,
        )

    async def _poll_status_async(
        self, address: str, pin: str, saga_id: str, credential: str
    ) -> JoinPollResult:
        reply = await self._exchange_pre_auth(
            address,
            pin,
            {
                "type": "get_join_status",
                "protocol": PROTOCOL_VERSION,
                "saga_id": saga_id,
                "credential": credential,
            },
        )
        if isinstance(reply, ErrorServerMsg):
            await self._close_channel()
            raise _error_from_server(reply)
        if not isinstance(reply, JoinStatusMsg):
            await self._close_channel()
            raise UnreadableReply("Host sent an unexpected reply while waiting.")
        words = tuple(reply.words) if reply.words else ()
        return JoinPollResult(
            status=reply.status,
            seat_id=reply.seat_id,
            words=words,
            saga_id=saga_id,
            pin=pin,
            address=address,
        )

    async def _authenticate(
        self,
        address: str,
        pin: str,
        saga_id: str,
        stored: StoredCredential,
        *,
        passcode: str | None = None,
        derived: _DerivedKey | None = None,
    ) -> tuple[WelcomeMsg, RemoteView, _DerivedKey]:
        channel = await self._ensure_channel(address, pin)
        await self._send_raw(
            channel,
            {
                "type": "hello",
                "protocol": PROTOCOL_VERSION,
                "saga_id": saga_id,
                "seat_id": stored.seat_id,
                "credential": stored.credential,
            },
        )
        first = await self._recv_message(channel, timeout=self._timeout)
        if isinstance(first, ErrorServerMsg):
            if first.code == "unauthenticated":
                await self._classify_unauthenticated(
                    channel, saga_id, stored.credential, first.message
                )
            raise _error_from_server(first)
        if not isinstance(first, ChallengeMsg):
            raise UnreadableReply("Host did not send a sign-in challenge.")
        salt, nonce = _validate_challenge(first)
        if derived is not None:
            if derived.salt != salt:
                raise SignedOutError("Your passcode changed on the host.")
            key = derived
        else:
            assert passcode is not None
            try:
                digest = hash_passcode(passcode, bytes.fromhex(salt))
            except InviteError as exc:
                raise RefusalError("unauthenticated", str(exc)) from exc
            key = _DerivedKey(salt=salt, digest=digest)
        proof = passcode_proof(key.digest, nonce, pin)
        await self._send_raw(channel, {"type": "prove", "proof": proof})
        second = await self._recv_message(channel, timeout=self._timeout)
        if isinstance(second, ErrorServerMsg):
            raise _error_from_server(second)
        if not isinstance(second, WelcomeMsg):
            raise UnreadableReply("Host did not send a welcome message.")
        if second.seat_id != stored.seat_id:
            raise UnreadableReply("Host welcomed a different seat than asked for.")
        view = parse_remote_view(second.view)
        return second, view, key

    async def _classify_unauthenticated(
        self, channel: SecureChannel, saga_id: str, credential: str, message: str
    ) -> None:
        """Distinguish a still-waiting join request from a revoked/ended seat."""
        try:
            await self._send_raw(
                channel,
                {
                    "type": "get_join_status",
                    "protocol": PROTOCOL_VERSION,
                    "saga_id": saga_id,
                    "credential": credential,
                },
            )
            status_msg = await self._recv_message(channel, timeout=self._timeout)
        except SeatClientError:
            raise SeatEndedError(message) from None
        if (
            isinstance(status_msg, JoinStatusMsg)
            and status_msg.status == "waiting"
            and status_msg.words
        ):
            raise StillWaitingError(tuple(status_msg.words))
        raise SeatEndedError(message)

    async def _sign_in_async(
        self,
        address: str,
        pin: str,
        saga_id: str,
        stored: StoredCredential,
        passcode: str,
    ) -> SignedIn:
        if self._reader_task is not None:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
            self._reader_task = None
        try:
            welcome, view, key = await self._authenticate(
                address, pin, saga_id, stored, passcode=passcode
            )
        except LockedOutError:
            # Keep connection open on lockout; the host keeps it open too.
            raise
        except SeatClientError:
            await self._close_channel()
            raise
        with self._state_lock:
            self._signed_in = True
            self._view = view
            self._role = welcome.role
            self._seat_id = welcome.seat_id
            self._saga_id = saga_id
            self._pin = pin
            self._address = address
            self._derived_key = key
        self._reader_task = self._loop.create_task(self._reader_loop())
        return SignedIn(seat_id=welcome.seat_id, role=welcome.role, view=view)

    async def _request_reset_async(
        self, address: str, pin: str, saga_id: str, stored: StoredCredential
    ) -> None:
        reply = await self._exchange_pre_auth(
            address,
            pin,
            {
                "type": "request_reset",
                "protocol": PROTOCOL_VERSION,
                "saga_id": saga_id,
                "seat_id": stored.seat_id,
                "credential": stored.credential,
            },
        )
        await self._close_channel()
        if isinstance(reply, ErrorServerMsg):
            if reply.code == "unauthenticated":
                raise SeatEndedError(reply.message)
            raise _error_from_server(reply)
        if not isinstance(reply, ResetRequestedMsg):
            raise UnreadableReply("Host sent an unexpected reply to reset request.")

    async def _send_signed_in_request(self, payload: dict[str, Any]) -> ServerMessage:
        channel = self._channel
        if channel is None or not self.signed_in:
            raise HostUnreachableError("Not connected to the host.")
        req_id = f"req-{secrets.token_hex(8)}"
        payload = {**payload, "request_id": req_id}
        waiter: asyncio.Future[ServerMessage] = self._loop.create_future()
        self._pending[req_id] = waiter
        try:
            await self._send_raw(channel, payload)
            async with asyncio.timeout(self._timeout):
                return await waiter
        except TimeoutError as exc:
            raise HostUnreachableError("The host did not answer in time.") from exc
        finally:
            self._pending.pop(req_id, None)

    async def _change_passcode_async(
        self, old_passcode: str, new_hashed: Passcode
    ) -> None:
        with self._state_lock:
            pin = self._pin
        if pin is None or not self.signed_in:
            raise HostUnreachableError("Not connected to the host.")
        start_reply = await self._send_signed_in_request(
            {"type": "start_passcode_change"}
        )
        if isinstance(start_reply, ErrorServerMsg):
            raise _error_from_server(start_reply)
        if not isinstance(start_reply, ChallengeMsg):
            raise UnreadableReply("Host did not send a passcode-change challenge.")
        salt, nonce = _validate_challenge(start_reply)
        try:
            old_digest = hash_passcode(old_passcode, bytes.fromhex(salt))
        except InviteError as exc:
            raise RefusalError("unauthenticated", str(exc)) from exc
        proof = passcode_proof(old_digest, nonce, pin)
        finish_reply = await self._send_signed_in_request(
            {
                "type": "change_passcode",
                "proof": proof,
                "salt": new_hashed.salt,
                "digest": new_hashed.digest,
            }
        )
        if isinstance(finish_reply, ErrorServerMsg):
            raise _error_from_server(finish_reply)
        if not isinstance(finish_reply, PasscodeChangedMsg):
            raise UnreadableReply("Host did not confirm the passcode change.")
        with self._state_lock:
            self._derived_key = _DerivedKey(
                salt=new_hashed.salt, digest=new_hashed.digest
            )

    async def _change_passcode_offline_async(
        self,
        address: str,
        pin: str,
        saga_id: str,
        stored: StoredCredential,
        old_passcode: str,
        new_hashed: Passcode,
    ) -> None:
        try:
            await self._authenticate(
                address, pin, saga_id, stored, passcode=old_passcode
            )
            channel = self._channel
            assert channel is not None
            req_start = f"req-{secrets.token_hex(8)}"
            await self._send_raw(
                channel, {"type": "start_passcode_change", "request_id": req_start}
            )
            start_reply = await self._recv_message(channel, timeout=self._timeout)
            while isinstance(start_reply, ViewUpdateMsg):
                start_reply = await self._recv_message(channel, timeout=self._timeout)
            if isinstance(start_reply, ErrorServerMsg):
                raise _error_from_server(start_reply)
            if (
                not isinstance(start_reply, ChallengeMsg)
                or start_reply.request_id != req_start
            ):
                raise UnreadableReply("Host did not send a passcode-change challenge.")
            salt, nonce = _validate_challenge(start_reply)
            old_digest = hash_passcode(old_passcode, bytes.fromhex(salt))
            proof = passcode_proof(old_digest, nonce, pin)
            req_change = f"req-{secrets.token_hex(8)}"
            await self._send_raw(
                channel,
                {
                    "type": "change_passcode",
                    "request_id": req_change,
                    "proof": proof,
                    "salt": new_hashed.salt,
                    "digest": new_hashed.digest,
                },
            )
            finish_reply = await self._recv_message(channel, timeout=self._timeout)
            while isinstance(finish_reply, ViewUpdateMsg):
                finish_reply = await self._recv_message(channel, timeout=self._timeout)
            if isinstance(finish_reply, ErrorServerMsg):
                raise _error_from_server(finish_reply)
            if (
                not isinstance(finish_reply, PasscodeChangedMsg)
                or finish_reply.request_id != req_change
            ):
                raise UnreadableReply("Host did not confirm the passcode change.")
        finally:
            await self._close_channel()

    # -- Background reader and auto-reconnect ----------------------------------

    def _fail_pending(self, error: Exception) -> None:
        pending, self._pending = self._pending, {}
        for waiter in pending.values():
            if not waiter.done():
                waiter.set_exception(error)

    def _clear_session_state(self) -> None:
        with self._state_lock:
            self._signed_in = False
            self._view = None
            self._role = None
            self._derived_key = None

    def _notify[T](self, fn: Callable[[T], None] | None, arg: T) -> None:
        if fn is None:
            return
        try:
            fn(arg)
        except Exception:
            log.exception("Seat client callback raised an error.")

    def _notify_view(
        self,
        fn: Callable[[RemoteView, Role], None] | None,
        view: RemoteView,
        role: Role,
    ) -> None:
        if fn is None:
            return
        try:
            fn(view, role)
        except Exception:
            log.exception("Seat client view callback raised an error.")

    async def _reader_loop(self) -> None:
        try:
            while not self._closed:
                channel = self._channel
                if channel is None:
                    return
                try:
                    msg = await self._recv_message(channel)
                except HostUnreachableError as exc:
                    self._fail_pending(exc)
                    await self._close_channel()
                    if self._closed:
                        return
                    if not await self._reconnect_loop():
                        return
                    continue
                except UnreadableReply as exc:
                    await self._stop_with_error(exc)
                    return
                if not await self._handle_message(msg):
                    return
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Unexpected error in seat client reader loop.")
            await self._stop_with_error(UnreadableReply(str(exc)))

    async def _handle_message(self, msg: ServerMessage) -> bool:
        """Process one message on a signed-in channel. Returns False when the
        session has ended and retries must stop."""
        req_id = getattr(msg, "request_id", None)
        if isinstance(req_id, str) and req_id in self._pending:
            waiter = self._pending.pop(req_id)
            if not waiter.done():
                waiter.set_result(msg)
            return True
        if isinstance(msg, ViewUpdateMsg):
            try:
                view = parse_remote_view(msg.view)
            except UnreadableReply as exc:
                await self._stop_with_error(exc)
                return False
            with self._state_lock:
                role = msg.role if msg.role is not None else self._role
                if role is None:
                    await self._stop_with_error(
                        UnreadableReply("Host sent a view update without a role.")
                    )
                    return False
                self._view = view
                self._role = role
            self._notify_view(self._callbacks.on_view, view, role)
            return True
        if isinstance(msg, ErrorServerMsg):
            await self._stop_with_error(_error_from_server(msg))
            return False
        await self._stop_with_error(UnreadableReply("Host sent an unexpected message."))
        return False

    async def _stop_with_error(self, error: SeatClientError) -> None:
        self._fail_pending(error)
        self._clear_session_state()
        await self._close_channel()
        if isinstance(error, SeatEndedError):
            self._notify(self._callbacks.on_ended, str(error))
        elif isinstance(error, SignedOutError):
            self._notify(self._callbacks.on_signed_out, str(error))
        else:
            self._notify(self._callbacks.on_error, error)

    async def _reconnect_loop(self) -> bool:
        """Retry connecting with capped exponential back-off on lost
        connections only. Every refusal stops retries immediately."""
        with self._state_lock:
            address, pin, saga_id = self._address, self._pin, self._saga_id
            key = self._derived_key
        if address is None or pin is None or saga_id is None or key is None:
            self._clear_session_state()
            return False
        stored = self._vault.load(pin, saga_id)
        if stored is None:
            await self._stop_with_error(
                SeatEndedError("This computer's seat is no longer in the keychain.")
            )
            return False
        if self._callbacks.on_connection_lost is not None:
            try:
                self._callbacks.on_connection_lost()
            except Exception:
                log.exception("on_connection_lost callback raised an error.")
        delay = self._backoff_base
        while not self._closed:
            await asyncio.sleep(delay)
            if self._closed:
                return False
            try:
                welcome, view, _ = await self._authenticate(
                    address, pin, saga_id, stored, derived=key
                )
            except HostUnreachableError:
                await self._close_channel()
                delay = min(delay * 2, self._backoff_max)
                continue
            except SeatClientError as exc:
                await self._stop_with_error(exc)
                return False
            with self._state_lock:
                self._signed_in = True
                self._view = view
                self._role = welcome.role
            self._notify_view(self._callbacks.on_reconnected, view, welcome.role)
            return True
        return False
