"""In-process Remote seat host on a dedicated asyncio thread (ADR 0048).

Pattern: Ports and Adapters. `remote/secure.py`'s `Wire` Protocol is the
transport port; this module runs an asyncio event loop on its own thread
(never touching Qt), enforces `Limits`, completes TLS 1.3 and sign-in,
decodes seat requests through pydantic, submits Commands to `SingleWriter`,
serves `seat_view` from a read-only `SagaReader`, and pushes filtered view
updates when the saga changes.

Pattern: Active Object. One worker thread owns the reader and does, in the
order asked, whatever the loop would otherwise wait on: a view, a Picture, a
question, an entry in the audit log. Each seat is owed at most one view at a
time, read once the last has been sent, so a burst of changes is one push and
no older view follows a newer.
"""

from __future__ import annotations

import asyncio
import base64
import datetime
import ipaddress
import itertools
import json
import logging
import re
import socket
import sys
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Coroutine
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from ..catalog import SHIPPED_CODES, BookCodes, Catalog
from ..commands import (
    AddBook,
    AddCalendarEntry,
    AddDiaryEntry,
    AddPlace,
    Applied,
    AskForLesson,
    BotchDice,
    ChangeEvent,
    Create,
    CreateAndTake,
    CreateFromTemplate,
    DaysAway,
    NeedsConfirmation,
    PlanPath,
    PlanSeason,
    PlanSeasonBefore,
    Refused,
    Result,
    SingleWriter,
)
from ..commands.writer import Request
from ..port.diary import DiaryAsk
from ..rules import Check
from ..seats import Role, SeatView, Viewer, diary_grew, names_told, seat_view
from ..store import (
    InvalidRecord,
    MissingRecord,
    SagaReader,
    SavedPasscodeRequest,
    SavedPlayer,
    StoreError,
)
from ..store.pictures import KINDS, MB, suffix_for
from . import page_asks
from .identity import HostIdentity
from .invites import InviteError, Passcode
from .limits import MAX_KEYS, ConnectionGate, Limits, RateLimiter
from .picture_up import FreshCopy, Upload, opened_kind
from .protocol import (
    AddBookMsg,
    AddCalendarEntryMsg,
    AddDiaryEntryMsg,
    AddPlaceMsg,
    AskForLessonMsg,
    BaseBotchDiceMsg,
    BotchDiceMsg,
    BotchDiceRefusedMsg,
    ChallengeMsg,
    ChangePasscodeMsg,
    ChecklistMsg,
    ChecklistRefusedMsg,
    CheckMsg,
    ClientMessage,
    CommandAppliedMsg,
    CommandMessage,
    CommandNeedsConfirmationMsg,
    CommandRefusedMsg,
    CreateAndTakeMsg,
    CreateFromTemplateMsg,
    CreateRecordMsg,
    CreationChecklistMsg,
    DaysAwayMsg,
    ErrorCode,
    ErrorServerMsg,
    GetJoinStatusMsg,
    GetPictureMsg,
    GetViewMsg,
    HelloMsg,
    JoinStatusMsg,
    LineMsg,
    MoveMsg,
    PageAnswerMsg,
    PageMsg,
    PasscodeChangedMsg,
    PasscodeMessage,
    PictureErrorMsg,
    PictureMsg,
    PlanSeasonBeforeMsg,
    PlanSeasonMsg,
    PlanSeasonRuledMsg,
    PortraitPartMsg,
    PortraitWantedMsg,
    ProveMsg,
    QuestionMessage,
    RedeemInviteMsg,
    RequestResetMsg,
    ResetRequestedMsg,
    RollSummary,
    ServerMessage,
    SetPortraitMsg,
    StartPasscodeChangeMsg,
    ViewMsg,
    ViewUpdateMsg,
    WelcomeMsg,
    WireProtocolError,
    WireSeatView,
    build_command,
    build_finish,
    build_portrait,
    build_roll,
    chunk_server_message,
    decode_client_message,
    encode_server_message,
    serialize_seat_view,
)
from .registry import (
    Challenge,
    JoinStatus,
    LockedOut,
    OtherSaga,
    PasscodeChanged,
    SeatRegistry,
    SeatState,
)
from .seat_pages import Look, SeatPages, ToSend
from .secure import (
    MAX_FRAME,
    MAX_MESSAGE,
    ChannelClosed,
    ChannelError,
    SecureChannel,
    Wire,
    server_context,
)
from .view_codec import Keep

log = logging.getLogger(__name__)

#: The messages long enough to be written on the worker.
_LARGE = WelcomeMsg | ViewMsg | ViewUpdateMsg | PictureMsg | PageAnswerMsg
#: The Commands that make a record, which a seat may send only so many of.
_CREATES = (
    Create,
    CreateFromTemplate,
    CreateAndTake,
    AddBook,
    AddCalendarEntry,
    AddDiaryEntry,
    AddPlace,
    PlanSeason,
    PlanSeasonBefore,
    PlanPath,
    DaysAway,
    AskForLesson,
)
#: How many times as long as its last Diary read took a seat waits for its next:
#: at three, it keeps the worker at most a quarter of the time.
_RESTS = 3
_ROLE_CHANGED = Refused("stale", "That seat's role has changed since it asked.")
_NOT_BEING_SENT = Refused("invalid", "That picture isn't being sent any more.")
_NO_PICTURES = Refused("invalid", "This host takes no pictures from a seat.")
_NOT_OPENED = Refused("invalid", "The host takes only a PNG or JPEG from a seat.")
_NOT_COPIED = Refused("invalid", "The host couldn't copy that picture.")
_COPY_TOO_LARGE = Refused(
    "invalid",
    "The copy the host made of that picture is larger than "
    f"{KINDS['portraits'].cap // MB} MB. Choose a smaller one.",
)
_SENT_ENOUGH = Refused(
    "invalid",
    "You have sent as many pictures as the host takes from one player until it "
    "is opened again.",
)
_NO_SENSE = Refused("invalid", "The host could make nothing of that.")


def client_peer_key(remote: str, forwarded_for: str | None = None) -> str:
    """Address key for rate and connection limits: the last entry of the
    tunnel's own header for it when it is an address, else `remote`, with IPv6
    bucketed by /64."""
    last = (forwarded_for or "").rpartition(",")[2].strip()
    for raw in (last, remote):
        try:
            addr = ipaddress.ip_address(raw)
        except ValueError:
            continue
        if isinstance(addr, ipaddress.IPv6Address):
            return str(ipaddress.IPv6Network(f"{addr}/64", strict=False))
        return str(addr)
    return remote


class _WebSocketWire:
    """Adapter presenting an aiohttp WebSocket as a `Wire`."""

    def __init__(self, ws: web.WebSocketResponse) -> None:
        self._ws = ws

    async def send(self, data: bytes) -> None:
        if self._ws.closed:
            raise ChannelClosed("WebSocket closed.")
        await self._ws.send_bytes(data)

    async def receive(self) -> bytes:
        msg = await self._ws.receive()
        if msg.type is WSMsgType.BINARY:
            return bytes(msg.data)
        raise ChannelClosed("WebSocket closed.")


@dataclass(eq=False)
class _Session:
    channel: SecureChannel
    peer: str
    conn_key: str
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    command_tasks: set[asyncio.Task[None]] = field(
        default_factory=set[asyncio.Task[None]]
    )
    seat_id: str | None = None
    #: The computer signed in here, and the generation the sign-in holds under:
    #: once the registry has another for that computer, it has ended.
    computer_id: str = ""
    generation: int = 0
    role: Role | None = None
    #: What the next `prove`, or `change_passcode` once signed in, answers.
    challenge: Challenge | None = None
    strikes: int = 0
    in_flight: int = 0
    last_view: SeatView | None = None
    #: What the saga was played by when that was read.
    last_catalog: Catalog | None = None
    last_names: frozenset[tuple[str, str]] = frozenset()
    #: The pages and forms it has open in its present role.
    pages: SeatPages | None = None
    #: The picture it is part way through sending.
    upload: Upload | None = None
    #: Held from reading a view until it is sent, so views go out in order.
    view_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    #: Whether a push is waiting to read a view, which will be the latest.
    view_owed: bool = False
    closed: bool = False

    def drop_upload(self) -> None:
        if self.upload is not None:
            self.upload.close()


