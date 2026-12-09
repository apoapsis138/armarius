"""The messages a host will answer, and the checks every one must pass.

A `Registry` maps a message type's name to its `MessageSpec`: the shape
of its body and the function that handles it (the Strategy pattern as a
dictionary, like the activity registry). A message whose type is not in
the registry is refused, whatever else it says. There is no way to ask the
host to run anything: a handler is chosen by name from this table, never
built from the message.

A message is JSON: {"type": "...", "body": {...}}. Bodies hold only flat
text, whole numbers and true/false values, each with a limit, so nothing
nested or oversized reaches a handler. JSON is parsed by the standard
library, which builds plain data and runs nothing.

Whatever is wrong with a message (unknown type, bad shape, too long), the
answer is the same single refusal, so a sender learns nothing about which
check failed or what exists.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from .. import __version__
from .limits import RateLimiter

#: Bumped when a message changes in a way an older app cannot read. 2: the
#: host sends a Session's Chronicle down an events connection (ADR 0019).
#: 3: a seat draws a Table roll form's dice from the host (an older seat
#: would roll them itself, which ADR 0018 forbids). 4: a seat sends
#: Messages and Whispers (`say`, spoken as a character by its `speaker`)
#: and rolls other dice (`dice`), which an older host would refuse, and
#: is told which entries are for it (`for_you`, ADR 0031); a storyguide's
#: seat Shows (`show`, with the Secrets it ticked) and withdraws a Show
#: (`withdraw_show`), sets and ends a Scene
#: (`set_scene`, `end_scene`), and a Player reads and changes their own
#: arrangement of their Handouts (`handout_arrangement`, `arrange_handouts`),
#: and a seat takes a fight's turn from its action card (`act`).
#: 5: a seat sends the faces its person entered (`faces` on `roll`,
#: `dice` and `answer`; `face` on each `form_die` of an entered roll),
#: which an older host would refuse as out of shape, and is told to wait
#: past its pictures' limit (`picture_refused`), which an older seat
#: couldn't read; and a seat sends a new picture up to the host, a
#: storyguide's a map and any seat a portrait of a character it may change
#: (`picture_up`, picture_up.py).
#: It rises at most once between releases: 4 shipped in 4.16.0; 5 has
#: never shipped.
PROTOCOL_VERSION = 5
#: What a seat speaking an older protocol is told, instead of a welcome.
UPDATE = "update"
UPDATE_MESSAGE = "This host needs a newer Armarius: update yours to join."

#: Replies and requests have this shape: type name, then a flat body.
Body = dict[str, str | int | bool]
Handler = Callable[["Session", Body], "Reply"]

REFUSED_TYPE = "refused"


class Refused(Exception):
    """A message failed a check. Carries no detail for the sender."""


@dataclass(frozen=True)
class Reply:
    """What a handler sends back. `then` are further replies sent straight
    after it, unasked: the parts of something too large for one message
    (a snapshot of the saga), so the player's app needn't ask for each and
    run into the limit on messages a minute."""

    type: str
    body: Body = field(default_factory=dict)
    then: tuple[Reply, ...] = ()


@dataclass
class Session:
    """What a handler knows about the connection it is answering."""

    #: An opaque label for log lines (never an address or a name).
    label: str = ""
    #: Set once the player has proved their passcode: who, and from which
    #: device. Until then the connection can reach only the public door.
    player_id: str = ""
    device_id: str = ""
    #: A fresh check of whether this sign-in still stands (not revoked or
    #: expired); the host asks before every message.
    still_allowed: Callable[[], bool] = lambda: True
    #: The nonce of an open sign-in challenge, and the device it was sent
    #: to; used once.
    challenge: bytes = b""
    challenged: str = ""
    #: Whether this sign-in's first read of the saga has been logged.
    read_logged: bool = False
    #: A change or picture arriving in parts (changes.Upload,
    #: picture_up.PictureUpload), until its last part.
    upload: object = None
    #: Bytes of pictures this sign-in has announced (picture_up.py), held
    #: to picture_up.SIGN_IN_CAP.
    pictures_sent: int = 0
    #: Parts of a picture still owed, which the host takes outside the
    #: connection's pace (host.py): their number is bounded by the
    #: picture's size, itself counted against SIGN_IN_CAP.
    unpaced: int = 0
    #: Set by a passcode proof that has just signed in, and cleared by the
    #: next message: changing the passcode is taken only then
    #: (passcode_change.py).
    just_proved: bool = False
    #: When the connection opened (monotonic seconds), for its deadline to
    #: sign in (host.py).
    opened: float = 0.0
    #: The seat's version of Armarius, as its hello said ("" until then).
    app_version: str = ""
    #: A Table roll made from a form that this connection is drawing dice
    #: for (table_rolls.HostRoll), until the seat finishes or cancels it.
    form_roll: object = None
    #: What to do when the connection closes, whatever closed it (a form
    #: roll left open is written as cancelled).
    on_close: list[Callable[[], None]] = field(default_factory=list)


@dataclass(frozen=True)
class Field:
    """One entry of a message body: its kind and its limit."""

    kind: type  # str, int or bool
    max_length: int = 256  # text: characters
    low: int = 0  # whole numbers: smallest allowed
    high: int = 2**31 - 1  # whole numbers: largest allowed
    required: bool = True

    def check(self, value: object) -> str | int | bool:
        # bool is a kind of int in Python; accept it only where asked for.
        if self.kind is bool and isinstance(value, bool):
            return value
        if (
            self.kind is int
            and isinstance(value, int)
            and not isinstance(value, bool)
            and self.low <= value <= self.high
        ):
            return value
        if (
            self.kind is str
            and isinstance(value, str)
            and len(value) <= self.max_length
        ):
            return value
        raise Refused


@dataclass(frozen=True)
class Limit:
    """How often one seat may send a message: its `limiter` (which messages
    of one kind may share), and the answer, `refused`, once it is past it.
    The registry keeps it before the handler runs (a Decorator on every
    handler, declared on the spec rather than wired inside it)."""

    limiter: RateLimiter
    refused: Reply

    @classmethod
    def per_minute(
        cls, count: int, refused: str, why: str, clock: Callable[[], float]
    ) -> Limit:
        """`count` a minute, then a `refused` reply saying `why`, the type
        the message's own refusals have, so the seat reads it alike."""
        return cls(RateLimiter(count, 60.0, clock), Reply(refused, {"why": why}))


