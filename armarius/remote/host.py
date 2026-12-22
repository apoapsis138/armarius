"""In-process Remote seat host on a dedicated asyncio thread (ADR 0048).

Pattern: Ports and Adapters. `remote/secure.py`'s `Wire` Protocol is the
transport port; this module runs an asyncio event loop on its own thread
(never touching Qt), enforces `Limits`, completes TLS 1.3 and sign-in,
decodes seat requests through pydantic, submits Commands to `SingleWriter`,
serves `seat_view` from a read-only `SagaReader`, and pushes filtered view
updates when the saga changes.
"""

from __future__ import annotations

import asyncio
import base64
import ipaddress
import itertools
import logging
import socket
import threading
import time
from collections.abc import Callable, Coroutine
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from ..commands import (
    Applied,
    ChangeEvent,
    NeedsConfirmation,
    Refused,
    Result,
    SingleWriter,
)
from ..seats import Role, SeatView, Viewer, seat_view
from ..store import SagaReader, StoreError
from .identity import HostIdentity
from .invites import InviteError, SeatRegistry
from .limits import MAX_KEYS, ConnectionGate, Limits, RateLimiter
from .protocol import (
    ClientMessage,
    CommandMessage,
    ErrorCode,
    GetPictureMsg,
    GetViewMsg,
    HelloMsg,
    ProveMsg,
    RedeemInviteMsg,
    RequestResetMsg,
    WireProtocolError,
    build_command,
    decode_client_message,
    encode_server_message,
    serialize_seat_view,
)
from .secure import (
    MAX_FRAME,
    MAX_MESSAGE,
    ChannelClosed,
    ChannelError,
    SecureChannel,
    Wire,
    server_context,
)

log = logging.getLogger(__name__)