@dataclass(frozen=True, slots=True)
class ResetAsk:
    """Which ask for a new passcode is answered: from which computer, and when."""

    computer_id: str
    at: float


@dataclass(frozen=True, slots=True)
class _ReadView:
    view: SeatView
    wire: WireSeatView
    catalog: Catalog
    #: As `names_told` has them: its pages may show one that the view lacks.
    names: frozenset[tuple[str, str]]


@dataclass(frozen=True, slots=True)
class _HandedOver:
    """What the audit log calls a Command, and what it was asked for as."""

    name: str
    role: Role
    admission: int


class RemoteHost:
    """In-process Remote seat listener on a dedicated asyncio thread."""

    def __init__(
        self,
        *,
        writer: SingleWriter,
        saga_path: Path,
        identity: HostIdentity,
        limits: Limits | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
        max_in_flight: int = 8,
        audit_path: Path | None = None,
        fresh_copy: FreshCopy | None = None,
    ) -> None:
        """Without a `fresh_copy`, it takes no picture from a seat."""
        limits = Limits() if limits is None else limits
        self._writer = writer
        self._saga_path = saga_path.resolve()
        self._limits = limits
        self._clock = clock
        self._wall_clock = wall_clock
        self._max_in_flight = max_in_flight
        self._audit_path = audit_path
        self._audit_lock = threading.Lock()
        self._tls_context = server_context(identity)
        self._gate = ConnectionGate(limits.max_connections, limits.max_per_address)
        self._connect_limiter = RateLimiter(
            limits.connects_per_window, limits.window, clock, max_keys=MAX_KEYS
        )
        self._message_limiter = RateLimiter(
            limits.messages_per_window, limits.window, clock
        )
        self._read_limiter = RateLimiter(limits.reads_per_window, limits.window, clock)
        self._create_limiter = RateLimiter(
            limits.max_creates_per_window, limits.window, clock
        )
        self._sessions: set[_Session] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._conn_ids = itertools.count(1)
        self._chunk_ids = itertools.count(1)
        self._worker = ThreadPoolExecutor(1, "remote-host-worker")
        self._fresh_copy = fresh_copy
        #: Draws the pictures seats send, one at a time, so that a slow one
        #: keeps only other pictures waiting.
        self._copier = ThreadPoolExecutor(1, "remote-host-copier")
        #: The worker's alone, as the reader is.
        self._view_cache: dict[tuple[str, Role, int], _ReadView] = {}
        self._reader: SagaReader | None = None
        #: The bytes of Pictures let in from each seat. The worker's too.
        self._pictures_sent: Counter[str] = Counter()
        #: Whose turn it is among one seat's connections to read the Diary, and
        #: when its next may begin, which the worker notes before the turn ends.
        self._diary_turns: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._diary_rests: dict[str, float] = {}
        self._runner: web.AppRunner | None = None
        self._stopping = False

        ready: Future[tuple[asyncio.AbstractEventLoop, str]] = Future()
        self._thread = threading.Thread(
            target=self._run_loop, args=(ready,), name="remote-host", daemon=True
        )
        self._thread.start()
        self.loop, saga_id = ready.result(timeout=10)
        self.registry = SeatRegistry(
            identity.pin, saga_id, clock=clock, wall_clock=wall_clock
        )
        #: Held for each change to a seat at both the registry and the writer.
        self._seats_lock = threading.Lock()
        try:
            self._load_saved_seats()
        except BaseException:
            self.stop()
            raise
        self._writer.on_change(self._on_writer_change)

    def _load_saved_seats(self) -> None:
        """Load saved Players, devices, Invites and requests from the saga
        file and re-admit every live computer matching this host key."""
        with self._seats_lock:
            live_seats = self.registry.load(self._writer.seats.load())
            admissions = self._writer.seats.sync_admissions(live_seats)
            for seat_id, admission in admissions.items():
                self.registry.bind_admission(seat_id, admission)

    def _run_loop(self, ready: Future[tuple[asyncio.AbstractEventLoop, str]]) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            opened = (loop, self._worker.submit(self._open_reader).result())
        except BaseException as exc:  # noqa: BLE001 - propagated to constructor
            loop.close()
            try:
                self._end_worker()
            except Exception:
                log.exception("The saga a host couldn't start on didn't close.")
            ready.set_exception(exc)
            return
        ready.set_result(opened)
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
            if self._runner is not None:
                loop.run_until_complete(self._runner.cleanup())
                self._runner = None
            loop.close()
            self._end_worker()

    def _open_reader(self) -> str:
        """Open the saga for reading, on the worker; its id."""
        self._reader = SagaReader.open(self._saga_path)
        return self._reader.saga_id

    def _close_reader(self) -> None:
        if self._reader is not None:
            self._reader.close()
            self._reader = None

    def _end_worker(self) -> None:
        """Close the reader once all asked of the worker is done, and end it."""
        self._copier.shutdown(wait=False, cancel_futures=True)
        closed = self._worker.submit(self._close_reader)
        self._worker.shutdown()
        closed.result()

    async def _in_worker[A](self, work: Callable[[], A]) -> A:
        """What `work` returns, done on the worker once all asked of it before
        is. It is done even if whoever waits for it is cancelled."""
        return await asyncio.shield(asyncio.wrap_future(self._worker.submit(work)))

    def create_player(
        self, name: str, role: Role, passcode: str | None = None
    ) -> SavedPlayer:
        """Create a Player with a writer-minted id and optional passcode."""
        hashed = Passcode.of(passcode) if passcode is not None else None
        with self._seats_lock:
            saved = self._writer.seats.create_player(
                name,
                role,
                hashed.salt if hashed is not None else None,
                hashed.digest if hashed is not None else None,
            )
            self.registry.add_player(saved.id, saved.role, hashed, name=saved.name)
        self._log_made("add_player", saved.id, saved.role)
        return saved

    def add_player(
        self,
        seat_id: str,
        role: Role,
        passcode: str,
        *,
        name: str | None = None,
    ) -> SavedPlayer:
        """A Player with an explicit id and the passcode the storyguide gives
        them, refusing live or previously removed Player ids."""
        hashed = Passcode.of(passcode)
        try:
            player = SavedPlayer(
                id=seat_id,
                name=name or seat_id,
                role=role,
                passcode_salt=hashed.salt,
                passcode_digest=hashed.digest,
            )
        except InvalidRecord as exc:
            raise InviteError(str(exc)) from exc
        with self._seats_lock:
            try:
                saved = self._writer.seats.add_player(player)
            except InvalidRecord as exc:
                raise InviteError(str(exc)) from exc
            self.registry.add_player(saved.id, saved.role, hashed, name=saved.name)
        self._log_made("add_player", saved.id, saved.role)
        return saved

    def rename_player(self, seat_id: str, name: str) -> None:
        """Rename a saved Player."""
        with self._seats_lock:
            self._writer.seats.rename_player(seat_id, name)
            self.registry.rename_player(seat_id, name)
        self._log_made("rename_player", seat_id, "ok")

    def remove_player(self, seat_id: str) -> None:
        """Remove a Player and retire their id so it is never reused. Refused
        while any record in the saga references them."""
        with self._seats_lock:
            self._writer.seats.remove_player(seat_id)
            self.registry.remove_player(seat_id)
        self._soon(self._schedule_end_sessions)
        self._log_made("remove_player", seat_id, "ok")

    def issue_invite(self, seat_id: str, address: str) -> str:
        """An Invite for one more computer of a Player's."""
        with self._seats_lock:
            token, saved = self.registry.prepare_invite(seat_id, address)
            try:
                self._writer.seats.save_invite(saved, now=self._wall_clock())
            except (InvalidRecord, MissingRecord) as exc:
                raise InviteError(str(exc)) from exc
            self.registry.record_invite(saved)
        self._log_made("issue_invite", seat_id, "ok")
        return token

    def set_passcode(
        self, seat_id: str, passcode: str, asked: ResetAsk | None = None
    ) -> None:
        """Give a Player another passcode, asked for or not. All their
        computers sign in again with it. Refused if it answers `asked` and
        that is no longer what they ask."""
        hashed = Passcode.of(passcode)
        with self._seats_lock:
            answers = self._saved_ask(seat_id, asked) if asked else None
            try:
                self._writer.seats.set_passcode(
                    seat_id, hashed.salt, hashed.digest, answers=answers
                )
            except MissingRecord as exc:
                raise InviteError(str(exc)) from exc
            self.registry.set_passcode(seat_id, hashed)
        self._soon(self._schedule_end_sessions)
        self._log_made("set_passcode", seat_id, "ok")

    def reject_passcode_request(self, seat_id: str, asked: ResetAsk) -> None:
        """Turn away a forgotten-passcode request, unless it has since been
        answered or another made in its place."""
        with self._seats_lock:
            self._writer.seats.clear_passcode_request(self._saved_ask(seat_id, asked))
            self.registry.reject_reset(seat_id)
        self._log_made("reject_reset", seat_id, "ok")

    def _saved_ask(self, seat_id: str, asked: ResetAsk) -> SavedPasscodeRequest:
        return SavedPasscodeRequest(
            player_id=seat_id,
            computer_id=asked.computer_id,
            host_pin=self.registry.pin,
            requested_at=asked.at,
        )

    def _audit(
        self,
        event: str,
        seat_id: str | None,
        outcome: str,
        record_ids: tuple[str, ...] = (),
        *,
        computer_id: str = "",
    ) -> None:
        """Append one metadata-only audit entry outside the saga (never
        passcodes, credentials, what a player called a computer, or record
        contents)."""
        if self._audit_path is None:
            return
        entry = {
            "ts": datetime.datetime.now(datetime.UTC).isoformat(),
            "event": event,
            "seat_id": seat_id or "",
            "outcome": outcome,
            "computer_id": computer_id,
            "record_ids": list(record_ids),
        }
        line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._audit_lock:
            self._audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self._audit_path.open("a", encoding="utf-8") as fh:
                fh.write(line)

    async def _audit_off_loop(
        self, event: str, seat_id: str | None, outcome: str, *, computer_id: str = ""
    ) -> None:
        """`_audit`, for the loop, which goes on once the entry is written."""
        await self._in_worker(
            partial(self._audit, event, seat_id, outcome, computer_id=computer_id)
        )

    def _log_made(
        self, event: str, seat_id: str | None, outcome: str, *, computer_id: str = ""
    ) -> None:
        """`_audit` a change of the storyguide's own, once it is saved. It
        stands even if the log can't be written, so nothing is raised."""
        try:
            self._audit(event, seat_id, outcome, computer_id=computer_id)
        except OSError:
            log.exception("The audit log couldn't be written.")

    def approve_computer(self, computer_id: str) -> None:
        """Let a waiting computer sign in. The Player's other computers go on
        as they are, since a seat admitted already keeps its admission."""
        with self._seats_lock:
            asked = self.registry.waiting(computer_id)
            try:
                device = self._writer.seats.approve_device(
                    computer_id, host_pin=self.registry.pin, now=self._wall_clock()
                )
            except InvalidRecord as exc:
                raise InviteError(str(exc)) from exc
            admission = self._writer.admit(asked.seat_id, asked.role)
            self.registry.commit_approve(device, admission)
        self._log_made("approve", asked.seat_id, "ok", computer_id=computer_id)

    def reject_computer(self, computer_id: str) -> None:
        """Turn a waiting computer away. It is told when it next asks."""
        with self._seats_lock:
            try:
                seat_id = self._writer.seats.reject_device(
                    computer_id, host_pin=self.registry.pin, now=self._wall_clock()
                )
            except InvalidRecord as exc:
                raise InviteError(str(exc)) from exc
            self.registry.commit_reject(computer_id, seat_id)
        self._log_made("reject", seat_id, "ok", computer_id=computer_id)

    def set_role(self, seat_id: str, role: Role) -> None:
        """Change a seat's role and push its new view to active connections.
        Refuses demoting a storyguide while records reference them."""
        with self._seats_lock:
            admission = self._writer.seats.set_role(seat_id, role)
            self.registry.set_role(seat_id, role)
            if admission is not None:
                self.registry.bind_admission(seat_id, admission)
        self._soon(partial(self._drop_uploads, seat_id))
        self._soon(partial(self._owe_views, seat_id))
        self._log_made("set_role", seat_id, role)

    def _drop_uploads(self, seat_id: str) -> None:
        for session in self._sessions:
            if session.seat_id == seat_id:
                session.drop_upload()

    def revoke_computer(self, computer_id: str) -> None:
        """Revoke one computer of a Player. Revokes the seat at the writer and
        re-admits it for any remaining computers in one transaction, refreshing
        remaining live sessions' admission while closing the revoked computer.
        Fails closed in memory if disk persistence fails, leaving the computer
        retryable once storage recovers."""
        with self._seats_lock:
            seat_id = self.registry.mark_revoking_computer(computer_id)
            try:
                revoked = self._writer.seats.revoke_device(
                    computer_id, player_id=seat_id, host_pin=self.registry.pin
                )
            except MissingRecord as exc:
                self.registry.unmark_revoking_computer(computer_id)
                raise InviteError(str(exc)) from exc
            except StoreError:
                self.registry.bind_admission(seat_id, 0)
                self._soon(self._schedule_end_sessions)
                raise
            self.registry.commit_revoke_computer(
                computer_id,
                revoked.admission,
                cleared_reset=revoked.cleared_reset,
            )
        self._soon(self._schedule_end_sessions)
        self._log_made(
            "revoke_computer", revoked.player_id, "ok", computer_id=computer_id
        )

    def revoke_seat(self, seat_id: str) -> None:
        """Revoke a seat on the writer and registry and close its connections."""
        with self._seats_lock:
            # The registry first: the writer waits for the open transaction,
            # and a question the reader answers must not be let in meanwhile.
            self.registry.revoke(seat_id)
            try:
                self._writer.revoke(seat_id)
            finally:
                self._soon(self._schedule_end_sessions)
        self._log_made("revoke", seat_id, "ok")

    def rotate_host_key(
        self, identity: HostIdentity, keep: Callable[[], None] = lambda: None
    ) -> None:
        """Rotate the host key: mark saved devices bound to the previous host
        key revoked, clear its Invites and requests, revoke all active seats,
        and switch TLS to `identity`. `keep` stores the new key, once it is
        known to serve; nothing has changed if either fails."""
        new_context = server_context(identity)
        keep()
        with self._seats_lock:
            old_pin = self.registry.pin
            try:
                self._writer.seats.rotate_host_pin(old_pin)
            finally:
                self._tls_context = new_context
                self.registry.rotate_pin(identity.pin)
                self._soon(self._schedule_end_sessions)
        self._log_made("rotate_host_key", None, "ok")

    def _soon(self, step: Callable[[], None]) -> None:
        """Have the listener's thread do `step`. Asked before the audit log is
        written, which can fail."""
        if not self._stopping:
            self.loop.call_soon_threadsafe(step)

    def accept_wire(self, wire: Wire, peer: str = "127.0.0.1") -> Future[None]:
        """Accept one connection over any `Wire` implementation on the host loop."""
        if self._stopping:
            raise RuntimeError("The remote host is stopped.")
        return asyncio.run_coroutine_threadsafe(
            self._handle_wire(wire, peer), self.loop
        )

    def start_websocket(
        self,
        host: str = "127.0.0.1",
        port: int = 0,
        *,
        address_header: str = "X-Forwarded-For",
    ) -> int:
        """Start a localhost-only WebSocket listener behind `Wire`; returns the
        bound port. Refuses any non-loopback bind address, and a port another
        program has. The tunnel says a player's own address in
        `address_header`, for the limits on connections."""
        if self._stopping:
            raise RuntimeError("The remote host is stopped.")
        try:
            addr = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ValueError(
                "WebSocket listener must bind to a loopback address."
            ) from exc
        if not addr.is_loopback:
            raise ValueError("WebSocket listener must bind to a loopback address.")

        async def _start() -> int:
            app = web.Application()
            app.router.add_get("/ws", partial(self._ws_handler, address_header))
            runner = web.AppRunner(app)
            family = socket.AF_INET6 if addr.version == 6 else socket.AF_INET
            sock = socket.socket(family, socket.SOCK_STREAM)
            # On Windows SO_REUSEADDR would let two programs share the port.
            if sys.platform == "win32":
                alone = socket.SO_EXCLUSIVEADDRUSE
            else:
                alone = socket.SO_REUSEADDR
            try:
                await runner.setup()
                sock.setsockopt(socket.SOL_SOCKET, alone, 1)
                sock.bind((host, port))
                bound_port = int(sock.getsockname()[1])
                await web.SockSite(runner, sock).start()
            except BaseException:  # cancelled too, if the host stops meanwhile
                sock.close()
                await runner.cleanup()
                raise
            self._runner = runner
            return bound_port

        return asyncio.run_coroutine_threadsafe(_start(), self.loop).result(timeout=10)

    async def _ws_handler(
        self, address_header: str, request: web.Request
    ) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(max_msg_size=MAX_FRAME)
        await ws.prepare(request)
        peer = client_peer_key(
            request.remote or "127.0.0.1", request.headers.get(address_header)
        )
        await self._handle_wire(_WebSocketWire(ws), peer)
        if not ws.closed:
            await ws.close()
        return ws

    def stop(self) -> None:
        """Detach from the writer, close every seat, and join the host thread."""
        if self._stopping:
            return
        self._stopping = True
        self._writer.off_change(self._on_writer_change)

        async def _shutdown() -> None:
            for session in tuple(self._sessions):
                await self._close_session(session)
            for task in tuple(self._tasks):
                task.cancel()
            if self._runner is not None:
                await self._runner.cleanup()
                self._runner = None

        try:
            if self.loop.is_running():
                try:
                    asyncio.run_coroutine_threadsafe(_shutdown(), self.loop).result(
                        timeout=5
                    )
                except TimeoutError, ChannelError:
                    log.exception("Error while shutting down remote host.")
        finally:
            if self.loop.is_running():
                self.loop.call_soon_threadsafe(self.loop.stop)
            if threading.current_thread() is not self._thread:
                self._thread.join(timeout=10)

    def _on_writer_change(self, _event: ChangeEvent) -> None:
        if not self._stopping and self.loop.is_running():
            self.loop.call_soon_threadsafe(self._owe_views)

    def _owe_views(self, seat_id: str | None = None) -> None:
        """Owe each connection signed in, or each of one seat's, the view as it
        is now. One already owed a view gets this one instead."""
        for session in self._sessions:
            if session.view_owed or session.seat_id is None:
                continue
            if seat_id in (None, session.seat_id):
                session.view_owed = True
                self._spawn(self._push_view(session))

    def _schedule_end_sessions(self) -> None:
        self._spawn(self._end_dead_sessions())

    def _live_state(self, session: _Session) -> SeatState | None:
        if session.seat_id is None:
            return None
        return self.registry.current_state_for(
            session.computer_id, lambda: session.generation
        )

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        task: asyncio.Task[None] = self.loop.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _read_view(self, seat_id: str, role: Role) -> _ReadView:
        """The seat's view as the saga is now. For the worker alone."""
        assert self._reader is not None
        with self._reader.snapshot():
            key = (seat_id, role, self._reader.change_counter)
            cached = self._view_cache.get(key)
            if cached is not None:
                return cached
            viewer = Viewer(seat_id, role)
            view = seat_view(self._reader, viewer)
            names = names_told(viewer, self._reader)
            catalog = self._writer.catalog_for(self._reader)
        if len(self._view_cache) > 64:
            self._view_cache.clear()
        read = _ReadView(view, serialize_seat_view(view), catalog, names)
        self._view_cache[key] = read
        return read

    def _read_news(
        self, seat_id: str, role: Role, last: SeatView | None
    ) -> tuple[_ReadView, bool]:
        """The seat's view, and whether its Diary has grown since `last`. Damage
        in what was added counts as growth, so it holds back no view or role,
        and no sound entry beside it goes unheard of. For the worker alone."""
        assert self._reader is not None
        with self._reader.snapshot():
            read = self._read_view(seat_id, role)
            viewer, grew = Viewer(seat_id, role), False
            if last is not None:
                try:
                    grew = diary_grew(self._reader, viewer, last.change_counter)
                except StoreError:
                    log.exception("Failed to read the Diary for %s.", seat_id)
                    grew = True
        return read, grew

    async def _push_view(self, session: _Session, *, always: bool = False) -> None:
        """Send a connection its seat's view as it is now, with the role if
        that has changed; if neither has since the last, nor the entries the
        saga is played by, nor whom its pages may name, nor the Diary it may
        read, only `always`."""
        async with session.view_lock:
            session.view_owed = False
            while not session.closed and session.seat_id and session.role:
                state = self._live_state(session)
                if state is None:
                    await self._end_session(session)
                    return
                try:
                    read, grew = await self._in_worker(
                        partial(
                            self._read_news,
                            session.seat_id,
                            state.role,
                            session.last_view,
                        )
                    )
                except StoreError:
                    log.exception("Failed to build seat view for %s.", session.seat_id)
                    return
                prev = session.last_view
                same_role = session.role == state.role
                if (
                    not always
                    and same_role
                    and not grew
                    and prev is not None
                    and session.last_catalog is read.catalog
                    and session.last_names == read.names
                    and replace(prev, change_counter=read.view.change_counter)
                    == read.view
                ):
                    session.last_view = read.view
                    return
                told = None if same_role and not always else state.role
                if await self._send_safe(
                    session,
                    ViewUpdateMsg(role=told, view=read.wire),
                    require_role=state.role,
                ):
                    if not same_role:
                        session.pages = None
                    session.role = state.role
                    session.last_view = read.view
                    session.last_catalog = read.catalog
                    session.last_names = read.names
                    return

    async def _end_dead_sessions(self) -> None:
        for session in tuple(self._sessions):
            if session.seat_id is not None and self._live_state(session) is None:
                await self._end_session(session)

    async def _end_session(self, session: _Session) -> None:
        """Tell a computer why its sign-in is over, and close its connection."""
        if self.registry.current_state(session.computer_id) is None:
            await self._send_error(session, "revoked", "That seat has been closed.")
        else:
            await self._send_error(session, "signed_out", "Sign in again.")
        await self._close_session(session)

    async def _send_safe(
        self,
        session: _Session,
        message: ServerMessage,
        *,
        require_role: Role | None = None,
    ) -> bool:
        if session.closed:
            return False
        encode = partial(_frames, message, f"c-{next(self._chunk_ids)}")
        large = isinstance(message, _LARGE)
        frames = await self._in_worker(encode) if large else encode()
        try:
            async with session.send_lock:
                if session.closed:
                    return False
                if require_role is not None:
                    live = self._live_state(session)
                    if live is None or live.role != require_role:
                        return False
                for frame in frames:
                    await session.channel.send(frame)
            return True
        except ChannelError:
            await self._close_session(session)
            return False

    async def _close_session(self, session: _Session) -> None:
        if session.closed:
            return
        session.closed = True
        self._sessions.discard(session)
        for task in tuple(session.command_tasks):
            task.cancel()
        session.command_tasks.clear()
        try:
            async with session.send_lock:
                await session.channel.close()
        except ChannelError:
            log.debug("Channel already closed during session shutdown.")

    async def _handle_wire(self, wire: Wire, peer: str) -> None:
        if not self._connect_limiter.allow(peer) or not self._gate.enter(peer):
            return
        session: _Session | None = None
        try:
            channel = await asyncio.wait_for(
                SecureChannel.accept(wire, self._tls_context),
                timeout=self._limits.handshake_timeout,
            )
            session = _Session(
                channel=channel,
                peer=peer,
                conn_key=f"conn-{next(self._conn_ids)}",
            )
            self._sessions.add(session)
            await self._session_loop(session)
        except ChannelError, TimeoutError, asyncio.CancelledError:
            pass
        except Exception:
            # Threat model ("The process"): one seat's failure ends only that
            # seat, never the listener thread.
            log.exception("Unhandled error in seat session for %s.", peer)
        finally:
            if session is not None:
                await self._close_session(session)
            self._gate.leave(peer)

    async def _session_loop(self, session: _Session) -> None:
        sign_in_end = self._clock() + self._limits.sign_in_deadline
        while not session.closed and not self._stopping:
            timeout = self._limits.idle_timeout
            if session.seat_id is None:
                left = sign_in_end - self._clock()
                if left <= 0:
                    return
                timeout = min(timeout, left)
            raw = await asyncio.wait_for(session.channel.receive(), timeout=timeout)
            signed_in = session.seat_id is not None
            door = self._read_limiter if signed_in else self._message_limiter
            upload = session.upload
            # A piece of a picture can be free, which no message is until it is
            # read.
            if upload is None and not door.allow(session.conn_key):
                await self._send_error(session, "rate_limited", "Too many messages.")
                return
            try:
                msg = decode_client_message(raw, max_bytes=self._limits.max_message)
                if upload is not None and upload.lets_by(msg):
                    within = True
                else:
                    within = upload is None or door.allow(session.conn_key)
                    reads = isinstance(msg, PageMsg) and not isinstance(
                        msg.asking, page_asks.CHANGES
                    )
                    if signed_in and not reads:
                        within = within and self._message_limiter.allow(
                            session.conn_key
                        )
                if not within:
                    await self._send_error(
                        session, "rate_limited", "Too many messages."
                    )
                    return
                await self._dispatch(session, msg)
            except WireProtocolError as exc:
                session.drop_upload()
                await self._send_safe(session, ErrorServerMsg.of(exc))
                if exc.code == "locked":
                    continue  # Waiting is penalty enough for a mistyped passcode.
                session.strikes += 1
                if session.strikes >= self._limits.max_strikes:
                    return

    async def _send_error(
        self,
        session: _Session,
        code: ErrorCode,
        message: str,
        *,
        request_id: str | None = None,
    ) -> None:
        await self._send_safe(
            session, ErrorServerMsg(code=code, message=message, request_id=request_id)
        )

    async def _dispatch(self, session: _Session, msg: ClientMessage) -> None:
        if session.seat_id is None:
            await self._dispatch_pre_auth(session, msg)
            return
        state = self._live_state(session)
        if state is None:
            await self._end_session(session)
            return
        live_role = state.role
        match msg:
            case GetViewMsg():
                try:
                    await self._send_view(
                        session,
                        lambda _, wire: ViewMsg(request_id=msg.request_id, view=wire),
                    )
                except StoreError:
                    log.exception("Failed to read seat view for %s.", session.seat_id)
                    await self._send_error(
                        session,
                        "unavailable",
                        "Saga cannot be read.",
                        request_id=msg.request_id,
                    )
            case GetPictureMsg():
                await self._serve_picture(session, msg, live_role)
            case StartPasscodeChangeMsg() | ChangePasscodeMsg():
                await self._handle_passcode_change(session, msg)
            case (
                RedeemInviteMsg()
                | GetJoinStatusMsg()
                | HelloMsg()
                | ProveMsg()
                | RequestResetMsg()
            ):
                raise WireProtocolError(
                    "malformed", "Already signed in on this connection."
                )
            case _:
                if msg.as_role != live_role or session.role != live_role:
                    session.drop_upload()
                    if isinstance(msg, PageMsg):
                        answer = _page_message(msg, _turned_down(_ROLE_CHANGED))
                    elif isinstance(msg, QuestionMessage):
                        answer = _question_message(msg, _ROLE_CHANGED, SHIPPED_CODES)
                    else:
                        answer = _result_message(msg.request_id, _ROLE_CHANGED)
                    await self._send_safe(session, answer)
                    await self._push_view(session, always=True)
                    return
                if isinstance(msg, PageMsg):
                    await self._serve_page(session, msg, state.admission)
                    return
                if isinstance(msg, QuestionMessage):
                    await self._answer_question(session, msg)
                    return
                if isinstance(msg, SetPortraitMsg | PortraitPartMsg):
                    await self._take_picture(session, msg, state.admission)
                    return
                if isinstance(
                    msg,
                    CreateRecordMsg
                    | CreateFromTemplateMsg
                    | CreateAndTakeMsg
                    | AddCalendarEntryMsg
                    | AddPlaceMsg
                    | AddBookMsg
                    | AddDiaryEntryMsg
                    | PlanSeasonMsg
                    | PlanSeasonRuledMsg
                    | PlanSeasonBeforeMsg
                    | DaysAwayMsg
                    | AskForLessonMsg,
                ) and not self._create_limiter.allow(session.seat_id):
                    await self._audit_off_loop(
                        "create",
                        session.seat_id,
                        "rate_limited",
                        computer_id=session.computer_id,
                    )
                    await self._send_error(
                        session,
                        "rate_limited",
                        "Too many new records.",
                        request_id=msg.request_id,
                    )
                    return
                await self._start_command(session, msg, state.admission)

    def _redeem_invite_sync(
        self, invite: str, credential_hash: str, computer: str
    ) -> JoinStatus:
        with self._seats_lock:
            code_hash, request = self.registry.prepare_redeem(
                invite, credential_hash, computer
            )
            try:
                self._writer.seats.redeem_invite(
                    code_hash, request, now=self._wall_clock()
                )
            except InvalidRecord as exc:
                raise InviteError(str(exc)) from exc
            return self.registry.commit_redeem(code_hash, request)

    def _request_reset_sync(self, saga_id: str, seat_id: str, credential: str) -> str:
        with self._seats_lock:
            computer_id, saved = self.registry.check_reset_request(
                saga_id, seat_id, credential
            )
            self._writer.seats.save_passcode_request(saved)
            self.registry.commit_reset_request(seat_id)
            return computer_id

    def _finish_sign_in_sync(self, challenge: Challenge, proof: str) -> SeatState:
        with self._seats_lock:
            seen_at = self._wall_clock()
            seat_state = self.registry.finish_sign_in(challenge, proof)
            try:
                self._writer.seats.record_sign_in(
                    challenge.computer_id,
                    challenge.seat_id,
                    host_pin=self.registry.pin,
                    seen_at=seen_at,
                )
            except StoreError, RuntimeError:
                log.exception("Failed to record sign-in for %s.", challenge.seat_id)
            return seat_state

    def _change_passcode_sync(
        self,
        session: _Session,
        challenge: Challenge,
        proof: str,
        passcode: Passcode,
    ) -> None:
        def _advance_generation(generation: int) -> None:
            session.generation = generation

        with self._seats_lock:
            changed_seat, changed_computer, old_digest = (
                self.registry.verify_passcode_change(challenge, proof, passcode)
            )
            try:
                self._writer.seats.change_passcode(
                    changed_seat,
                    computer_id=changed_computer,
                    host_pin=self.registry.pin,
                    expected_digest=old_digest,
                    salt=passcode.salt,
                    digest=passcode.digest,
                )
            except InvalidRecord as exc:
                raise InviteError(str(exc)) from exc
            self.registry.commit_passcode_change(
                changed_computer,
                passcode,
                expected_generation=challenge.generation,
                on_committed=_advance_generation,
            )

    async def _dispatch_pre_auth(self, session: _Session, msg: ClientMessage) -> None:
        match msg:
            case RedeemInviteMsg():
                try:
                    status = await asyncio.to_thread(
                        self._redeem_invite_sync,
                        msg.invite,
                        msg.credential_hash,
                        msg.computer,
                    )
                except InviteError as exc:
                    await self._audit_off_loop("redeem_invite", None, "refused")
                    raise _refusal(exc, "invalid_invite") from exc
                await self._audit_off_loop(
                    "redeem_invite",
                    status.seat_id,
                    status.state,
                    computer_id=status.computer_id,
                )
                await self._send_safe(session, JoinStatusMsg.of(status))
            case GetJoinStatusMsg():
                try:
                    status = self.registry.join_status(msg.saga_id, msg.credential)
                except InviteError as exc:
                    raise _refusal(exc, "unauthenticated") from exc
                await self._send_safe(session, JoinStatusMsg.of(status))
            case HelloMsg():
                session.challenge = None
                try:
                    session.challenge = self.registry.start_sign_in(
                        msg.saga_id, msg.seat_id, msg.credential
                    )
                except InviteError as exc:
                    await self._audit_off_loop("sign_in", msg.seat_id, "refused")
                    raise _refusal(exc, "unauthenticated") from exc
                await self._send_safe(session, ChallengeMsg.of(session.challenge))
            case ProveMsg():
                await self._handle_prove(session, msg)
            case RequestResetMsg():
                try:
                    computer_id = await asyncio.to_thread(
                        self._request_reset_sync,
                        msg.saga_id,
                        msg.seat_id,
                        msg.credential,
                    )
                except InviteError as exc:
                    await self._audit_off_loop("request_reset", msg.seat_id, "refused")
                    raise _refusal(exc, "unauthenticated") from exc
                await self._audit_off_loop(
                    "request_reset", msg.seat_id, "ok", computer_id=computer_id
                )
                await self._send_safe(session, ResetRequestedMsg())
            case _:
                raise WireProtocolError("unauthenticated", "Sign in first.")

    async def _handle_prove(self, session: _Session, msg: ProveMsg) -> None:
        challenge, session.challenge = session.challenge, None
        if challenge is None:
            raise WireProtocolError("unauthenticated", "Sign-in has not started.")
        computer_id, seat_id = challenge.computer_id, challenge.seat_id
        try:
            seat_state = await asyncio.to_thread(
                self._finish_sign_in_sync, challenge, msg.proof
            )
        except InviteError as exc:
            await self._audit_off_loop(
                "sign_in", seat_id, "refused", computer_id=computer_id
            )
            raise _refusal(exc, "unauthenticated") from exc
        await self._audit_off_loop("sign_in", seat_id, "ok", computer_id=computer_id)
        session.computer_id = computer_id
        session.generation = seat_state.generation
        session.seat_id = seat_id
        try:
            await self._welcome(session, seat_id)
        except StoreError:
            log.exception("Failed to read seat view for %s.", seat_id)
            session.seat_id = None
            await self._send_error(session, "unavailable", "Saga cannot be read.")

    async def _welcome(self, session: _Session, seat_id: str) -> None:
        """Send the seat its first view, and the role it is for."""
        await self._send_view(
            session,
            lambda role, wire: WelcomeMsg(seat_id=seat_id, role=role, view=wire),
        )

    async def _send_view(
        self,
        session: _Session,
        message: Callable[[Role, WireSeatView], WelcomeMsg | ViewMsg],
    ) -> None:
        """Send `message` of the seat's view, for the role it has as that is
        sent. StoreError if the saga can't be read."""
        assert session.seat_id is not None
        async with session.view_lock:
            while state := self._live_state(session):
                read = await self._in_worker(
                    partial(self._read_view, session.seat_id, state.role)
                )
                sent = message(state.role, read.wire)
                if await self._send_safe(session, sent, require_role=state.role):
                    session.last_view = read.view
                    session.last_catalog = read.catalog
                    session.last_names = read.names
                    if isinstance(sent, WelcomeMsg):
                        session.role = sent.role
                    return
                if session.closed:
                    return
        await self._end_session(session)

    async def _handle_passcode_change(
        self, session: _Session, msg: PasscodeMessage
    ) -> None:
        """A refusal leaves the seat signed in, and is no strike against it."""
        seat_id, computer_id = session.seat_id, session.computer_id
        challenge, session.challenge = session.challenge, None
        try:
            if isinstance(msg, StartPasscodeChangeMsg):
                session.challenge = self.registry.start_passcode_change(
                    computer_id, session.generation
                )
                await self._send_safe(
                    session, ChallengeMsg.of(session.challenge, msg.request_id)
                )
                return
            if challenge is None:
                raise InviteError("The passcode change has not started.")
            new_passcode = Passcode(msg.salt, msg.digest)
            await asyncio.to_thread(
                self._change_passcode_sync,
                session,
                challenge,
                msg.proof,
                new_passcode,
            )
        except InviteError as exc:
            await self._audit_off_loop(
                "change_passcode", seat_id, "refused", computer_id=computer_id
            )
            refused = _refusal(exc, "unauthenticated")
            await self._send_safe(session, ErrorServerMsg.of(refused, msg.request_id))
            return
        self._schedule_end_sessions()
        await self._audit_off_loop(
            "change_passcode", seat_id, "ok", computer_id=computer_id
        )
        await self._send_safe(session, PasscodeChangedMsg(request_id=msg.request_id))

    async def _serve_picture(
        self, session: _Session, msg: GetPictureMsg, role: Role
    ) -> None:
        assert session.seat_id is not None
        read = partial(self._read_picture, session.seat_id, role, msg.name)
        try:
            data = await self._in_worker(read)
        except StoreError:
            log.exception("Failed to read picture for %s.", session.seat_id)
            data = None
        if data is None:
            await self._send_safe(
                session,
                PictureErrorMsg(
                    request_id=msg.request_id, message="Picture not available."
                ),
                require_role=role,
            )
            return
        await self._send_safe(
            session,
            PictureMsg(
                request_id=msg.request_id,
                name=msg.name,
                data_b64=data,
            ),
            require_role=role,
        )

    def _read_picture(self, seat_id: str, role: Role, name: str) -> str | None:
        """A Picture the seat's view shows, in base64; None for any other. For
        the worker alone."""
        if name not in self._read_view(seat_id, role).view.pictures:
            return None
        assert self._reader is not None
        data = self._reader.picture(name)
        return None if data is None else base64.b64encode(data).decode("ascii")

    async def _take_picture(
        self, session: _Session, msg: SetPortraitMsg | PortraitPartMsg, admission: int
    ) -> None:
        """Take a picture a piece at a time, and hand the writer the whole. One
        that may not be kept is refused at its head, before the rest is sent."""
        name = msg.request_id
        if isinstance(msg, SetPortraitMsg):
            upload = session.upload = Upload(msg)
            refused = await self._in_worker(partial(self._let_in, session, msg))
            if refused is not None:
                session.upload = None
                await self._answer_piece(session, _result_message(name, refused), msg)
                return
        elif (upload := session.upload) is not None and upload.takes(msg):
            upload.add(msg)
        else:
            gone = _result_message(name, _NOT_BEING_SENT)
            await self._answer_piece(session, gone, msg)
            return
        if not upload.is_open:
            await self._say_role_changed(session, name)
        elif (whole := upload.whole(name)) is not None:
            session.upload = None
            if not whole.size:
                await self._start_command(session, whole, admission)
            elif await self._has_room(session, name):
                session.in_flight += 1
                self._keep(
                    session,
                    self.loop.create_task(self._copy(session, whole, admission)),
                )
        else:
            await self._answer_piece(session, PortraitWantedMsg(request_id=name), msg)

    async def _copy(
        self, session: _Session, whole: SetPortraitMsg, admission: int
    ) -> None:
        """Hand the writer `whole` with the host's own copy of its picture, so that
        nothing else a seat's file holds is kept or reaches another player. Its
        connection goes on meanwhile, and ends this if it closes. `whole` is
        already counted among those unanswered."""
        copied = await self._copied(whole)
        state = self._live_state(session)
        same_role = state is not None and state.role == whole.as_role
        if same_role and not isinstance(copied, Refused):
            await self._start_counted(session, copied, admission)
            return
        session.in_flight -= 1
        if same_role and isinstance(copied, Refused):
            try:
                await self._audit_off_loop(
                    whole.type,
                    session.seat_id,
                    copied.reason,
                    computer_id=session.computer_id,
                )
            except OSError:
                log.exception("A seat's %s isn't in the audit log.", whole.type)
                # In a task of its own, since closing cancels this one.
                self._spawn(self._close_session(session))
                return
            answer = _result_message(whole.request_id, copied)
            if await self._send_safe(session, answer, require_role=whole.as_role):
                return
        await self._say_role_changed(session, whole.request_id)

    async def _copied(self, whole: SetPortraitMsg) -> SetPortraitMsg | Refused:
        kind = opened_kind(suffix_for("portraits", whole.piece, whole.size))
        if self._fresh_copy is None or kind is None:
            return _NOT_COPIED
        drawing = self._copier.submit(self._fresh_copy, whole.piece, kind)
        try:
            copy = await asyncio.wrap_future(drawing)
        except ValueError as error:
            return Refused("invalid", str(error))
        except Exception:  # never leave a seat hanging without a reply
            log.exception("A seat's picture couldn't be copied.")
            return _NOT_COPIED
        if len(copy) > KINDS["portraits"].cap:
            return _COPY_TOO_LARGE
        return whole.model_copy(update={"size": len(copy), "piece": copy})

    async def _answer_piece(
        self,
        session: _Session,
        answer: ServerMessage,
        msg: SetPortraitMsg | PortraitPartMsg,
    ) -> None:
        """Send `answer` to a seat still in the role it asked in. For any other,
        give up its picture."""
        if not await self._send_safe(session, answer, require_role=msg.as_role):
            session.drop_upload()
            await self._say_role_changed(session, msg.request_id)

    async def _say_role_changed(self, session: _Session, request_id: str) -> None:
        """Nothing to a closed seat, which is told that it is closed."""
        if self._live_state(session) is not None:
            await self._send_safe(session, _result_message(request_id, _ROLE_CHANGED))

    def _let_in(self, session: _Session, head: SetPortraitMsg) -> Refused | None:
        """Why the picture `head` begins may not be kept, which goes in the audit
        log; else its size is counted against its seat's. For the worker alone."""
        assert session.seat_id is not None
        refused = self._why_not_kept(session, session.seat_id, head)
        if refused is None:
            self._pictures_sent[session.seat_id] += head.size
        else:
            self._audit(
                head.type,
                session.seat_id,
                refused.reason,
                computer_id=session.computer_id,
            )
        return refused

    def _why_not_kept(
        self, session: _Session, seat_id: str, head: SetPortraitMsg
    ) -> Refused | None:
        assert self._reader is not None
        if self._live_state(session) is None:
            return Refused("revoked", "That seat has been closed.")
        refused = self._writer.would_refuse(
            build_portrait(head, seat_id), self._reader, expected_role=head.as_role
        )
        if refused is not None or not head.size:
            return refused
        try:
            suffix = suffix_for("portraits", head.piece, head.size)
        except InvalidRecord as error:
            return Refused("invalid", str(error))
        if self._fresh_copy is None:
            return _NO_PICTURES
        if opened_kind(suffix) is None:
            return _NOT_OPENED
        sent = self._pictures_sent[seat_id] + head.size
        return _SENT_ENOUGH if sent > self._limits.max_pictures_sent else None

    async def _answer_question(self, session: _Session, msg: QuestionMessage) -> None:
        answer, book_codes = await self._in_worker(
            partial(self._ask_writer, session, msg)
        )
        await self._send_safe(
            session,
            _question_message(msg, answer, book_codes),
            require_role=msg.as_role,
        )

    def _ask_writer(
        self, session: _Session, msg: QuestionMessage
    ) -> tuple[BotchDice | tuple[Check, ...] | Refused, BookCodes]:
        """The writer's answer and its active book codes, read from the saga as
        it is now. For the worker alone."""
        assert self._reader is not None and session.seat_id is not None
        seat_id = session.seat_id
        if self._live_state(session) is None:
            return Refused("revoked", "That seat has been closed."), SHIPPED_CODES
        with self._reader.snapshot():
            book_codes = self._writer.catalog_for(self._reader).codes
            match msg:
                case BaseBotchDiceMsg():
                    answer: BotchDice | tuple[Check, ...] | Refused = (
                        self._writer.base_botch_dice(
                            build_roll(msg.roll, seat_id),
                            self._reader,
                            expected_role=msg.as_role,
                        )
                    )
                case CreationChecklistMsg():
                    answer = self._writer.creation_checklist(
                        build_finish(msg, seat_id),
                        self._reader,
                        expected_role=msg.as_role,
                    )
        return answer, book_codes

    async def _start_command(
        self, session: _Session, msg: CommandMessage, admission: int
    ) -> None:
        if await self._has_room(session, msg.request_id):
            session.in_flight += 1
            await self._start_counted(session, msg, admission)

    async def _start_counted(
        self, session: _Session, msg: CommandMessage, admission: int
    ) -> None:
        """Start a Command already counted among its seat's unanswered ones."""
        assert session.seat_id is not None
        command = build_command(msg, session.seat_id)
        asked = _HandedOver(msg.type, msg.as_role, admission)
        future, entered = await self._hand_over(session, command, asked)
        task = self.loop.create_task(
            self._finish_command(session, msg, command.discloses, future, entered)
        )
        self._keep(session, task)

    def _keep(self, session: _Session, task: asyncio.Task[None]) -> None:
        """Hold a task of a connection's, to be ended with it."""
        session.command_tasks.add(task)
        task.add_done_callback(session.command_tasks.discard)

    async def _has_room(self, session: _Session, request_id: str) -> bool:
        """Whether a seat may have another Command answered. It is told if not."""
        if session.in_flight < self._max_in_flight:
            return True
        await self._send_error(
            session,
            "rate_limited",
            "Too many unanswered commands.",
            request_id=request_id,
        )
        return False

    async def _hand_over(
        self, session: _Session, command: Request, asked: _HandedOver
    ) -> tuple[Future[Result], Future[None]]:
        """Give the writer a seat's Command: its result, and when that is in
        the audit log."""
        assert session.seat_id is not None
        try:
            future = self._writer.submit(
                command,
                expected_admission=asked.admission,
                expected_role=asked.role,
            )
        except RuntimeError:
            future: Future[Result] = Future()
            future.set_result(Refused("revoked", "The host is closing."))
        # On the answer itself, since closing the connection ends the task that
        # waits for it and the Command may still be applied. Added by the
        # worker, since an answer already there is entered by whoever adds it.
        entered: Future[None] = Future()
        enter = partial(
            self._audit_answer,
            session.seat_id,
            session.computer_id,
            asked.name,
            entered,
        )
        await self._in_worker(partial(future.add_done_callback, enter))
        return future, entered

    async def _result_of(
        self,
        session: _Session,
        name: str,
        future: Future[Result],
        entered: Future[None],
    ) -> Result | None:
        """A Command's result, once it is in the audit log. None if it can't be
        entered, which ends the connection unanswered."""
        try:
            result = await asyncio.wrap_future(future)
        except Exception:  # never leave a seat hanging without a reply
            log.exception("Unexpected error executing seat command %s.", name)
            result = Refused("invalid", "The command could not be completed.")
        try:
            await asyncio.shield(asyncio.wrap_future(entered))
        except Exception:
            log.exception("A seat's %s isn't in the audit log.", name)
            # In a task of its own, since closing cancels one that asks here.
            self._spawn(self._close_session(session))
            return None
        return result

    async def _serve_page(
        self, session: _Session, msg: PageMsg, admission: int
    ) -> None:
        """Answer about a page or a form. What a form's answers come to is sent
        to the writer first, and nothing else the seat asks is read until then."""
        assert session.seat_id is not None
        viewer = Viewer(session.seat_id, msg.as_role)
        if session.pages is None or session.pages.viewer != viewer:
            session.pages = SeatPages(viewer)
        pages, applied = session.pages, False
        step: Callable[[Look], page_asks.Answering | ToSend] = partial(
            pages.answer, asking=msg.asking, request_id=msg.request_id
        )
        slow = isinstance(msg.asking, DiaryAsk)
        try:
            while True:
                read = partial(self._read_page, pages, msg, step)
                found = await (
                    self._in_turn(session, msg.as_role, read)
                    if slow
                    else self._in_worker(read)
                )
                if not isinstance(found, ToSend):
                    break
                result = await self._send_built(session, msg, found.command, admission)
                if result is None:
                    return
                # Reading back a lost roll is applied too, but makes nothing.
                changes = isinstance(msg.asking, page_asks.CHANGES)
                applied = changes and isinstance(result, Applied)
                live = self._live_state(session)
                if live is None or live.role != msg.as_role:
                    break
                step = partial(found.then, result)
        except StoreError:
            log.exception("Failed to read a page for %s.", session.seat_id)
            found = (
                _page_message(msg, page_asks.Made())
                if applied
                else ErrorServerMsg(
                    code="unavailable",
                    message="Saga cannot be read.",
                    request_id=msg.request_id,
                )
            )
        except ValueError, KeyError:
            # An answer that fits its field may still name nothing its form has.
            log.exception("A question of %s's made no sense.", session.seat_id)
            made = page_asks.Made() if applied else _turned_down(_NO_SENSE)
            found = _page_message(msg, made)
        sent = not isinstance(found, ToSend | None) and await self._send_safe(
            session, found, require_role=msg.as_role
        )
        if not sent and self._live_state(session) is not None:
            blind = page_asks.Made() if applied else _turned_down(_ROLE_CHANGED)
            await self._send_safe(session, _page_message(msg, blind))

    async def _in_turn[A](
        self, session: _Session, role: Role, read: Callable[[], A]
    ) -> A | None:
        """What `read` finds in the worker, once the seat has rested from its
        read before, so that none keeps the worker from the others. None if the
        connection has closed or lost `role` meanwhile, with nothing read."""
        assert session.seat_id is not None
        seat_id = session.seat_id

        def timed() -> A:
            began = time.perf_counter()
            try:
                return read()
            finally:
                ended = time.perf_counter()
                self._diary_rests[seat_id] = ended + _RESTS * (ended - began)

        async with self._diary_turns[seat_id]:
            rests = self._diary_rests.get(seat_id, 0.0) - time.perf_counter()
            await asyncio.sleep(max(0.0, rests))
            live = self._live_state(session)
            if session.closed or live is None or live.role != role:
                return None
            return await self._in_worker(timed)

    def _read_page(
        self,
        pages: SeatPages,
        msg: PageMsg,
        step: Callable[[Look], page_asks.Answering | ToSend],
    ) -> PageAnswerMsg | ToSend:
        """What `step` finds in the saga as it is now. For the worker alone."""
        assert self._reader is not None
        with self._reader.snapshot():
            catalog = self._writer.catalog_for(self._reader)
            found = step(Look(self._reader, pages.viewer, catalog))
        return (
            found
            if isinstance(found, ToSend)
            else _page_message(msg, found, pages.keep)
        )

    async def _send_built(
        self, session: _Session, msg: PageMsg, command: Request, admission: int
    ) -> Result | None:
        """The writer's answer to what a form's answers came to; None once the
        connection is to end."""
        assert session.seat_id is not None
        name = re.sub(r"(?<!^)(?=[A-Z])", "_", type(command).__name__).lower()
        if isinstance(command, _CREATES) and not self._create_limiter.allow(
            session.seat_id
        ):
            await self._audit_off_loop(
                name, session.seat_id, "rate_limited", computer_id=session.computer_id
            )
            return Refused("invalid", "Too many new records.")
        asked = _HandedOver(name, msg.as_role, admission)
        future, entered = await self._hand_over(session, command, asked)
        return await self._result_of(session, name, future, entered)

    def _audit_answer(
        self,
        seat_id: str,
        computer_id: str,
        asked: str,
        entered: Future[None],
        future: Future[Result],
    ) -> None:
        """Enter a Command's answer in the audit log, on whichever thread it is
        ready, then finish `entered`, with the error if it can't be written.
        One cancelled was never applied."""
        if future.cancelled():
            return
        records: tuple[str, ...] = ()
        if future.exception() is not None:
            outcome = "invalid"
        else:
            match future.result():
                case Applied(event=event):
                    outcome = "applied"
                    if event is not None:
                        records = tuple(sorted(event.records))
                case NeedsConfirmation():
                    outcome = "needs_confirmation"
                case Refused(reason=reason):
                    outcome = reason
        try:
            self._audit(asked, seat_id, outcome, records, computer_id=computer_id)
        except BaseException as exc:
            entered.set_exception(exc)
            raise
        entered.set_result(None)

    async def _finish_command(
        self,
        session: _Session,
        msg: CommandMessage,
        discloses: bool,
        future: Future[Result],
        entered: Future[None],
    ) -> None:
        """Answer a Command, unless its connection is to end."""
        try:
            result = await self._result_of(session, msg.type, future, entered)
        except asyncio.CancelledError:
            return
        finally:
            session.in_flight -= 1
        if result is None:
            return
        await self._send_safe(
            session,
            _result_message(msg.request_id, result),
            # The seat may not be able to read what the answer is about in the
            # role it has been given since.
            require_role=msg.as_role if discloses else None,
        )


