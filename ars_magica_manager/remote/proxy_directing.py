"""Naming who holds a magus's sigil and directing it, and disowning a free
proxy's vote, from a Remote seat (HoH: TL p. 48; tribunal_proxies.py).

A seat sends `proxy_directions` with the magus, the holder ("" for none)
and the directions as text ("case:for,case2:gild"), or `disown_vote` with
the magus and the vote's minutes entry, each by id. The host makes the call
on its own saga under the one rule (tribunal_proxies.why_not, as its own
window asks it) and saves it in the seat's Player's name. A call naming a
record the seat can't read, a magus it may not act as, or directions not of
the shape, gets the one uniform refusal, which counts a strike; what may
have changed since the seat's copy gets a plain reason. Each call is
logged by ids only (the magus, the holder and each case directed), never
the directions, which are the owner's to know.

Pattern: one more Command in the member registry's table (protocol.py).
"""

from __future__ import annotations

import time
from collections.abc import Callable

from .. import tribunal_proxies
from . import audit
from .protocol import Body, Field, Limit, MessageSpec, Refused, Reply, Session

#: Directions and disownings one seat may ask for in a minute.
PROXY_PER_MINUTE = 30
#: The longest id a seat may send.
ID_MAX = 64

DIRECT, DISOWN = "proxy_directions", "disown_vote"


def proxy_specs(
    saga_id: str,
    clock: Callable[[], float] = time.monotonic,
    log: audit.AuditLog | None = None,
) -> list[MessageSpec]:
    """`proxy_directions` and `disown_vote`, for a signed-in seat."""
    # Both share one allowance.
    calls = Limit.per_minute(
        PROXY_PER_MINUTE, "proxy_refused", "Too many asked for: wait a minute.", clock
    )
    text = Field(str, max_length=ID_MAX)
    directions = Field(str, max_length=tribunal_proxies.DIRECTIONS_MAX)

    def note(event: str, session: Session, record: str) -> None:
        if log is not None:
            log.record(
                event,
                player_id=session.player_id,
                device_id=session.device_id,
                record=record,
            )

    def answer(session: Session, call: tribunal_proxies.Call, record: str) -> Reply:
        made = tribunal_proxies.at_host(saga_id, session.player_id, call)
        if isinstance(made, str):
            note(audit.CHANGE_REFUSED, session, record)
            if made == tribunal_proxies.UNKNOWN:
                raise Refused
            return Reply("proxy_refused", {"why": made})
        note(audit.RECORD_CHANGED, session, record)
        return Reply("proxy_done")

    def direct(session: Session, body: Body) -> Reply:
        magus, holder = str(body["magus"]), str(body["holder"])
        record = f"{DIRECT}:{magus}:{holder}"
        read = tribunal_proxies.read_directions(str(body["directions"]))
        if read is None:
            note(audit.CHANGE_REFUSED, session, record)
            raise Refused
        # Each case directed, by id, but never which way.
        record += ":" + ",".join(case_id for case_id, _how in read)
        return answer(session, tribunal_proxies.ProxyCall(magus, holder, read), record)

    def disown(session: Session, body: Body) -> Reply:
        call = tribunal_proxies.DisownCall(str(body["magus"]), str(body["entry"]))
        return answer(session, call, f"{DISOWN}:{call.magus_id}:{call.entry_id}")

    return [
        MessageSpec(
            DIRECT,
            {"magus": text, "holder": text, "directions": directions},
            direct,
            calls,
        ),
        MessageSpec(DISOWN, {"magus": text, "entry": text}, disown, calls),
    ]
