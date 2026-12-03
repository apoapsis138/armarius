"""Inviting someone into a covenant's Aegis of the Hearth, or revoking an
invitation, from a Remote seat (DE p. 371; aegis_invites.py).

A seat sends `aegis_invite` or `aegis_revoke` with the covenant, the
character and the participating magus, each by id. The host makes the call
on its own saga under the one rule (aegis_invites.why_not, as its own
window asks it) and saves it in the seat's Player's name. A call naming a
record the seat can't read, or a magus it may not act as, gets the one
uniform refusal, which counts a strike; what may have changed since the
seat's copy gets a plain reason. Each call is logged, by ids only.

Pattern: one more Command in the member registry's table (protocol.py).
"""

from __future__ import annotations

import time
from collections.abc import Callable

from .. import aegis_invites
from . import audit
from .limits import RateLimiter
from .protocol import Body, Field, MessageSpec, Refused, Reply, Session

#: Invitations and revocations one seat may ask for in a minute.
AEGIS_PER_MINUTE = 30
#: The longest id a seat may send.
ID_MAX = 64

#: The message that carries each kind of AegisCall, for the seat and host.
MESSAGES: dict[aegis_invites.Kind, str] = {
    aegis_invites.INVITE: "aegis_invite",
    aegis_invites.REVOKE: "aegis_revoke",
}


def aegis_specs(
    saga_id: str,
    clock: Callable[[], float] = time.monotonic,
    log: audit.AuditLog | None = None,
) -> list[MessageSpec]:
    """`aegis_invite` and `aegis_revoke`, for a signed-in seat."""
    limiter = RateLimiter(AEGIS_PER_MINUTE, 60.0, clock)
    text = Field(str, max_length=ID_MAX)
    fields = {"covenant": text, "invited": text, "magus": text}

    def note(event: str, session: Session, record: str) -> None:
        if log is not None:
            log.record(
                event,
                player_id=session.player_id,
                device_id=session.device_id,
                record=record,
            )

    def handler(kind: aegis_invites.Kind) -> Callable[[Session, Body], Reply]:
        name = MESSAGES[kind]

        def handle(session: Session, body: Body) -> Reply:
            if not limiter.allow(session.device_id or session.player_id):
                return Reply(
                    "aegis_refused", {"why": "Too many asked for: wait a minute."}
                )
            call = aegis_invites.AegisCall(
                kind,
                str(body["covenant"]),
                str(body["invited"]),
                str(body["magus"]),
            )
            # Ids only, never a name: the log is the host's, but terse.
            record = f"{name}:{call.covenant_id}:{call.invited_id}:{call.magus_id}"
            made = aegis_invites.at_host(saga_id, session.player_id, call)
            if isinstance(made, str):
                note(audit.CHANGE_REFUSED, session, record)
                if made == aegis_invites.UNKNOWN:
                    raise Refused
                return Reply("aegis_refused", {"why": made})
            note(audit.RECORD_CHANGED, session, record)
            return Reply("aegis_done")

        return handle

    return [MessageSpec(name, fields, handler(kind)) for kind, name in MESSAGES.items()]