def client_peer_key(remote: str, forwarded_for: str | None = None) -> str:
    """Address key for rate and connection limits: the last `X-Forwarded-For`
    entry (added by the tunnel) when present, with IPv6 bucketed by /64."""
    raw = remote
    if forwarded_for:
        parts = [part.strip() for part in forwarded_for.split(",") if part.strip()]
        if parts:
            raw = parts[-1]
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError:
        return raw
    if isinstance(addr, ipaddress.IPv6Address):
        return str(ipaddress.IPv6Network(f"{addr}/64", strict=False))
    return str(addr)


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
    role: Role | None = None
    generation: int | None = None
    admission: int | None = None
    challenge_seat: str | None = None
    challenge_nonce: str | None = None
    strikes: int = 0
    in_flight: int = 0
    last_view: SeatView | None = None
    closed: bool = False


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
        max_in_flight: int = 8,
    ) -> None:
        limits = Limits() if limits is None else limits
        self._writer = writer
        self._saga_path = saga_path.resolve()
        self._limits = limits
        self._clock = clock
        self._max_in_flight = max_in_flight
        self._tls_context = server_context(identity)
        self.registry = SeatRegistry(identity.pin, clock=clock)
        self._gate = ConnectionGate(limits.max_connections, limits.max_per_address)
        self._connect_limiter = RateLimiter(
            limits.connects_per_window, limits.window, clock, max_keys=MAX_KEYS
        )
        self._message_limiter = RateLimiter(
            limits.messages_per_window, limits.window, clock
        )
        self._sessions: set[_Session] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._conn_ids = itertools.count(1)
        self._view_cache: dict[tuple[str, Role, int], SeatView] = {}
        self._reader: SagaReader | None = None
        self._runner: web.AppRunner | None = None
        self._stopping = False

        ready: Future[asyncio.AbstractEventLoop] = Future()
        self._thread = threading.Thread(
            target=self._run_loop, args=(ready,), name="remote-host", daemon=True
        )
        self._thread.start()
        self.loop = ready.result(timeout=10)
        self._writer.on_change(self._on_writer_change)

    def _run_loop(self, ready: Future[asyncio.AbstractEventLoop]) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            self._reader = SagaReader.open(self._saga_path)
        except BaseException as exc:  # noqa: BLE001 - propagated to constructor
            loop.close()
            ready.set_exception(exc)
            return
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
            if self._runner is not None:
                loop.run_until_complete(self._runner.cleanup())
                self._runner = None
            reader = self._reader
            self._reader = None
            reader.close()
            loop.close()

    def issue_invite(self, seat_id: str, role: Role, address: str) -> str:
        return self.registry.issue_invite(seat_id, role, address)

    def approve_seat(self, seat_id: str) -> str:
        """Approve a pending seat, replace any earlier admission for `seat_id`
        so an old device's queued Commands cannot apply, and return its
        one-time Device credential."""
        credential, role = self.registry.approve(seat_id)
        self._writer.revoke(seat_id)
        admission = self._writer.admit(seat_id, role)
        self.registry.bind_admission(seat_id, admission)
        if not self._stopping:
            self.loop.call_soon_threadsafe(self._schedule_close_seat, seat_id)
        return credential

    def set_role(self, seat_id: str, role: Role) -> None:
        """Change a seat's role and push its new view to active connections."""
        self.registry.set_role(seat_id, role)
        admission = self._writer.admit(seat_id, role)
        self.registry.bind_admission(seat_id, admission)
        if not self._stopping:
            self.loop.call_soon_threadsafe(self._schedule_role_update, seat_id)

    def revoke_seat(self, seat_id: str) -> None:
        """Revoke a seat on the writer and registry and close its connections."""
        self._writer.revoke(seat_id)
        self.registry.revoke(seat_id)
        if not self._stopping:
            self.loop.call_soon_threadsafe(self._schedule_close_seat, seat_id)

    def accept_wire(self, wire: Wire, peer: str = "127.0.0.1") -> Future[None]:
        """Accept one connection over any `Wire` implementation on the host loop."""
        if self._stopping:
            raise RuntimeError("The remote host is stopped.")
        return asyncio.run_coroutine_threadsafe(
            self._handle_wire(wire, peer), self.loop
        )

    def start_websocket(self, host: str = "127.0.0.1", port: int = 0) -> int:
        """Start a localhost-only WebSocket listener behind `Wire`; returns the
        bound port. Refuses any non-loopback bind address."""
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
            app.router.add_get("/ws", self._ws_handler)
            runner = web.AppRunner(app)
            await runner.setup()
            family = socket.AF_INET6 if addr.version == 6 else socket.AF_INET
            sock = socket.socket(family, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, port))
            bound_port = int(sock.getsockname()[1])
            site = web.SockSite(runner, sock)
            await site.start()
            self._runner = runner
            return bound_port

        return asyncio.run_coroutine_threadsafe(_start(), self.loop).result(timeout=10)

    async def _ws_handler(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(max_msg_size=MAX_FRAME)
        await ws.prepare(request)
        peer = client_peer_key(
            request.remote or "127.0.0.1", request.headers.get("X-Forwarded-For")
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
            self.loop.call_soon_threadsafe(self._schedule_broadcast)

    def _schedule_broadcast(self) -> None:
        self._spawn(self._broadcast_views())

    def _schedule_role_update(self, seat_id: str) -> None:
        self._spawn(self._push_role_update(seat_id))

    def _schedule_close_seat(self, seat_id: str) -> None:
        self._spawn(self._close_seat_sessions(seat_id))

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        task: asyncio.Task[None] = self.loop.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _current_view(self, seat_id: str, role: Role) -> SeatView:
        assert self._reader is not None
        with self._reader.snapshot():
            counter = self._reader.change_counter
            key = (seat_id, role, counter)
            cached = self._view_cache.get(key)
            if cached is not None:
                return cached
            view = seat_view(self._reader, Viewer(seat_id, role))
        if len(self._view_cache) > 64:
            self._view_cache.clear()
        self._view_cache[(seat_id, role, view.change_counter)] = view
        return view

    async def _broadcast_views(self) -> None:
        for session in tuple(self._sessions):
            if session.closed or session.seat_id is None or session.role is None:
                continue
            state = self.registry.current_state(session.seat_id)
            if state is None or state.generation != session.generation:
                await self._close_session(session)
                continue
            try:
                await self._push_view_if_changed(session, state.role)
            except StoreError:
                log.exception("Failed to build seat view for %s.", session.seat_id)

    async def _push_role_update(self, seat_id: str) -> None:
        state = self.registry.current_state(seat_id)
        for session in tuple(self._sessions):
            if session.closed or session.seat_id != seat_id:
                continue
            if state is None or state.generation != session.generation:
                await self._close_session(session)
                continue
            try:
                view = self._current_view(seat_id, state.role)
            except StoreError:
                log.exception("Failed to build seat view for %s.", seat_id)
                continue
            session.role = state.role
            session.last_view = view
            await self._send_safe(
                session,
                {
                    "type": "view_update",
                    "role": state.role,
                    "view": serialize_seat_view(view),
                },
            )

    async def _close_seat_sessions(self, seat_id: str) -> None:
        for session in tuple(self._sessions):
            if session.seat_id == seat_id:
                await self._send_error(session, "revoked", "That seat has been closed.")
                await self._close_session(session)

    async def _push_view_if_changed(self, session: _Session, role: Role) -> None:
        assert session.seat_id is not None
        view = self._current_view(session.seat_id, role)
        prev = session.last_view
        if (
            prev is not None
            and session.role == role
            and replace(prev, change_counter=view.change_counter) == view
        ):
            return
        session.role = role
        session.last_view = view
        await self._send_safe(
            session, {"type": "view_update", "view": serialize_seat_view(view)}
        )

    async def _send_safe(self, session: _Session, payload: dict[str, Any]) -> None:
        if session.closed:
            return
        encoded = encode_server_message(payload)
        if len(encoded) > MAX_MESSAGE:
            log.warning(
                "Outbound message for %s exceeded MAX_MESSAGE.", session.seat_id
            )
            encoded = encode_server_message(
                {
                    "type": "error",
                    "code": "oversized",
                    "message": "Response exceeds the wire size limit.",
                }
            )
        try:
            async with session.send_lock:
                if not session.closed:
                    await session.channel.send(encoded)
        except ChannelError:
            await self._close_session(session)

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
            if not self._message_limiter.allow(session.conn_key):
                await self._send_error(session, "rate_limited", "Too many messages.")
                return
            try:
                msg = decode_client_message(raw, max_bytes=self._limits.max_message)
                await self._dispatch(session, msg)
            except WireProtocolError as exc:
                await self._send_error(session, exc.code, exc.message)
                session.strikes += 1
                if session.strikes >= self._limits.max_strikes:
                    return

    async def _send_error(
        self, session: _Session, code: ErrorCode, message: str
    ) -> None:
        await self._send_safe(
            session, {"type": "error", "code": code, "message": message}
        )

    async def _dispatch(self, session: _Session, msg: ClientMessage) -> None:
        if session.seat_id is None:
            await self._dispatch_pre_auth(session, msg)
            return
        state = self.registry.current_state(session.seat_id)
        if state is None or state.generation != session.generation:
            await self._send_error(session, "revoked", "That seat has been closed.")
            await self._close_session(session)
            return
        live_role = state.role
        match msg:
            case GetViewMsg():
                try:
                    view = self._current_view(session.seat_id, live_role)
                except StoreError:
                    log.exception("Failed to read seat view for %s.", session.seat_id)
                    await self._send_error(
                        session, "unavailable", "Saga cannot be read."
                    )
                    return
                session.role = live_role
                session.last_view = view
                await self._send_safe(
                    session,
                    {
                        "type": "view",
                        "request_id": msg.request_id,
                        "view": serialize_seat_view(view),
                    },
                )
            case GetPictureMsg():
                await self._serve_picture(session, msg, live_role)
            case RedeemInviteMsg() | HelloMsg() | ProveMsg() | RequestResetMsg():
                raise WireProtocolError(
                    "malformed", "Already signed in on this connection."
                )
            case _:
                declared_role = msg.as_role or session.role
                if declared_role != live_role or session.role != live_role:
                    refused = Refused(
                        "stale", "That seat's role has changed since it asked."
                    )
                    await self._send_safe(
                        session, _result_payload(msg.request_id, refused)
                    )
                    await self._push_role_update(session.seat_id)
                    return
                self._start_command(session, msg, live_role)

    async def _dispatch_pre_auth(self, session: _Session, msg: ClientMessage) -> None:
        match msg:
            case RedeemInviteMsg():
                try:
                    pending = self.registry.redeem_invite(
                        msg.invite, msg.passcode_salt, msg.passcode_digest
                    )
                except InviteError as exc:
                    raise WireProtocolError("invalid_invite", str(exc)) from exc
                await self._send_safe(
                    session,
                    {"type": "pending_approval", "seat_id": pending.seat_id},
                )
            case HelloMsg():
                session.challenge_seat = None
                session.challenge_nonce = None
                try:
                    salt, nonce = self.registry.start_sign_in(
                        msg.seat_id, msg.credential
                    )
                except InviteError as exc:
                    raise WireProtocolError("unauthenticated", str(exc)) from exc
                session.challenge_seat = msg.seat_id
                session.challenge_nonce = nonce
                await self._send_safe(
                    session, {"type": "challenge", "salt": salt, "nonce": nonce}
                )
            case ProveMsg():
                if session.challenge_seat is None or session.challenge_nonce is None:
                    raise WireProtocolError(
                        "unauthenticated", "Sign-in has not started."
                    )
                seat_id = session.challenge_seat
                nonce = session.challenge_nonce
                session.challenge_seat = None
                session.challenge_nonce = None
                try:
                    seat_state = self.registry.finish_sign_in(seat_id, nonce, msg.proof)
                except InviteError as exc:
                    raise WireProtocolError("unauthenticated", str(exc)) from exc
                session.seat_id = seat_id
                session.role = seat_state.role
                session.generation = seat_state.generation
                session.admission = seat_state.admission
                view = self._current_view(seat_id, seat_state.role)
                session.last_view = view
                await self._send_safe(
                    session,
                    {
                        "type": "welcome",
                        "seat_id": seat_id,
                        "role": seat_state.role,
                        "view": serialize_seat_view(view),
                    },
                )
            case RequestResetMsg():
                self.registry.request_reset(msg.seat_id)
                await self._send_safe(session, {"type": "reset_requested"})
            case _:
                raise WireProtocolError("unauthenticated", "Sign in first.")

    async def _serve_picture(
        self, session: _Session, msg: GetPictureMsg, role: Role
    ) -> None:
        assert session.seat_id is not None
        assert self._reader is not None
        try:
            view = self._current_view(session.seat_id, role)
            data = self._reader.picture(msg.name) if msg.name in view.pictures else None
        except StoreError:
            log.exception("Failed to read picture for %s.", session.seat_id)
            data = None
        if data is None:
            await self._send_safe(
                session,
                {
                    "type": "picture_error",
                    "request_id": msg.request_id,
                    "message": "Picture not available.",
                },
            )
            return
        await self._send_safe(
            session,
            {
                "type": "picture",
                "request_id": msg.request_id,
                "name": msg.name,
                "data_b64": base64.b64encode(data).decode("ascii"),
            },
        )

    def _start_command(
        self, session: _Session, msg: CommandMessage, role: Role
    ) -> None:
        assert session.seat_id is not None
        if session.in_flight >= self._max_in_flight:
            raise WireProtocolError("rate_limited", "Too many unanswered commands.")
        command = build_command(msg, session.seat_id)
        try:
            future = self._writer.submit(
                command,
                expected_admission=session.admission,
                expected_role=role,
            )
        except RuntimeError:
            future: Future[Result] = Future()
            future.set_result(Refused("revoked", "The host is closing."))
        session.in_flight += 1
        task = self.loop.create_task(
            self._finish_command(session, msg.request_id, future)
        )
        session.command_tasks.add(task)
        task.add_done_callback(session.command_tasks.discard)

    async def _finish_command(
        self, session: _Session, request_id: str, future: Future[Result]
    ) -> None:
        try:
            result = await asyncio.wrap_future(future)
        finally:
            session.in_flight -= 1
        await self._send_safe(session, _result_payload(request_id, result))


def _result_payload(request_id: str, result: Result) -> dict[str, Any]:
    match result:
        case Applied():
            payload: dict[str, Any] = {
                "type": "command_result",
                "request_id": request_id,
                "status": "applied",
                "change_counter": result.event.change_counter
                if result.event is not None
                else None,
            }
            if result.created_id is not None:
                payload["created_id"] = result.created_id
            if result.rolls:
                payload["rolls"] = [
                    {
                        "total": roll.total,
                        "botches": roll.botches,
                        "mode": roll.die.mode,
                    }
                    for roll in result.rolls
                ]
            return payload
        case NeedsConfirmation():
            return {
                "type": "command_result",
                "request_id": request_id,
                "status": "needs_confirmation",
                "change_counter": result.change_counter,
                "changed_records": list(result.changed_records),
                "saga_changed": result.saga_changed,
                "words": result.words,
            }
        case Refused():
            return {
                "type": "command_result",
                "request_id": request_id,
                "status": "refused",
                "reason": result.reason,
                "words": result.words,
            }
