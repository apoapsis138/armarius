"""What a storyguide's desk knows of the saga it hosts for Remote seats, as
plain data, and what may be asked of it.

Pattern: Ports and Adapters. `HostDesk` is the port: the Host for Players
window and the Players section ask it, and `remote/desk.py` answers with the
running host and the saga's saved seats. Nothing here holds a credential.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Final, Literal, Protocol, cast, get_args
from urllib.parse import urlsplit

from .commands import Put
from .records import Role
from .settings import load_settings, update_settings

DEFAULT_PORT: Final = 8790
#: The ports a program may use without asking the system.
LOWEST_PORT, HIGHEST_PORT = 1024, 65535
MIN_PASSCODE_LENGTH: Final = 14

Tunnel = Literal["cloudflare", "other"]
#: What each kind of tunnel is called, and the header it says a player's own
#: address in.
TUNNELS: Final[Mapping[Tunnel, tuple[str, str]]] = {
    "cloudflare": ("Cloudflare Tunnel", "CF-Connecting-IP"),
    "other": ("Another tunnel (ngrok, Tailscale Funnel...)", "X-Forwarded-For"),
}

#: The settings key a saga's plan is kept under, before the saga's id.
_PLAN_KEY = "host_plan_6"


class DeskRefusal(Exception):
    """Something asked of the desk that wasn't done, and why, in plain words."""


@dataclass(frozen=True, slots=True)
class HostPlan:
    """How a saga is reached by its players: their tunnel's address, and the
    port on this computer the tunnel points at."""

    address: str = ""
    port: int = DEFAULT_PORT
    tunnel: Tunnel = "cloudflare"

    @property
    def target(self) -> str:
        return f"http://localhost:{self.port}"

    @property
    def address_header(self) -> str:
        return TUNNELS[self.tunnel][1]

    @property
    def problem(self) -> str:
        """Why a saga can't be hosted by it; empty if it can."""
        if words := _address_problem(self.address):
            return words
        if not LOWEST_PORT <= self.port <= HIGHEST_PORT:
            return f"The port is a number from {LOWEST_PORT} to {HIGHEST_PORT}."
        return ""


def _address_problem(address: str) -> str:
    wanted = "Type the tunnel's https address, such as https://saga.example.com."
    try:
        parts = urlsplit(address)
        named = parts.scheme == "https" and parts.hostname and parts.port != 0
    except ValueError:
        return wanted
    if not named:
        return wanted
    if parts.username is not None or parts.password is not None:
        return "The address can't carry a name or password."
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        return "Give the tunnel's address only, with nothing after the name."
    return ""


def last_plan(saga_id: str) -> HostPlan:
    """How the saga was last hosted from this computer, a field that can't be
    read as it starts."""
    kept = load_settings().get(f"{_PLAN_KEY}:{saga_id}")
    if not isinstance(kept, dict):
        return HostPlan()
    raw = cast("dict[str, object]", kept)
    address, port, tunnel = raw.get("address"), raw.get("port"), raw.get("tunnel")
    return HostPlan(
        address if isinstance(address, str) else "",
        port if type(port) is int else DEFAULT_PORT,
        next((each for each in get_args(Tunnel) if each == tunnel), "cloudflare"),
    )


def keep_plan(saga_id: str, plan: HostPlan) -> None:
    update_settings(**{f"{_PLAN_KEY}:{saga_id}": asdict(plan)})


@dataclass(frozen=True, slots=True, kw_only=True)
class HostedPlayer:
    id: str
    name: str
    role: Role
    has_passcode: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Waiting:
    """A computer asking for a seat, or a Player asking for a new passcode."""

    #: The computer's id.
    id: str
    player_id: str
    computer: str
    asked: float
    #: What its player reads out; none for a new passcode.
    words: tuple[str, ...] = ()
    for_passcode: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Computer:
    """A computer given a Remote seat."""

    id: str
    player_id: str
    name: str
    words: tuple[str, ...]
    last_seen: float | None
    revoked: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class LogLine:
    """One entry of the audit log."""

    when: float
    event: str
    outcome: str
    player_id: str = ""
    computer_id: str = ""
    record_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Seats:
    """Who may sit at the saga under this host's key, read at one moment."""

    players: tuple[HostedPlayer, ...] = ()
    waiting: tuple[Waiting, ...] = ()
    computers: tuple[Computer, ...] = ()

    def player(self, player_id: str) -> HostedPlayer | None:
        return next((each for each in self.players if each.id == player_id), None)

    def live(self, player_id: str) -> tuple[Computer, ...]:
        """The computers that Player may sign in from."""
        return tuple(
            each
            for each in self.computers
            if each.player_id == player_id and not each.revoked
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class IssuedInvite:
    """An Invite as it is shown, this once."""

    player: str
    line: str = field(repr=False)
    host_words: tuple[str, ...]
    expires: float
    #: The passcode just given to its player; empty for one who had theirs.
    passcode: str = field(default="", repr=False)


class HostDesk(Protocol):
    """Each change raises `DeskRefusal` if it can't be made."""

    @property
    def hosting(self) -> bool: ...
    @property
    def plan(self) -> HostPlan:
        """How the saga is hosted, or was last."""
        ...

    def key(self) -> tuple[tuple[str, ...], str]:
        """The host's six words and its fingerprint."""
        ...

    def seats(self) -> Seats: ...
    def log(self) -> tuple[LogLine, ...]:
        """The newest first."""
        ...

    def start(self, plan: HostPlan) -> None: ...
    def stop(self) -> None: ...
    def suggest_passcode(self) -> str: ...
    def add_player(self, name: str, role: Role, passcode: str) -> str:
        """The new Player's id."""
        ...

    def put(self, command: Put) -> None:
        """Have the single writer keep a record as it now is."""
        ...

    def rename_player(self, player_id: str, name: str) -> None: ...
    def set_role(self, player_id: str, role: Role) -> None: ...
    def set_passcode(
        self, player_id: str, passcode: str, asked: Waiting | None = None
    ) -> None:
        """Refused if it answers `asked` and that is no longer waiting."""
        ...

    def remove_player(self, player_id: str) -> None: ...
    def issue_invite(self, player_id: str) -> IssuedInvite: ...
    def approve(self, computer_id: str) -> None: ...
    def reject(self, computer_id: str) -> None: ...
    def turn_down_passcode(self, asked: Waiting) -> None: ...
    def revoke(self, computer_id: str) -> None: ...
    def rotate_key(self) -> None: ...