@dataclass(frozen=True)
class Unlimited:
    """Why a message has no limit of its own: something else bounds it.
    Every message is also held to its connection's pace
    (Limits.messages_per_window) and its strikes."""

    reason: str


#: The named reasons a message has no limit of its own.
CHEAP = Unlimited(
    "Answered from what the connection already holds, writing nothing: "
    "the connection's pace bounds it."
)
DOOR = Unlimited(
    "On the public door: each wrong one is a strike, three close the "
    "connection, and connections from one address are limited."
)
LOCKOUT = Unlimited("Each wrong proof counts toward locking the device out.")
AFTER_PROOF = Unlimited(
    "Taken only as the message straight after a passcode proof, which is "
    "itself bounded by the lock-out."
)
STORYGUIDE_ONLY = Unlimited(
    "Only a storyguide's seat, trusted with the saga, may send it; any "
    "other is refused as a strike."
)
IN_PARTS = Unlimited(
    "A change carried in parts, which must come in order, each within its "
    "size: the connection's pace bounds them, and a wrong one is a strike."
)


@dataclass(frozen=True)
class MessageSpec:
    """A message type the host answers, and how often one seat may send it
    (`limit`: a Limit, or why it needs none)."""

    name: str
    fields: Mapping[str, Field]
    handler: Handler
    limit: Limit | Unlimited