def _frames(message: ServerMessage, chunk_id: str) -> list[bytes]:
    return chunk_server_message(
        encode_server_message(message), chunk_id=chunk_id, max_bytes=MAX_MESSAGE
    )


def _refusal(refused: InviteError, otherwise: ErrorCode) -> WireProtocolError:
    """What a computer is told of `refused`. Only how long it is locked out,
    that its passcode changed and that another saga is open have a code of
    their own."""
    match refused:
        case LockedOut():
            return WireProtocolError(
                "locked", str(refused), wait_seconds=refused.wait_seconds
            )
        case PasscodeChanged():
            return WireProtocolError("signed_out", str(refused))
        case OtherSaga():
            return WireProtocolError("other_saga", str(refused))
        case _:
            return WireProtocolError(otherwise, str(refused))


def _question_message(
    msg: QuestionMessage,
    answer: BotchDice | tuple[Check, ...] | Refused,
    book_codes: BookCodes,
) -> ServerMessage:
    match answer:
        case Refused():
            refused = (
                BotchDiceRefusedMsg
                if isinstance(msg, BaseBotchDiceMsg)
                else ChecklistRefusedMsg
            )
            return refused(
                request_id=msg.request_id, reason=answer.reason, words=answer.words
            )
        case BotchDice():
            return BotchDiceMsg(
                request_id=msg.request_id,
                lines=[LineMsg.of(line, book_codes) for line in answer.lines],
                can_botch=answer.can_botch,
            )
        case _:
            return ChecklistMsg(
                request_id=msg.request_id,
                checks=[CheckMsg.of(check, book_codes) for check in answer],
            )


