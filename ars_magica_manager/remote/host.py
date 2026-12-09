"""The host's listener: a WebSocket on this computer that only a tunnel reaches.

It binds to the loopback address only, so nothing on the network (or the
internet) can connect to it directly; the storyguide's tunnel, running on
this computer, forwards players to it. It is off until something calls
`start`.

A connection goes through, in order: the limits (too many open, too many
recent), the secure handshake against a deadline, then a loop of messages,
each checked by the registry. The connection is closed after a few refused
messages, a long silence, or a flood. Anything that is not a WebSocket
request to `PATH` gets a plain 404.
"""

from __future__ import annotations

import asyncio
import ipaddress
import time
from collections.abc import Callable
from typing import cast

import aiohttp
from aiohttp import web

from .events import EVENTS
from .identity import HostIdentity
from .limits import MAX_KEYS, ConnectionGate, Limits, RateLimiter
from .picture_up import PART as PICTURE_PART
from .plan import PATH
from .protocol import (
    MessageSpec,
    Registry,
    Reply,
    Session,
    encode,
    member_registry,
    public_registry,
)
from .secure import (
    MAX_FRAME,
    ChannelClosed,
    ChannelError,
    SecureChannel,
    server_context,
)

__all__ = ["FORWARDED_HEADER", "PATH", "RemoteHost"]

#: A Player's events after a cursor (a Session, an entry number): the frames
#: to send, and where to go on from (events.poller).
Poll = Callable[[str, tuple[str, int]], tuple[list[Reply], tuple[str, int]]]

#: A tunnel puts the player's real address here; trusted only when told to.
FORWARDED_HEADER = "CF-Connecting-IP"


class _ServerWire:
    """A server-side WebSocket as a Wire."""

    def __init__(self, ws: web.WebSocketResponse) -> None:
        self._ws = ws

    async def send(self, data: bytes) -> None:
        await self._ws.send_bytes(data)

    async def receive(self) -> bytes:
        message = await self._ws.receive()
        if message.type != aiohttp.WSMsgType.BINARY:
            raise ChannelClosed("The connection ended.")
        return cast(bytes, message.data)


