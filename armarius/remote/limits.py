"""Limits on the public door: how many, how fast, how long, how many mistakes.

Each limit keeps one stranger, or one player with a broken app, from using
up the host. The clocks are passed in so tests need not wait.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    """The host's limits. The defaults suit a table of a few players."""

    #: Connections open at once, all addresses together.
    max_connections: int = 24
    #: Connections open at once from one address.
    max_per_address: int = 4
    #: New connections per address in `window` seconds.
    connects_per_window: int = 12
    #: Messages per connection in `window` seconds.
    messages_per_window: int = 60
    #: As above once it is signed in, with the pages it opens and the questions
    #: its forms ask counted too: a form asks again as each answer is given.
    reads_per_window: int = 300
    window: float = 60.0
    #: Seconds a new connection has to finish the secure handshake.
    handshake_timeout: float = 10.0
    #: Seconds a connection may stay silent before it is closed.
    idle_timeout: float = 120.0
    #: Seconds a connection may go on without signing in (redeeming an
    #: Invite and waiting for the storyguide's approval fit well inside).
    sign_in_deadline: float = 600.0
    #: Refused messages tolerated on one connection before it is closed.
    max_strikes: int = 3
    #: Bytes in one message, before encryption.
    max_message: int = 16 * 1024
    #: New records one seat may create in `window` seconds.
    max_creates_per_window: int = 30
    #: Bytes of Pictures taken from one seat while the host is open. One that is
    #: replaced stays on the host's disk.
    max_pictures_sent: int = 100 * 1024 * 1024


#: Keys the connection limiter tracks at once, at most; and how many keys
#: any limiter holds before it forgets the quiet ones.
MAX_KEYS = 1024


class RateLimiter:
    """At most `count` events per `window` seconds for each key (a sliding
    window). Once the table holds MAX_KEYS keys, the quiet ones are
    forgotten in one sweep at most once a window, so a flood can't make
    every event pay for a walk of the whole table.

    With `max_keys`, a new key that still finds the table full is refused,
    so a flood from many addresses can't push out the ones already counted
    (the connection limiter: a new address is turned away until a sweep
    makes room). Without it, a new key is always taken: a message's limiter
    is shared by every connection, and strangers filling it mustn't make a
    seated player wait; the door's own limits bound how many keys come."""

    def __init__(
        self,
        count: int,
        window: float,
        clock: Callable[[], float] = time.monotonic,
        *,
        max_keys: int | None = None,
    ) -> None:
        self._count = count
        self._window = window
        self._clock = clock
        self._max_keys = max_keys
        self._events: dict[str, deque[float]] = {}
        self._swept: float | None = None

    def allow(self, key: str) -> bool:
        """Record an event for `key` and say whether it is within the limit."""
        now = self._clock()
        if key not in self._events and not self._room(now):
            return False
        events = self._events.setdefault(key, deque())
        while events and now - events[0] >= self._window:
            events.popleft()
        if len(events) >= self._count:
            return False
        events.append(now)
        return True

    def _room(self, now: float) -> bool:
        """Whether the table has room for one more key, after forgetting
        the quiet ones if it is full and hasn't been swept this window."""
        cap = self._max_keys if self._max_keys is not None else MAX_KEYS
        if len(self._events) < cap:
            return True
        if self._swept is None or now - self._swept >= self._window:
            self._swept = now
            for key in [
                k
                for k, ev in self._events.items()
                if not ev or now - ev[-1] >= self._window
            ]:
                del self._events[key]
        return self._max_keys is None or len(self._events) < self._max_keys


class ConnectionGate:
    """Counts open connections, in all and per address."""

    def __init__(self, max_total: int, max_per_key: int) -> None:
        self._max_total = max_total
        self._max_per_key = max_per_key
        self._total = 0
        self._per_key: dict[str, int] = {}

    def enter(self, key: str) -> bool:
        if (
            self._total >= self._max_total
            or self._per_key.get(key, 0) >= self._max_per_key
        ):
            return False
        self._total += 1
        self._per_key[key] = self._per_key.get(key, 0) + 1
        return True

    def leave(self, key: str) -> None:
        self._total -= 1
        left = self._per_key[key] - 1
        if left:
            self._per_key[key] = left
        else:
            del self._per_key[key]