class Registry:
    """The message types one phase of a conversation allows."""

    def __init__(self, max_bytes: int) -> None:
        self._specs: dict[str, MessageSpec] = {}
        self._max_bytes = max_bytes

    def register(self, spec: MessageSpec) -> None:
        if spec.name in self._specs:
            raise ValueError(f"Message type {spec.name!r} is already registered.")
        self._specs[spec.name] = spec

    def names(self) -> list[str]:
        return sorted(self._specs)

    def specs(self) -> list[MessageSpec]:
        return [self._specs[name] for name in self.names()]

    def parse(self, raw: bytes) -> tuple[MessageSpec, Body]:
        """The spec and checked body of `raw`, or Refused."""
        if len(raw) > self._max_bytes:
            raise Refused
        try:
            message = json.loads(raw.decode("utf-8"))
        except UnicodeDecodeError, ValueError, RecursionError:
            raise Refused from None
        if not isinstance(message, dict) or set(message) != {"type", "body"}:
            raise Refused
        name, body = message["type"], message["body"]
        if not isinstance(name, str) or not isinstance(body, dict):
            raise Refused
        spec = self._specs.get(name)
        if spec is None:
            raise Refused
        return spec, _check_body(spec, body)

    def handle(
        self,
        session: Session,
        raw: bytes,
        pace: Callable[[MessageSpec | None], None] | None = None,
    ) -> tuple[Reply, bool]:
        """The reply to `raw`, and whether the message was acceptable.

        A refused message gets the one uniform refusal. A handler that
        raises Refused is refused the same way. One past its seat's limit
        gets its limit's answer, not a strike, and its handler isn't run.
        `pace`, given the message's spec (None for one that doesn't parse),
        may end the connection before the handler runs (host.py).
        """
        try:
            spec, body = self.parse(raw)
        except Refused:
            if pace is not None:
                pace(None)
            return Reply(REFUSED_TYPE), False
        if pace is not None:
            pace(spec)
        try:
            limit = spec.limit
            # By device; on the door, where no one has signed in, by
            # connection, so one stranger never spends another's allowance.
            key = session.device_id or session.player_id or f"c:{session.label}"
            if isinstance(limit, Limit) and not limit.limiter.allow(key):
                return limit.refused, True
            return spec.handler(session, body), True
        except Refused:
            return Reply(REFUSED_TYPE), False


def _check_body(spec: MessageSpec, body: dict[object, object]) -> Body:
    allowed = spec.fields
    if any(not isinstance(key, str) or key not in allowed for key in body):
        raise Refused
    checked: Body = {}
    for name, rule in allowed.items():
        if name not in body:
            if rule.required:
                raise Refused
            continue
        checked[name] = rule.check(body[name])
    return checked


def encode(reply: Reply) -> bytes:
    return json.dumps(
        {"type": reply.type, "body": reply.body}, separators=(",", ":")
    ).encode()


def encode_request(name: str, body: Body) -> bytes:
    return json.dumps({"type": name, "body": body}, separators=(",", ":")).encode()


def decode_reply(raw: bytes) -> Reply:
    """A host's reply, checked once as it arrives (the host may be hostile):
    a type name and a flat body of text, whole numbers and true/false."""
    try:
        message = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError, ValueError, RecursionError:
        raise Refused from None
    if not isinstance(message, dict) or set(message) != {"type", "body"}:
        raise Refused
    name, body = message["type"], message["body"]
    if not isinstance(name, str) or len(name) > 64 or not isinstance(body, dict):
        raise Refused
    flat: Body = {}
    for key, value in body.items():
        if not isinstance(key, str) or len(key) > 64:
            raise Refused
        if not isinstance(value, (str, int, bool)):
            raise Refused
        flat[key] = value
    return Reply(name, flat)


# -- The public phase: before anyone has signed in ---------------------------


def _hello(session: Session, body: Body) -> Reply:
    # The seat's version is kept for the connection, and noted on its
    # device when it signs in (the storyguide's Players list shows it).
    app = body.get("app", "")
    session.app_version = app if isinstance(app, str) else ""
    spoken = body["protocol"]
    if isinstance(spoken, int) and spoken < PROTOCOL_VERSION:
        return Reply(UPDATE, {"message": UPDATE_MESSAGE})
    return Reply(
        "welcome",
        {"protocol": PROTOCOL_VERSION, "app": __version__, "show_picture_holder": True},
    )


HELLO = MessageSpec(
    name="hello",
    fields={
        "protocol": Field(int, low=0, high=1000),
        # The player's app version; each side refuses another major one.
        "app": Field(str, max_length=32, required=False),
    },
    handler=_hello,
    limit=CHEAP,
)


def major(version: str) -> int | None:
    """The major number of an app version ("3.89.0" -> 3), or None for
    text that isn't one."""
    head = version.split(".", 1)[0]
    return int(head) if head.isdigit() else None


def _ping(session: Session, body: Body) -> Reply:
    return Reply("pong")


PING = MessageSpec(name="ping", fields={}, handler=_ping, limit=CHEAP)


def member_registry(max_bytes: int) -> Registry:
    """What a signed-in connection answers. Records join it in later
    stories; for now `hello` and `ping`."""
    registry = Registry(max_bytes)
    registry.register(HELLO)
    registry.register(PING)
    return registry


def public_registry(max_bytes: int) -> Registry:
    """What the public endpoint answers: `hello` now; Invite redemption
    joins it in the next story. Nothing else, so no record, seat or file is
    reachable before sign-in."""
    registry = Registry(max_bytes)
    registry.register(HELLO)
    return registry