class RemoteHost:
    """The listener. One per hosted saga."""

    def __init__(
        self,
        identity: HostIdentity,
        registry: Registry | None = None,
        limits: Limits | None = None,
        *,
        members: Registry | None = None,
        trust_forwarded_address: bool = False,
        forwarded_header: str = FORWARDED_HEADER,
        events: Poll | None = None,
        events_every: float = 1.0,
    ) -> None:
        self._identity = identity
        #: Built once: making it writes and reads the key, which a burst of
        #: connections shouldn't each pay for.
        self._tls = server_context(identity)
        self._limits = limits or Limits()
        self._registry = registry or public_registry(self._limits.max_message)
        self._members = members or member_registry(self._limits.max_message)
        #: Signed-in connections by device, so a revoke can cut them.
        self._live: dict[str, set[web.WebSocketResponse]] = {}
        self._trust_forwarded = trust_forwarded_address
        self._forwarded_header = forwarded_header
        self._connects = RateLimiter(
            self._limits.connects_per_window, self._limits.window, max_keys=MAX_KEYS
        )
        self._gate = ConnectionGate(
            self._limits.max_connections, self._limits.max_per_address
        )
        self._runner: web.AppRunner | None = None
        self._counter = 0
        #: Where an events connection's entries come from, and how often it
        #: looks for new ones (ADR 0019); None: no events are sent.
        self._events = events
        self._events_every = events_every

    async def start(self, port: int = 0, host: str = "127.0.0.1") -> int:
        """Begin listening on the loopback address and return the port."""
        if not _is_loopback(host):
            raise ValueError("The remote listener binds to this computer only.")
        app = web.Application()
        app.router.add_get(PATH, self._serve)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, host, port)
        await site.start()
        self._runner = runner
        return int(runner.addresses[0][1])

    async def stop(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None

    async def disconnect(self, device_id: str) -> None:
        """Close every live connection a device has, at once."""
        for ws in list(self._live.get(device_id, ())):
            await ws.close()

    def registries(self) -> tuple[Registry, Registry]:
        """What the public door answers, and what a signed-in seat may send."""
        return self._registry, self._members

    def connected(self) -> list[str]:
        """The devices with a signed-in connection open now."""
        return [device_id for device_id, open_ in self._live.items() if open_]

    async def disconnect_all(self) -> None:
        """Close every signed-in connection."""
        for device_id in list(self._live):
            await self.disconnect(device_id)

    def _address(self, request: web.Request) -> str:
        if self._trust_forwarded:
            # A list header (X-Forwarded-For) may carry hops the player
            # wrote themselves; the last is the one the tunnel added.
            forwarded = request.headers.get(self._forwarded_header, "")
            last = forwarded.rsplit(",", 1)[-1].strip()
            if last:
                return _bucket(last[:64])
        return _bucket(request.remote or "unknown")

    async def _serve(self, request: web.Request) -> web.StreamResponse:
        if not web.WebSocketResponse().can_prepare(request).ok:
            return web.Response(status=404)
        address = self._address(request)
        if not self._connects.allow(address) or not self._gate.enter(address):
            return web.Response(status=429)
        try:
            ws = web.WebSocketResponse(max_msg_size=MAX_FRAME)
            await ws.prepare(request)
            self._counter += 1
            session = Session(label=f"c{self._counter}")
            try:
                await self._converse(ws, session)
            except ConnectionError, TimeoutError:
                pass  # the connection ended or stalled; nothing more to say
            finally:
                if session.device_id:
                    self._live.get(session.device_id, set()).discard(ws)
                for closing in session.on_close:
                    # Off the event loop: it may write to the Chronicle.
                    await asyncio.to_thread(closing)
                await ws.close()
            return ws
        finally:
            self._gate.leave(address)

    async def _converse(self, ws: web.WebSocketResponse, session: Session) -> None:
        limits = self._limits
        async with asyncio.timeout(limits.handshake_timeout):
            channel = await SecureChannel.accept(_ServerWire(ws), self._tls)
        pace = RateLimiter(limits.messages_per_window, limits.window)
        strikes = 0
        session.opened = time.monotonic()

        def paced(spec: MessageSpec | None) -> None:
            if spec is not None and spec.name == PICTURE_PART and session.unpaced:
                # A picture's own parts (picture_up.py), announced by its
                # head, whose size the sign-in's cap bounds: a big map
                # isn't cut off by a pace set for a table's talk.
                session.unpaced -= 1
            elif not pace.allow("messages"):
                raise ChannelError("Too many messages.")

        while True:
            async with asyncio.timeout(limits.idle_timeout):
                raw = await channel.receive()
            if session.player_id and not session.still_allowed():
                raise ChannelError("This sign-in has ended.")
            if (
                not session.player_id
                and time.monotonic() - session.opened > limits.sign_in_deadline
            ):
                # A connection that never signs in can't hold a place for
                # ever (redeeming and waiting for approval fit well inside).
                raise ChannelError("Too long without signing in.")
            signed_in = bool(session.player_id)
            registry = self._members if signed_in else self._registry
            proved = session.just_proved
            reply, acceptable = registry.handle(session, raw, paced)
            if signed_in and proved:
                session.just_proved = False  # it lasts one message only
            if session.player_id:
                self._live.setdefault(session.device_id, set()).add(ws)
            await channel.send(encode(reply))
            for part in reply.then:
                await channel.send(encode(part))
            if acceptable and reply.type == EVENTS and self._events is not None:
                # From here this connection only carries events, host to seat.
                cursor = (str(reply.body["session"]), int(reply.body["since"]))
                await self._send_events(channel, session, cursor)
                return
            if not acceptable:
                strikes += 1
                if strikes >= limits.max_strikes:
                    raise ChannelError("Too many refused messages.")

    async def _send_events(
        self, channel: SecureChannel, session: Session, cursor: tuple[str, int]
    ) -> None:
        """Send the seat each Chronicle entry its Player may see, as the
        file grows (Observer: the loop watches the file for the seat), until
        the seat closes the connection, sends anything at all (an events
        connection carries nothing else), or its sign-in ends."""
        poll = self._events
        assert poll is not None
        heard = asyncio.ensure_future(channel.receive())
        try:
            while not heard.done():
                if not session.still_allowed():
                    raise ChannelError("This sign-in has ended.")
                # Read off the event loop: the files may be large, and
                # other seats' messages go on meanwhile.
                frames, cursor = await asyncio.to_thread(
                    poll, session.player_id, cursor
                )
                for found in frames:
                    await channel.send(encode(found))
                await asyncio.wait({heard}, timeout=self._events_every)
        finally:
            heard.cancel()


def _bucket(address: str) -> str:
    """The key the limits count `address` under: an IPv6 address by its
    /64 network, which one person's connection hands out by the billion,
    so they can't take a fresh place with each; anything else as it is."""
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(found, ipaddress.IPv6Address) and not found.is_loopback:
        return str(ipaddress.ip_network(f"{found}/64", strict=False))
    return address


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
