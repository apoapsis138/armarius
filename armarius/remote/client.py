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
import contextlib
import json
import logging
import re
import secrets
import threading
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from typing import Any, Final, Self, cast

import aiohttp
from pydantic import TypeAdapter, ValidationError

from ..records import (
    Record,
    SagaDate,
    SagaInfo,
    check_plain_id,
    is_whole_number,
)
from ..seats import Role
from ..settings import normalize_host_url
from ..store import InvalidRecord
from ..store.boundary import parse_date, validate
from ..store.kinds import BY_NAME, SAGA, kind_of
from .identity import KeychainStore, KeyStore, NoKeychainError, normalise_pin
from .invites import (
    InviteError,
    Passcode,
    decode_invite,
    hash_credential,
    hash_passcode,
    passcode_proof,
)
from .limits import Limits
from .page_asks import (
    Answering,
    AskForm,
    Asking,
    Made,
    TurnedDown,
    read_answer,
    write_asking,
)
from .protocol import (
    PIECE,
    PIECES_AT_ONCE,
    PROTOCOL_VERSION,
    ChallengeMsg,
    ChunkMsg,
    CommandAppliedMsg,
    CommandRefusedMsg,
    ErrorCode,
    ErrorServerMsg,
    JoinStatusMsg,
    PageAnswerMsg,
    PasscodeChangedMsg,
    PictureMsg,
    PortraitWantedMsg,
    ResetRequestedMsg,
    ServerMessage,
    Side,
    ViewMsg,
    ViewUpdateMsg,
    WelcomeMsg,
    WireSeatView,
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
from .view_codec import CodecError

log = logging.getLogger(__name__)

#: Bounds on chunked server replies (host-to-seat DoS guard).
MAX_ASSEMBLED_BYTES = 8 * 1024 * 1024
MAX_CHUNKS = 300
MAX_OPEN_CHUNKS = 4
#: The long lists kept from forms, the newest, so none is sent twice.
MOST_LISTINGS = 8
#: The longest question about a page or a form, with room for its envelope in
#: what the host reads.
MOST_ASKED = Limits().max_message - 512
_TOO_LONG = "That is too long to send to the host."
#: Default heartbeat so dropped networks are detected within seconds.
WEBSOCKET_HEARTBEAT = 10.0
#: How many times as long the host is waited for over what takes it long.
_LONG: Final = 8
#: Application-level keep-alive well inside the host's 120s idle timeout.
DEFAULT_KEEPALIVE_SECONDS = 45.0

_HEX16 = re.compile(r"^[0-9a-f]{32}$")
_SERVER_ADAPTER: TypeAdapter[ServerMessage] = TypeAdapter(ServerMessage)

WireOpener = Callable[[str], Awaitable[Wire]]
WaitFn = Callable[[float], Awaitable[None]]


class SeatClientError(Exception):
    """Base error for player-side Remote seat failures."""


class UnreadableReply(SeatClientError):
    """The host sent a reply that failed size, shape or protocol checks."""


class HostUnreachableError(SeatClientError):
    """The host could not be reached over the network."""

    def __init__(self, message: str, *, after_send: bool = False) -> None:
        super().__init__(message)
        self.after_send = after_send


class HostSilentError(HostUnreachableError):
    """It didn't answer in time, over a connection that still stands."""


class HostKeyMismatchError(SeatClientError):
    """The host reached at this address has a different public key pin."""


class SeatEndedError(SeatClientError):
    """This computer's seat has ended (revoked, rejected, lapsed or missing)."""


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
    address: str = ""

    def __post_init__(self) -> None:
        if not self.credential.strip():
            raise ValueError("Device credential must not be empty.")
        check_plain_id(self.seat_id, "seat_id")
        if self.address:
            normalize_host_url(self.address)


def _encode_stored(cred: StoredCredential) -> str:
    data: dict[str, str] = {"credential": cred.credential, "seat_id": cred.seat_id}
    if cred.address:
        data["address"] = cred.address
    return json.dumps(data, separators=(",", ":"))


def _decode_stored(raw: str | None) -> StoredCredential | None:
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
    addr = obj.get("address", "")
    if (
        not isinstance(cred, str)
        or not isinstance(seat_id, str)
        or not isinstance(addr, str)
    ):
        return None
    try:
        return StoredCredential(credential=cred, seat_id=seat_id, address=addr)
    except ValueError:
        return None


_PLAYER_NO_KEYCHAIN = (
    "This computer has no OS keychain available to keep your Device "
    "credential in, so it cannot join or sign in to a hosted saga. Install "
    "or unlock Credential Manager (Windows), Keychain (macOS), or a Secret "
    "Service such as GNOME Keyring (Linux), and try again."
)


class DeviceVault:
    """Player Device credentials kept only in the OS keychain, keyed per
    `(host_pin, saga_id)` so one storyguide hosting multiple sagas never
    collides and v6 entries stay apart from 5.x.

    Waiting requests are stored under `PENDING_PREFIX` and promoted to
    `KEY_PREFIX` only on approval, so redeeming a fresh Invite never destroys
    an existing working seat until approved."""

    KEY_PREFIX = "v6-credential:"
    PENDING_PREFIX = "v6-pending:"
    _PROBE = "v6-probe"

    def __init__(self, store: KeyStore | None = None) -> None:
        self._store: KeyStore = store if store is not None else KeychainStore()

    @classmethod
    def entry_name(cls, pin: str, saga_id: str) -> str:
        return (
            f"{cls.KEY_PREFIX}{normalise_pin(pin)}:{check_plain_id(saga_id, 'saga_id')}"
        )

    @classmethod
    def pending_name(cls, pin: str, saga_id: str) -> str:
        return f"{cls.PENDING_PREFIX}{normalise_pin(pin)}:{check_plain_id(saga_id, 'saga_id')}"

    def _get(self, name: str) -> str | None:
        try:
            return self._store.get(name)
        except NoKeychainError as exc:
            raise NoKeychainError(_PLAYER_NO_KEYCHAIN) from exc

    def _set(self, name: str, value: str) -> None:
        try:
            self._store.set(name, value)
        except NoKeychainError as exc:
            raise NoKeychainError(_PLAYER_NO_KEYCHAIN) from exc

    def _delete(self, name: str) -> None:
        try:
            self._store.delete(name)
        except NoKeychainError as exc:
            raise NoKeychainError(_PLAYER_NO_KEYCHAIN) from exc

    def ensure_available(self) -> None:
        """Raise `NoKeychainError` now if this computer has no OS keychain."""
        self._get(self._PROBE)

    def save(self, pin: str, saga_id: str, credential: StoredCredential) -> None:
        self._set(self.entry_name(pin, saga_id), _encode_stored(credential))

    def load(self, pin: str, saga_id: str) -> StoredCredential | None:
        return _decode_stored(self._get(self.entry_name(pin, saga_id)))

    def save_pending(
        self, pin: str, saga_id: str, credential: StoredCredential
    ) -> None:
        self._set(self.pending_name(pin, saga_id), _encode_stored(credential))

    def load_pending(self, pin: str, saga_id: str) -> StoredCredential | None:
        return _decode_stored(self._get(self.pending_name(pin, saga_id)))

    def promote_pending(
        self,
        pin: str,
        saga_id: str,
        expected_credential: str,
        *,
        address: str | None = None,
    ) -> StoredCredential | None:
        """Promote a matching pending credential to active and clear pending."""
        pending = self.load_pending(pin, saga_id)
        if pending is None or not secrets.compare_digest(
            pending.credential, expected_credential
        ):
            return None
        promoted = StoredCredential(
            credential=pending.credential,
            seat_id=pending.seat_id,
            address=address if address is not None else pending.address,
        )
        self.save(pin, saga_id, promoted)
        self._delete(self.pending_name(pin, saga_id))
        return promoted

    def forget_pending_if_matches(
        self, pin: str, saga_id: str, expected_credential: str
    ) -> None:
        """Delete the pending credential only if it still matches what was polled."""
        pending = self.load_pending(pin, saga_id)
        if pending is not None and secrets.compare_digest(
            pending.credential, expected_credential
        ):
            self._delete(self.pending_name(pin, saga_id))

    def has_active(self, pin: str, saga_id: str) -> bool:
        return self.load(pin, saga_id) is not None

    def has_pending(self, pin: str, saga_id: str) -> bool:
        return self.load_pending(pin, saga_id) is not None

    def has_any(self, pin: str, saga_id: str) -> bool:
        return self.has_active(pin, saga_id) or self.has_pending(pin, saga_id)

    def forget(self, pin: str, saga_id: str) -> None:
        self._delete(self.entry_name(pin, saga_id))
        self._delete(self.pending_name(pin, saga_id))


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

    date: SagaDate
    #: None if this seat isn't told who asked for the change.
    actor: str | None
    words: str


@dataclass(frozen=True, slots=True)
class RemoteView:
    """Validated snapshot of the saga as this seat may read it."""

    change_counter: int
    info: SagaInfo
    #: By kind, one entry for every kind the store knows. A kind's records keep
    #: the order the host sent them in.
    records: Mapping[type[Record], tuple[Record, ...]]
    versions: Mapping[str, int]
    pictures: frozenset[str]
    diary: tuple[RemoteDiaryEntry, ...]

    def records_of[R: Record](self, kind: type[R]) -> tuple[R, ...]:
        """The records of `kind` this seat may read; empty if there are none."""
        return cast("tuple[R, ...]", self.records[kind_of(kind).record])


def _as_strict_int(value: object, name: str) -> int:
    if not is_whole_number(value):
        raise UnreadableReply(f"Host view has invalid {name}.")
    return value


def _parse_records(
    raw_records: object,
) -> tuple[dict[type[Record], tuple[Record, ...]], dict[str, int]]:
    if not isinstance(raw_records, list):
        raise UnreadableReply("Host view records must be a list.")
    records: dict[type[Record], list[Record]] = {
        kind.record: [] for kind in BY_NAME.values()
    }
    versions: dict[str, int] = {}
    for entry in cast("list[object]", raw_records):
        if not isinstance(entry, dict):
            raise UnreadableReply("Host view record entry must be an object.")
        item = cast("dict[str, object]", entry)
        kind_name = item.get("kind")
        if not isinstance(kind_name, str) or kind_name not in BY_NAME:
            raise UnreadableReply("Host view named an unknown record kind.")
        kind = BY_NAME[kind_name]
        version = _as_strict_int(item.get("version"), "record version")
        if version < 1:
            raise UnreadableReply("Host view record version must be positive.")
        fields = item.get("fields")
        if not isinstance(fields, dict):
            raise UnreadableReply("Host view record fields must be an object.")
        field_map = cast("dict[str, Any]", fields)
        try:
            record = validate(kind, field_map, found_in="host view")
            check_plain_id(record.id, "id")
        except (InvalidRecord, ValueError) as exc:
            raise UnreadableReply(str(exc)) from exc
        if record.id in versions:
            raise UnreadableReply("Host view listed a record id twice.")
        versions[record.id] = version
        records[kind.record].append(record)
    return {kind: tuple(found) for kind, found in records.items()}, versions


def _parse_diary(raw_diary: object) -> tuple[RemoteDiaryEntry, ...]:
    if not isinstance(raw_diary, list):
        raise UnreadableReply("Host view diary must be a list.")
    entries: list[RemoteDiaryEntry] = []
    for entry in cast("list[object]", raw_diary):
        if not isinstance(entry, dict):
            raise UnreadableReply("Host view diary entry must be an object.")
        item = cast("dict[str, object]", entry)
        # A withheld name is sent as null, never left out.
        actor, words = item.get("actor", ...), item.get("words")
        if not isinstance(actor, str | None) or not isinstance(words, str):
            raise UnreadableReply("Host view diary entry is malformed.")
        try:
            date = parse_date(item.get("date"))
        except InvalidRecord as exc:
            raise UnreadableReply("Host view diary entry has no such date.") from exc
        entries.append(RemoteDiaryEntry(date=date, actor=actor, words=words))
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
    records, versions = _parse_records(obj.get("records"))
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
        records=records,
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


async def _close_wire(wire: Wire | None) -> None:
    if wire is None:
        return
    aclose = getattr(wire, "aclose", None)
    if callable(aclose):
        try:
            await cast("Awaitable[None]", aclose())
        except aiohttp.ClientError, OSError, ChannelError:
            pass


async def _close_channel_pair(channel: SecureChannel | None, wire: Wire | None) -> None:
    if channel is not None:
        try:
            await channel.close()
        except ChannelError:
            pass
    await _close_wire(wire)


async def _open_websocket(url: str) -> Wire:
    session = aiohttp.ClientSession()
    try:
        ws = await session.ws_connect(
            url,
            max_msg_size=MAX_FRAME,
            heartbeat=WEBSOCKET_HEARTBEAT,
        )
    except BaseException:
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
    if not _HEX16.fullmatch(msg.salt) or not _HEX16.fullmatch(msg.nonce):
        raise UnreadableReply("Host sent an invalid sign-in challenge.")
    return msg.salt, msg.nonce


def _check_computer_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned or len(cleaned) > 60 or not cleaned.isprintable():
        raise InviteRefusedError("Give this computer a short plain-text name.")
    return cleaned


def _validated_url(address: str) -> str:
    try:
        return normalize_host_url(address)
    except ValueError as exc:
        raise RefusalError("malformed", str(exc)) from exc


def new_request_id() -> str:
    """What a message is answered by, and a roll it made is read back by."""
    return f"req-{secrets.token_hex(8)}"


@dataclass(slots=True)
class _SendAttempt:
    """Tracks whether an outgoing frame was handed to the channel."""

    sent: bool = False


def _parse_join_status(
    reply: ServerMessage,
    expected_seat_id: str,
    *,
    saga_id: str = "",
    pin: str = "",
    address: str = "",
    require_waiting: bool = False,
) -> JoinPollResult:
    """Validate a host `JoinStatusMsg` uniformly across redeem, poll and
    sign-in checks, requiring three non-empty verification words while waiting."""
    if isinstance(reply, ErrorServerMsg):
        raise _error_from_server(reply)
    if not isinstance(reply, JoinStatusMsg):
        raise UnreadableReply("Host sent an unexpected join status reply.")
    if require_waiting and reply.status != "waiting":
        raise UnreadableReply("Host sent an unexpected reply to the Invite.")
    if reply.status in ("waiting", "approved"):
        if reply.seat_id != expected_seat_id:
            raise UnreadableReply("Host answered for a different seat than asked for.")
    elif reply.seat_id is not None and reply.seat_id != expected_seat_id:
        raise UnreadableReply("Host answered for a different seat than asked for.")
    if reply.status == "waiting":
        if (
            not reply.words
            or len(reply.words) != 3
            or not all(word.strip() for word in reply.words)
        ):
            raise UnreadableReply(
                "Host sent a waiting status without three non-empty words (field: words)."
            )
        words = tuple(reply.words)
    else:
        words = ()
    return JoinPollResult(
        status=reply.status,
        seat_id=reply.seat_id,
        words=words,
        saga_id=saga_id,
        pin=pin,
        address=address,
    )


class SeatClient:
    """Player-side Remote seat client on a dedicated asyncio thread.

    Pre-sign-in one-shot exchanges (`request_reset`, `change_passcode_with_sign_in`)
    each open and close their own pinned TLS channel. Waiting polls share one
    dedicated pre-auth channel so approval polling never exhausts the host's
    per-minute connection limit, and never share the signed-in session channel.
    Once signed in, the background reader maintains application-level
    keep-alives and auto-reconnects with capped exponential back-off on lost
    connections alone.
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
        keepalive_interval: float = DEFAULT_KEEPALIVE_SECONDS,
        protocol_version: int = PROTOCOL_VERSION,
        wait: WaitFn = asyncio.sleep,
    ) -> None:
        self._vault = vault if vault is not None else DeviceVault()
        self._opener: WireOpener = opener if opener is not None else _open_websocket
        self._callbacks = callbacks if callbacks is not None else ClientCallbacks()
        self._timeout = timeout
        self._backoff_base = backoff_base
        self._backoff_max = backoff_max
        self._keepalive_interval = keepalive_interval
        self._protocol_version = protocol_version
        self._wait: WaitFn = wait

        # Cross-thread session snapshot guarded by `_state_lock`.
        self._state_lock = threading.Lock()
        self._generation = 0
        self._signed_in = False
        self._view: RemoteView | None = None
        self._role: Role | None = None
        self._seat_id: str | None = None
        self._saga_id: str | None = None
        self._pin: str | None = None
        self._address: str | None = None
        self._derived_key: _DerivedKey | None = None
        self._closed = False

        # Event-loop-only state (accessed only on `_loop`; never from caller threads).
        self._channel: SecureChannel | None = None
        self._wire: Wire | None = None
        self._assembler = ChunkAssembler()
        self._poll_channel: SecureChannel | None = None
        self._poll_wire: Wire | None = None
        self._poll_target: tuple[str, str] | None = None
        self._poll_assembler = ChunkAssembler()
        self._send_lock: asyncio.Lock | None = None
        self._pending: dict[str, asyncio.Future[ServerMessage]] = {}
        self._sending_portrait = asyncio.Lock()
        self._keepalive_ids: set[str] = set()
        self._timed_out: deque[str] = deque(maxlen=64)
        self._listings: OrderedDict[str, object] = OrderedDict()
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

    def has_active(self, pin: str, saga_id: str) -> bool:
        return self._vault.has_active(pin, saga_id)

    def has_pending(self, pin: str, saga_id: str) -> bool:
        return self._vault.has_pending(pin, saga_id)

    def close_waiting_channel(self) -> None:
        """Close any open pre-auth waiting channel (for example when the player
        cancels or closes the join wizard)."""
        if not self._closed and self._loop.is_running():
            try:
                asyncio.run_coroutine_threadsafe(
                    self._close_poll_channel(), self._loop
                ).result(timeout=5)
            except TimeoutError, RuntimeError:
                pass

    def redeem(self, invite_token: str, computer_name: str) -> JoinPollResult:
        """Redeem a fresh v6 Invite after generating and storing a pending
        Device credential in the OS keychain. Refuses before spending if no OS
        keychain is available, and leaves any existing approved seat untouched
        until the new request is approved."""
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
        previous_pending = self._vault.load_pending(invite.pin, invite.saga_id)
        credential = StoredCredential(
            credential=secrets.token_urlsafe(32),
            seat_id=invite.seat_id,
            address=invite.address,
        )
        self._vault.save_pending(invite.pin, invite.saga_id, credential)
        attempt = _SendAttempt()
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
                    attempt,
                )
            )
        except BaseException as exc:
            # Roll back only if nothing was sent or the host explicitly refused;
            # on a post-send drop keep the pending credential so a follow-up
            # status poll can settle whether the host committed the request.
            explicit_refusal = isinstance(
                exc, (RefusalError, SeatEndedError, HostKeyMismatchError)
            )
            if not attempt.sent or explicit_refusal:
                if previous_pending is None:
                    self._vault.forget_pending_if_matches(
                        invite.pin, invite.saga_id, credential.credential
                    )
                else:
                    self._vault.save_pending(
                        invite.pin, invite.saga_id, previous_pending
                    )
            elif isinstance(exc, HostUnreachableError):
                raise HostUnreachableError(str(exc), after_send=True) from exc
            raise

    def poll_join_status(self, address: str, pin: str, saga_id: str) -> JoinPollResult:
        """Ask the host how this computer's redeemed Invite stands."""
        clean_pin = normalise_pin(pin)
        clean_saga = check_plain_id(saga_id, "saga_id")
        _validated_url(address)
        pending = self._vault.load_pending(clean_pin, clean_saga)
        active = self._vault.load(clean_pin, clean_saga)
        stored = pending if pending is not None else active
        if stored is None:
            return JoinPollResult(
                status="lapsed", saga_id=clean_saga, pin=clean_pin, address=address
            )
        result = self._submit(
            self._poll_status_async(
                address, clean_pin, clean_saga, stored, reuse_waiting=True
            )
        )
        if result.status == "approved" and pending is not None:
            self._vault.promote_pending(
                clean_pin, clean_saga, pending.credential, address=address
            )
        elif result.status in ("rejected", "lapsed") and pending is not None:
            self._vault.forget_pending_if_matches(
                clean_pin, clean_saga, pending.credential
            )
        return result

    def _run_with_address_fallback[T](
        self,
        primary: str,
        fallback: str,
        action: Callable[[str], T],
    ) -> tuple[T, str]:
        """Run `action(primary)`; if `primary` fails with unreachable or key
        mismatch and `fallback` is a distinct saved address, try `fallback`,
        re-raising the original error if `fallback` also fails."""
        try:
            return action(primary), primary
        except (HostUnreachableError, HostKeyMismatchError) as primary_err:
            if not fallback or fallback == primary:
                raise
            try:
                return action(fallback), fallback
            except HostUnreachableError, HostKeyMismatchError:
                raise primary_err from None

    def _remember_working_address(
        self, pin: str, saga_id: str, stored: StoredCredential, working: str
    ) -> None:
        if stored.address != working:
            try:
                self._vault.save(
                    pin,
                    saga_id,
                    StoredCredential(
                        credential=stored.credential,
                        seat_id=stored.seat_id,
                        address=working,
                    ),
                )
            except NoKeychainError:
                log.warning("Could not update saved seat address in OS keychain.")

    def sign_in(self, address: str, pin: str, saga_id: str, passcode: str) -> SignedIn:
        """Sign in with `passcode`, keeping only the derived scrypt key in
        memory for auto-reconnection, and start receiving live view updates."""
        clean_pin = normalise_pin(pin)
        clean_saga = check_plain_id(saga_id, "saga_id")
        _validated_url(address)
        stored, waiting_words, primary, fallback = self._resolve_credential_for_sign_in(
            address, clean_pin, clean_saga
        )
        try:
            signed, used_addr = self._run_with_address_fallback(
                primary,
                fallback,
                lambda addr: self._submit(
                    self._sign_in_async(addr, clean_pin, clean_saga, stored, passcode)
                ),
            )
        except SeatEndedError, HostUnreachableError:
            if waiting_words is not None:
                raise StillWaitingError(waiting_words) from None
            raise
        self._remember_working_address(clean_pin, clean_saga, stored, used_addr)
        return signed

    def _resolve_credential_for_sign_in(
        self, address: str, pin: str, saga_id: str
    ) -> tuple[StoredCredential, tuple[str, ...] | None, str, str]:
        """Return `(credential, waiting_words, primary_address, fallback_address)`.
        Tries the caller-supplied `address` first (so a pasted replacement
        address is never overridden), falling back to a pending or active
        credential's saved Invite address when `address` is stale."""
        active = self._vault.load(pin, saga_id)
        pending = self._vault.load_pending(pin, saga_id)
        if pending is not None:
            try:
                status, poll_addr = self._run_with_address_fallback(
                    address,
                    pending.address,
                    lambda addr: self._submit(
                        self._poll_status_async(
                            addr, pin, saga_id, pending, reuse_waiting=False
                        )
                    ),
                )
            except HostUnreachableError, HostKeyMismatchError:
                if active is not None:
                    return active, None, address, active.address
                raise
            if status.status == "approved":
                promoted = self._vault.promote_pending(
                    pin, saga_id, pending.credential, address=poll_addr
                )
                chosen = promoted if promoted is not None else pending
                return chosen, None, poll_addr, ""
            if status.status == "waiting":
                if active is not None:
                    return active, status.words, address, active.address
                raise StillWaitingError(status.words)
            self._vault.forget_pending_if_matches(pin, saga_id, pending.credential)
        if active is not None:
            return active, None, address, active.address
        raise SeatEndedError(
            "This computer has no saved seat for that saga. "
            "Ask your storyguide for a new invite."
        )

    def request_reset(self, address: str, pin: str, saga_id: str) -> None:
        """Tell the host that this player has forgotten their passcode."""
        clean_pin = normalise_pin(pin)
        clean_saga = check_plain_id(saga_id, "saga_id")
        _validated_url(address)
        stored, waiting_words, primary, fallback = self._resolve_credential_for_sign_in(
            address, clean_pin, clean_saga
        )
        try:
            _, used_addr = self._run_with_address_fallback(
                primary,
                fallback,
                lambda addr: self._submit(
                    self._request_reset_async(addr, clean_pin, clean_saga, stored)
                ),
            )
        except SeatEndedError, HostUnreachableError:
            if waiting_words is not None:
                raise StillWaitingError(waiting_words) from None
            raise
        self._remember_working_address(clean_pin, clean_saga, stored, used_addr)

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
        _validated_url(address)
        stored, waiting_words, primary, fallback = self._resolve_credential_for_sign_in(
            address, clean_pin, clean_saga
        )
        try:
            _, used_addr = self._run_with_address_fallback(
                primary,
                fallback,
                lambda addr: self._submit(
                    self._change_passcode_offline_async(
                        addr,
                        clean_pin,
                        clean_saga,
                        stored,
                        old_passcode,
                        new_hashed,
                    )
                ),
            )
        except SeatEndedError, HostUnreachableError:
            if waiting_words is not None:
                raise StillWaitingError(waiting_words) from None
            raise
        self._remember_working_address(clean_pin, clean_saga, stored, used_addr)

    def close(self) -> None:
        """Stop auto-reconnect, close the connection, and wipe the derived key."""
        with self._state_lock:
            if self._closed:
                return
            self._closed = True
            self._generation += 1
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
        await self._close_session_channel()
        await self._close_poll_channel()
        self._clear_session_state()

    async def _close_session_channel(self) -> None:
        channel, self._channel = self._channel, None
        wire, self._wire = self._wire, None
        self._assembler.clear()
        self._keepalive_ids.clear()
        await _close_channel_pair(channel, wire)

    async def _close_poll_channel(self) -> None:
        channel, self._poll_channel = self._poll_channel, None
        wire, self._poll_wire = self._poll_wire, None
        self._poll_target = None
        self._poll_assembler.clear()
        await _close_channel_pair(channel, wire)

    async def _open_channel(self, address: str, pin: str) -> tuple[SecureChannel, Wire]:
        url = _validated_url(address)
        wire: Wire | None = None
        try:
            async with asyncio.timeout(self._timeout):
                wire = await self._opener(url)
                channel = await SecureChannel.connect(wire, pin)
                return channel, wire
        except HostKeyMismatch as exc:
            await _close_wire(wire)
            raise HostKeyMismatchError(str(exc)) from exc
        except (
            ChannelError,
            ConnectionError,
            TimeoutError,
            OSError,
            aiohttp.ClientError,
        ) as exc:
            await _close_wire(wire)
            raise HostUnreachableError(
                "The host can't be reached. Check the storyguide is hosting, "
                "and try again."
            ) from exc
        except BaseException:
            await _close_wire(wire)
            raise

    async def _send_on(
        self,
        channel: SecureChannel,
        payload: dict[str, Any],
        *,
        use_lock: bool = False,
        attempt: _SendAttempt | None = None,
    ) -> None:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        try:
            if use_lock:
                assert self._send_lock is not None
                async with self._send_lock:
                    if attempt is not None:
                        attempt.sent = True
                    async with asyncio.timeout(self._timeout):
                        await channel.send(encoded)
            else:
                if attempt is not None:
                    attempt.sent = True
                async with asyncio.timeout(self._timeout):
                    await channel.send(encoded)
        except (ChannelError, ConnectionError, TimeoutError, OSError) as exc:
            raise HostUnreachableError("The connection to the host was lost.") from exc

    async def _decode_frame(
        self, raw: bytes, assembler: ChunkAssembler
    ) -> ServerMessage | None:
        msg = decode_server_message(raw)
        if not isinstance(msg, ChunkMsg):
            return msg
        assembled = assembler.feed(msg)
        if assembled is None:
            return None
        inner = decode_server_message(assembled)
        if isinstance(inner, ChunkMsg):
            raise UnreadableReply("Host sent nested chunked replies.")
        return inner

    async def _recv_on(
        self,
        channel: SecureChannel,
        assembler: ChunkAssembler,
        *,
        timeout: float | None = None,
    ) -> ServerMessage:
        while True:
            try:
                if timeout is None:
                    raw = await channel.receive()
                else:
                    async with asyncio.timeout(timeout):
                        raw = await channel.receive()
            except ChannelClosed as exc:
                raise HostUnreachableError(
                    "The connection to the host was lost."
                ) from exc
            except ChannelError as exc:
                raise UnreadableReply(str(exc)) from exc
            except (ConnectionError, TimeoutError, OSError) as exc:
                raise HostUnreachableError(
                    "The connection to the host was lost."
                ) from exc
            decoded = await self._decode_frame(raw, assembler)
            if decoded is not None:
                return decoded

    async def _exchange_once(
        self,
        address: str,
        pin: str,
        payload: dict[str, Any],
        *,
        attempt: _SendAttempt | None = None,
    ) -> ServerMessage:
        """Open a fresh pinned TLS channel, send one pre-auth message, read its
        reply, and always close the channel."""
        channel, wire = await self._open_channel(address, pin)
        assembler = ChunkAssembler()
        try:
            await self._send_on(channel, payload, attempt=attempt)
            return await self._recv_on(channel, assembler, timeout=self._timeout)
        finally:
            await _close_channel_pair(channel, wire)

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
        attempt: _SendAttempt,
    ) -> JoinPollResult:
        await self._close_poll_channel()
        url = _validated_url(address)
        channel, wire = await self._open_channel(address, pin)
        assembler = ChunkAssembler()
        keep_open = False
        try:
            await self._send_on(
                channel,
                {
                    "type": "redeem_invite",
                    "protocol": self._protocol_version,
                    "invite": invite_token,
                    "credential_hash": credential_hash,
                    "computer": computer,
                },
                attempt=attempt,
            )
            reply = await self._recv_on(channel, assembler, timeout=self._timeout)
            result = _parse_join_status(
                reply,
                seat_id,
                saga_id=saga_id,
                pin=pin,
                address=address,
                require_waiting=True,
            )
            self._poll_channel = channel
            self._poll_wire = wire
            self._poll_target = (url, pin)
            self._poll_assembler = assembler
            keep_open = True
            return result
        finally:
            if not keep_open:
                await _close_channel_pair(channel, wire)

    async def _poll_status_async(
        self,
        address: str,
        pin: str,
        saga_id: str,
        stored: StoredCredential,
        *,
        reuse_waiting: bool,
    ) -> JoinPollResult:
        payload = {
            "type": "get_join_status",
            "protocol": self._protocol_version,
            "saga_id": saga_id,
            "credential": stored.credential,
        }
        if not reuse_waiting:
            reply = await self._exchange_once(address, pin, payload)
            return _parse_join_status(
                reply, stored.seat_id, saga_id=saga_id, pin=pin, address=address
            )
        url = _validated_url(address)
        if self._poll_channel is not None and self._poll_target == (url, pin):
            try:
                await self._send_on(self._poll_channel, payload)
                reply = await self._recv_on(
                    self._poll_channel, self._poll_assembler, timeout=self._timeout
                )
            except HostUnreachableError:
                await self._close_poll_channel()
            except BaseException:
                await self._close_poll_channel()
                raise
            else:
                try:
                    result = _parse_join_status(
                        reply,
                        stored.seat_id,
                        saga_id=saga_id,
                        pin=pin,
                        address=address,
                    )
                except BaseException:
                    await self._close_poll_channel()
                    raise
                if result.status != "waiting":
                    await self._close_poll_channel()
                return result
        await self._close_poll_channel()
        channel, wire = await self._open_channel(address, pin)
        assembler = ChunkAssembler()
        keep_open = False
        try:
            await self._send_on(channel, payload)
            reply = await self._recv_on(channel, assembler, timeout=self._timeout)
            result = _parse_join_status(
                reply, stored.seat_id, saga_id=saga_id, pin=pin, address=address
            )
            if result.status == "waiting":
                self._poll_channel = channel
                self._poll_wire = wire
                self._poll_target = (url, pin)
                self._poll_assembler = assembler
                keep_open = True
            return result
        finally:
            if not keep_open:
                await _close_channel_pair(channel, wire)

    async def _authenticate_on_fresh_channel(
        self,
        address: str,
        pin: str,
        saga_id: str,
        stored: StoredCredential,
        *,
        passcode: str | None = None,
        derived: _DerivedKey | None = None,
    ) -> tuple[SecureChannel, Wire, WelcomeMsg, RemoteView, _DerivedKey]:
        channel, wire = await self._open_channel(address, pin)
        assembler = ChunkAssembler()
        try:
            welcome, view, key = await self._run_auth_handshake(
                channel,
                assembler,
                pin,
                saga_id,
                stored,
                passcode=passcode,
                derived=derived,
            )
            return channel, wire, welcome, view, key
        except BaseException:
            await _close_channel_pair(channel, wire)
            raise

    async def _run_auth_handshake(
        self,
        channel: SecureChannel,
        assembler: ChunkAssembler,
        pin: str,
        saga_id: str,
        stored: StoredCredential,
        *,
        passcode: str | None,
        derived: _DerivedKey | None,
    ) -> tuple[WelcomeMsg, RemoteView, _DerivedKey]:
        first = await self._send_hello(channel, assembler, saga_id, stored)
        if isinstance(first, ErrorServerMsg) and first.code == "unauthenticated":
            status = await self._check_join_status_on(
                channel, assembler, saga_id, stored
            )
            if status.status == "approved":
                # Approval landed between hello and status: retry hello once.
                first = await self._send_hello(channel, assembler, saga_id, stored)
            elif status.status == "waiting":
                raise StillWaitingError(status.words)
            else:
                raise SeatEndedError(first.message)
        if isinstance(first, ErrorServerMsg):
            if first.code == "unauthenticated":
                raise SeatEndedError(first.message)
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
        await self._send_on(channel, {"type": "prove", "proof": proof})
        second = await self._recv_on(channel, assembler, timeout=self._timeout)
        if isinstance(second, ErrorServerMsg):
            raise _error_from_server(second)
        if not isinstance(second, WelcomeMsg):
            raise UnreadableReply("Host did not send a welcome message.")
        if second.seat_id != stored.seat_id:
            raise UnreadableReply("Host welcomed a different seat than asked for.")
        view = parse_remote_view(second.view)
        return second, view, key

    async def _send_hello(
        self,
        channel: SecureChannel,
        assembler: ChunkAssembler,
        saga_id: str,
        stored: StoredCredential,
    ) -> ServerMessage:
        await self._send_on(
            channel,
            {
                "type": "hello",
                "protocol": self._protocol_version,
                "saga_id": saga_id,
                "seat_id": stored.seat_id,
                "credential": stored.credential,
            },
        )
        return await self._recv_on(channel, assembler, timeout=self._timeout)

    async def _check_join_status_on(
        self,
        channel: SecureChannel,
        assembler: ChunkAssembler,
        saga_id: str,
        stored: StoredCredential,
    ) -> JoinPollResult:
        """Check join status on the open channel after an `unauthenticated`
        reply, letting `HostUnreachableError` propagate so reconnect retries."""
        await self._send_on(
            channel,
            {
                "type": "get_join_status",
                "protocol": self._protocol_version,
                "saga_id": saga_id,
                "credential": stored.credential,
            },
        )
        reply = await self._recv_on(channel, assembler, timeout=self._timeout)
        return _parse_join_status(reply, stored.seat_id)

    async def _sign_in_async(
        self,
        address: str,
        pin: str,
        saga_id: str,
        stored: StoredCredential,
        passcode: str,
    ) -> SignedIn:
        # Stop any prior session and clear its key/view before attempting a new sign-in.
        if self._reader_task is not None:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
            self._reader_task = None
        await self._close_session_channel()
        gen = self._clear_session_state()

        channel, wire, welcome, view, key = await self._authenticate_on_fresh_channel(
            address, pin, saga_id, stored, passcode=passcode
        )
        with self._state_lock:
            if self._closed or self._generation != gen:
                stale = True
            else:
                stale = False
                self._signed_in = True
                self._view = view
                self._role = welcome.role
                self._seat_id = welcome.seat_id
                self._saga_id = saga_id
                self._pin = pin
                self._address = address
                self._derived_key = key
        if stale:
            await _close_channel_pair(channel, wire)
            raise SeatClientError("The seat client was closed during sign-in.")
        self._channel = channel
        self._wire = wire
        self._assembler.clear()
        self._reader_task = self._loop.create_task(self._reader_loop(gen))
        return SignedIn(seat_id=welcome.seat_id, role=welcome.role, view=view)

    async def _request_reset_async(
        self, address: str, pin: str, saga_id: str, stored: StoredCredential
    ) -> None:
        reply = await self._exchange_once(
            address,
            pin,
            {
                "type": "request_reset",
                "protocol": self._protocol_version,
                "saga_id": saga_id,
                "seat_id": stored.seat_id,
                "credential": stored.credential,
            },
        )
        if isinstance(reply, ErrorServerMsg):
            if reply.code == "unauthenticated":
                raise SeatEndedError(reply.message)
            raise _error_from_server(reply)
        if not isinstance(reply, ResetRequestedMsg):
            raise UnreadableReply("Host sent an unexpected reply to reset request.")

    async def _send_signed_in_request(
        self,
        payload: dict[str, Any],
        expected_gen: int,
        req_id: str = "",
        patience: float | None = None,
    ) -> ServerMessage:
        """The reply, waited for as long as any other if `patience` isn't given."""
        with self._state_lock:
            live = self._signed_in and self._generation == expected_gen
        channel = self._channel
        if channel is None or not live:
            raise HostUnreachableError("Not connected to the host.")
        req_id = req_id or new_request_id()
        full_payload = {**payload, "request_id": req_id}
        waiter: asyncio.Future[ServerMessage] = self._loop.create_future()
        self._pending[req_id] = waiter
        attempt = _SendAttempt()
        try:
            await self._send_on(channel, full_payload, use_lock=True, attempt=attempt)
            async with asyncio.timeout(patience or self._timeout):
                return await waiter
        except TimeoutError as exc:
            self._timed_out.append(req_id)
            raise HostSilentError(
                "The host did not answer in time.", after_send=True
            ) from exc
        except HostUnreachableError as exc:
            raise HostUnreachableError(str(exc), after_send=attempt.sent) from exc
        finally:
            self._pending.pop(req_id, None)

    # -- Pages and forms the host builds ---------------------------------------

    def ask_page(
        self, asking: Asking, request_id: str, *, takes_long: bool = False
    ) -> Future[Answering]:
        """The host's answer about a page or a form, as it comes, given longer
        if it `takes_long`. If the connection is lost, HostUnreachableError says
        whether it was sent."""
        patience = self._timeout * (_LONG if takes_long else 1)
        return self._start(self._ask_page_async(asking, request_id, patience))

    def fetch_picture(self, name: str) -> Future[bytes]:
        """A Picture the seat's pages name. SeatClientError if it can't be had."""
        return self._start(self._fetch_picture_async(name))

    def send_portrait(
        self, character_id: str, version: int, picture: bytes | None
    ) -> Future[Made | TurnedDown]:
        """Have the host keep `picture` as the portrait of a character as they
        were at `version`, or keep them without one. If the connection is lost,
        HostUnreachableError says whether the last of it was sent, before which
        the host keeps nothing."""
        return self._start(
            self._send_portrait_async(character_id, version, picture or b"")
        )

    def _start[T](self, coro: Coroutine[object, object, T]) -> Future[T]:
        if self._closed or not self._loop.is_running():
            coro.close()
            failed: Future[T] = Future()
            failed.set_exception(HostUnreachableError("The seat client is closed."))
            return failed
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    async def _ask_page_async(
        self, asking: Asking, request_id: str, patience: float
    ) -> Answering:
        held = dict(self._listings)
        if isinstance(asking, AskForm):
            asking = replace(asking, held=tuple(held))
        try:
            ask = write_asking(asking)
        except CodecError as exc:
            return TurnedDown(reason="invalid", words=str(exc), again=True)
        if len(json.dumps(ask, ensure_ascii=False).encode()) > MOST_ASKED:
            return TurnedDown(reason="invalid", words=_TOO_LONG, again=True)
        reply = await self._ask_signed_in(
            {"type": "page", "ask": ask}, request_id, patience
        )
        if isinstance(reply, ErrorServerMsg):
            return TurnedDown(reason="invalid", words=reply.message, again=True)
        try:
            if not isinstance(reply, PageAnswerMsg):
                raise CodecError("Host sent something else for a page.")
            answer = read_answer(reply.answer, reply.listings, held)
        except CodecError as exc:
            error = UnreadableReply(str(exc))
            await self._stop_with_error(error)
            raise error from exc
        self._listings.update(reply.listings)
        while len(self._listings) > MOST_LISTINGS:
            self._listings.popitem(last=False)
        return answer

    async def _fetch_picture_async(self, name: str) -> bytes:
        ask = {"type": "get_picture", "name": name}
        reply = await self._ask_signed_in(ask, new_request_id())
        if isinstance(reply, PictureMsg) and reply.name == name:
            with contextlib.suppress(binascii.Error):
                return base64.b64decode(reply.data_b64, validate=True)
        raise SeatClientError("Picture not available.")

    async def _send_portrait_async(
        self, character_id: str, version: int, picture: bytes
    ) -> Made | TurnedDown:
        """One at a time, as the host holds only one. One whose turn comes on
        another connection isn't sent."""
        channel = self._channel
        async with self._sending_portrait:
            return await self._send_pieces(channel, character_id, version, picture)

    async def _send_pieces(
        self,
        channel: SecureChannel | None,
        character_id: str,
        version: int,
        picture: bytes,
    ) -> Made | TurnedDown:
        with self._state_lock:
            role = self._role

        def piece(at: int) -> dict[str, object]:
            encoded = base64.b64encode(picture[at : at + PIECE]).decode("ascii")
            return {"piece": encoded, "as_role": role}

        async def ask(payload: dict[str, object], request_id: str) -> ServerMessage:
            if self._channel is not channel:
                raise HostUnreachableError("The connection it began on is gone.")
            return await self._ask_signed_in(payload, request_id)

        async def send(at: int) -> ServerMessage:
            part = {"type": "portrait_part", "upload": name, "at": at, **piece(at)}
            return await ask(part, new_request_id())

        name = new_request_id()
        head: dict[str, object] = {
            "type": "set_portrait",
            "character_id": character_id,
            "read": {character_id: version},
            "size": len(picture),
            **piece(0),
        }
        rest = range(PIECE, len(picture), PIECE)
        if not rest:
            return await self._kept_or_not(await ask(head, name))
        try:
            reply = await ask(head, name)
            if not isinstance(reply, PortraitWantedMsg):
                return await self._kept_or_not(reply)
            for first in range(0, len(rest) - 1, PIECES_AT_ONCE):
                sent = map(send, rest[:-1][first : first + PIECES_AT_ONCE])
                # Each is waited for, so none is left to fail on its own.
                replies = await asyncio.gather(*sent, return_exceptions=True)
                for failed in replies:
                    if isinstance(failed, BaseException):
                        raise failed
                for reply in replies:
                    if not isinstance(reply, PortraitWantedMsg | BaseException):
                        return await self._kept_or_not(reply)
        except HostUnreachableError as exc:
            # Without the last piece, the host keeps nothing.
            raise type(exc)(str(exc)) from exc
        return await self._kept_or_not(await send(rest[-1]))

    async def _kept_or_not(self, reply: ServerMessage) -> Made | TurnedDown:
        match reply:
            case CommandAppliedMsg():
                return Made()
            case CommandRefusedMsg():
                return TurnedDown(reason=reply.reason, words=reply.words)
            case ErrorServerMsg():
                return TurnedDown(reason="invalid", words=reply.message)
            case _:
                pass
        error = UnreadableReply("Host sent something else for a picture.")
        await self._stop_with_error(error)
        raise error

    async def _ask_signed_in(
        self,
        payload: Mapping[str, object],
        request_id: str,
        patience: float | None = None,
    ) -> ServerMessage:
        """The reply to what a seat asks in its role now. One that ends its
        sign-in ends the session."""
        with self._state_lock:
            gen, role = self._generation, self._role
        as_role = {"as_role": role} if payload["type"] == "page" else {}
        reply = await self._send_signed_in_request(
            {**payload, **as_role}, gen, request_id, patience
        )
        if isinstance(reply, ErrorServerMsg):
            error = _error_from_server(reply)
            if isinstance(error, SeatEndedError | SignedOutError):
                await self._stop_with_error(error)
                raise error
        return reply

    async def _run_passcode_change(
        self,
        pin: str,
        old_passcode: str,
        new_hashed: Passcode,
        exchange: Callable[[dict[str, Any]], Awaitable[ServerMessage]],
    ) -> None:
        """Shared challenge/proof/replace sequence for both live and temporary
        passcode changes."""
        start_reply = await exchange({"type": "start_passcode_change"})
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
        finish_reply = await exchange(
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

    async def _change_passcode_async(
        self, old_passcode: str, new_hashed: Passcode
    ) -> None:
        with self._state_lock:
            pin = self._pin
            gen = self._generation
            live = self._signed_in
        if pin is None or not live:
            raise HostUnreachableError("Not connected to the host.")
        try:
            await self._run_passcode_change(
                pin,
                old_passcode,
                new_hashed,
                lambda payload: self._send_signed_in_request(payload, gen),
            )
        except (UnreadableReply, SeatEndedError, SignedOutError) as exc:
            await self._stop_with_error(exc)
            raise
        with self._state_lock:
            if not self._closed and self._generation == gen:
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
        channel, wire, _, _, _ = await self._authenticate_on_fresh_channel(
            address, pin, saga_id, stored, passcode=old_passcode
        )
        assembler = ChunkAssembler()

        async def _exchange(payload: dict[str, Any]) -> ServerMessage:
            req_id = new_request_id()
            await self._send_on(channel, {**payload, "request_id": req_id})
            reply = await self._recv_on(channel, assembler, timeout=self._timeout)
            while isinstance(reply, ViewUpdateMsg):
                reply = await self._recv_on(channel, assembler, timeout=self._timeout)
            if isinstance(reply, ErrorServerMsg):
                return reply
            if getattr(reply, "request_id", None) != req_id:
                raise UnreadableReply("Host replied with a mismatched request id.")
            return reply

        try:
            await self._run_passcode_change(pin, old_passcode, new_hashed, _exchange)
        finally:
            await _close_channel_pair(channel, wire)

    # -- Background reader, keep-alive and auto-reconnect ----------------------

    def _fail_pending(self, error: Exception) -> None:
        pending, self._pending = self._pending, {}
        for waiter in pending.values():
            if not waiter.done():
                waiter.set_exception(error)

    def _clear_session_state(self) -> int:
        self._listings.clear()
        with self._state_lock:
            self._generation += 1
            self._signed_in = False
            self._view = None
            self._role = None
            self._derived_key = None
            return self._generation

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

    async def _send_keepalive(self, channel: SecureChannel) -> None:
        """Send a lightweight `get_view` so the host's idle timeout never
        closes a quiet connection while the player reads a page."""
        req_id = new_request_id()
        self._keepalive_ids.add(req_id)
        await self._send_on(
            channel, {"type": "get_view", "request_id": req_id}, use_lock=True
        )

    async def _reader_loop(self, gen: int) -> None:
        while not self._closed:
            channel = self._channel
            if channel is None:
                return
            try:
                msg = await self._recv_with_keepalive(channel)
            except HostUnreachableError as exc:
                self._fail_pending(exc)
                await self._close_session_channel()
                if self._closed:
                    return
                if not await self._reconnect_loop(gen):
                    return
                continue
            except SeatClientError as exc:
                await self._stop_with_error(exc)
                return
            if not await self._handle_message(msg, gen):
                return

    async def _recv_with_keepalive(self, channel: SecureChannel) -> ServerMessage:
        """Receive the next complete message, sending a keep-alive `get_view`
        when the connection stays quiet without cancelling an in-flight read."""
        recv_task: asyncio.Task[bytes] | None = None
        try:
            while True:
                if recv_task is None:
                    recv_task = self._loop.create_task(channel.receive())
                done, _ = await asyncio.wait(
                    {recv_task}, timeout=self._keepalive_interval
                )
                if not done:
                    await self._send_keepalive(channel)
                    continue
                finished = recv_task
                recv_task = None
                try:
                    raw = finished.result()
                except ChannelClosed as exc:
                    raise HostUnreachableError(
                        "The connection to the host was lost."
                    ) from exc
                except ChannelError as exc:
                    raise UnreadableReply(str(exc)) from exc
                except (ConnectionError, TimeoutError, OSError) as exc:
                    raise HostUnreachableError(
                        "The connection to the host was lost."
                    ) from exc
                decoded = await self._decode_frame(raw, self._assembler)
                if decoded is not None:
                    return decoded
        finally:
            if recv_task is not None:
                if not recv_task.done():
                    recv_task.cancel()
                with contextlib.suppress(
                    asyncio.CancelledError, ChannelError, ConnectionError, OSError
                ):
                    await recv_task

    async def _handle_message(self, msg: ServerMessage, gen: int) -> bool:
        """Process one message on a signed-in channel. Returns False when the
        session has ended and retries must stop."""
        req_id = getattr(msg, "request_id", None)
        if isinstance(req_id, str):
            if req_id in self._pending:
                waiter = self._pending.pop(req_id)
                if not waiter.done():
                    waiter.set_result(msg)
                return True
            if req_id in self._keepalive_ids:
                self._keepalive_ids.discard(req_id)
                if isinstance(msg, ViewMsg):
                    return await self._apply_view(msg.view, None, gen, pushed=False)
                if isinstance(msg, ErrorServerMsg):
                    if msg.code == "unavailable":
                        log.warning(
                            "Keep-alive view check returned unavailable: %s",
                            msg.message,
                        )
                        return True
                    await self._stop_with_error(_error_from_server(msg))
                    return False
                await self._stop_with_error(
                    UnreadableReply("Host sent an unexpected reply to keep-alive.")
                )
                return False
            if req_id in self._timed_out:
                return True
        if isinstance(msg, ViewUpdateMsg):
            return await self._apply_view(msg.view, msg.role, gen, pushed=True)
        if isinstance(msg, ErrorServerMsg):
            await self._stop_with_error(_error_from_server(msg))
            return False
        await self._stop_with_error(UnreadableReply("Host sent an unexpected message."))
        return False

    async def _apply_view(
        self, raw_view: WireSeatView, new_role: Role | None, gen: int, *, pushed: bool
    ) -> bool:
        """Keep a view and tell of it. One `pushed` is told of even if it is the
        same, as the entries the saga is played by may have changed."""
        try:
            view = parse_remote_view(raw_view)
        except UnreadableReply as exc:
            await self._stop_with_error(exc)
            return False
        missing_role = False
        stale = False
        changed = False
        role: Role | None = None
        with self._state_lock:
            if self._closed or self._generation != gen:
                stale = True
            else:
                role = new_role if new_role is not None else self._role
                if role is None:
                    missing_role = True
                else:
                    changed = self._view != view or self._role != role
                    self._view = view
                    self._role = role
        if stale:
            return False
        if missing_role or role is None:
            await self._stop_with_error(
                UnreadableReply("Host sent a view update without a role.")
            )
            return False
        if changed or pushed:
            self._notify_view(self._callbacks.on_view, view, role)
        return True

    async def _stop_with_error(self, error: SeatClientError) -> None:
        self._fail_pending(error)
        self._clear_session_state()
        await self._close_session_channel()
        if isinstance(error, (SeatEndedError, HostKeyMismatchError)):
            self._notify(self._callbacks.on_ended, str(error))
        elif isinstance(error, SignedOutError):
            self._notify(self._callbacks.on_signed_out, str(error))
        else:
            self._notify(self._callbacks.on_error, error)

    async def _reconnect_loop(self, gen: int) -> bool:
        """Retry connecting with capped exponential back-off on lost
        connections only. Every refusal stops retries immediately."""
        with self._state_lock:
            if self._closed or self._generation != gen:
                return False
            self._signed_in = False
            address, pin, saga_id = self._address, self._pin, self._saga_id
            key = self._derived_key
        if address is None or pin is None or saga_id is None or key is None:
            self._clear_session_state()
            return False
        try:
            stored = self._vault.load(pin, saga_id)
        except NoKeychainError as exc:
            await self._stop_with_error(SeatClientError(str(exc)))
            return False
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
            await self._wait(delay)
            with self._state_lock:
                if self._closed or self._generation != gen:
                    return False
            try:
                (
                    channel,
                    wire,
                    welcome,
                    view,
                    _,
                ) = await self._authenticate_on_fresh_channel(
                    address, pin, saga_id, stored, derived=key
                )
            except HostUnreachableError:
                delay = min(delay * 2, self._backoff_max)
                continue
            except SeatClientError as exc:
                await self._stop_with_error(exc)
                return False
            with self._state_lock:
                if self._closed or self._generation != gen:
                    stale = True
                else:
                    stale = False
                    self._signed_in = True
                    self._view = view
                    self._role = welcome.role
            if stale:
                await _close_channel_pair(channel, wire)
                return False
            self._channel = channel
            self._wire = wire
            self._assembler.clear()
            self._notify_view(self._callbacks.on_reconnected, view, welcome.role)
            return True
        return False


__all__ = [
    "DEFAULT_KEEPALIVE_SECONDS",
    "MAX_ASSEMBLED_BYTES",
    "MAX_CHUNKS",
    "MAX_OPEN_CHUNKS",
    "ChunkAssembler",
    "ClientCallbacks",
    "DeviceVault",
    "HostKeyMismatchError",
    "HostSilentError",
    "HostUnreachableError",
    "InviteRefusedError",
    "JoinPollResult",
    "LockedOutError",
    "OtherSagaError",
    "RefusalError",
    "RemoteDiaryEntry",
    "RemoteView",
    "SeatClient",
    "SeatClientError",
    "SeatEndedError",
    "SignedIn",
    "SignedOutError",
    "StillWaitingError",
    "StoredCredential",
    "UnreadableReply",
    "VersionMismatchError",
    "WaitFn",
    "WireOpener",
    "decode_server_message",
    "normalize_host_url",
    "parse_remote_view",
]