def _page_message(
    msg: PageMsg, answer: page_asks.Answering, keep: Keep = page_asks.no_form
) -> PageAnswerMsg:
    held = msg.asking.held if isinstance(msg.asking, page_asks.AskForm) else ()
    said, listings = page_asks.write_answer(answer, keep, held)
    return PageAnswerMsg(request_id=msg.request_id, answer=said, listings=listings)


def _turned_down(refused: Refused) -> page_asks.TurnedDown:
    return page_asks.TurnedDown(reason=refused.reason, words=refused.words)


def _check_messages(
    checks: tuple[Check, ...], book_codes: BookCodes
) -> list[CheckMsg] | None:
    return [CheckMsg.of(check, book_codes) for check in checks] or None


def _result_message(request_id: str, result: Result) -> ServerMessage:
    match result:
        case Applied():
            rolls = (
                [
                    RollSummary.of(roll, roll_id, result.book_codes)
                    for roll, roll_id in zip(result.rolls, result.roll_ids, strict=True)
                ]
                if result.rolls
                else None
            )
            return CommandAppliedMsg(
                request_id=request_id,
                change_counter=(
                    result.event.change_counter if result.event is not None else None
                ),
                created_id=result.created_id,
                rolls=rolls,
                checks=_check_messages(result.checks, result.book_codes),
                move=MoveMsg.of(result.move) if result.move is not None else None,
            )
        case NeedsConfirmation():
            return CommandNeedsConfirmationMsg(
                request_id=request_id,
                change_counter=result.change_counter,
                changed_records=list(result.changed_records),
                saga_changed=result.saga_changed,
                words=result.words,
            )
        case Refused():
            return CommandRefusedMsg(
                request_id=request_id,
                reason=result.reason,
                words=result.words,
                checks=_check_messages(result.checks, result.book_codes),
            )
