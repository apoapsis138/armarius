"""The Host for Players window as plain data: whether the saga is hosted, who
asks to join it, whose computers have a seat and what happened, with what each
of its buttons asks.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from typing import Final

from ..host_desk import (
    HIGHEST_PORT,
    LOWEST_PORT,
    TUNNELS,
    Computer,
    DeskRefusal,
    HostDesk,
    HostPlan,
    IssuedInvite,
    LogLine,
    Seats,
    Waiting,
)
from ..store import SagaReads, StoreError
from .forms import Answer, Asked, Choice, FormRequest, Question, Told
from .players import NOT_ASKING, Step, agree_form, by_name, edit_player_form

HOSTING_TITLE: Final = "Host for Players"
REQUEST_COLUMNS: Final = ("Player", "Device", "Asks for", "Its three words", "Asked")
SEAT_COLUMNS: Final = ("Player", "Device", "Words", "Last seen", "State")
LOG_COLUMNS: Final = ("When", "What happened", "Player", "Device")

#: What each audit event is called: as done, and as refused.
_EVENTS: Final[Mapping[str, tuple[str, str]]] = {
    "add_player": ("Player added", ""),
    "rename_player": ("Player renamed", ""),
    "remove_player": ("Player deleted", ""),
    "set_role": ("Role changed", ""),
    "set_passcode": ("New passcode set", ""),
    "reject_reset": ("Passcode ask turned down", ""),
    "issue_invite": ("Invite issued", ""),
    "redeem_invite": ("Invite redeemed", "Invite refused"),
    "approve": ("Request approved", ""),
    "reject": ("Request rejected", ""),
    "sign_in": ("Signed in", "Sign-in refused"),
    "request_reset": ("Asked for a new passcode", "Ask for a new passcode refused"),
    "change_passcode": ("Changed their passcode", "Change of passcode refused"),
    "revoke_computer": ("Seat revoked", ""),
    "revoke": ("Seats revoked", ""),
    "rotate_host_key": ("Host key rotated", ""),
    "advance_season": ("Advanced the season", ""),
    "run_downtime": ("Ran downtime", ""),
    "advance": ("Advanced the date", ""),
    "set_date": ("Set the date by hand", ""),
    "undo_advance": ("Undid the last move of the date", ""),
}
#: What an event's outcome is if what was asked was done; a role change's is
#: the role.
_DONE: Final = {"ok", "waiting", "applied", "player", "storyguide"}


@dataclass(frozen=True, slots=True, kw_only=True)
class DeskRow:
    """One line of the window's tables, under that table's columns."""

    key: str
    cells: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestRow(DeskRow):
    player_id: str
    #: Whether it asks for a new passcode, not a seat.
    for_passcode: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class SeatRow(DeskRow):
    live: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class LogRow(DeskRow):
    player_id: str
    #: Shown whichever player's rows are.
    for_all: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class HostingView:
    hosting: bool
    #: Whether and where the saga is hosted.
    status: str
    #: The host's six words and its fingerprint.
    words: tuple[str, ...] = ()
    fingerprint: str = ""
    #: Why there is no more to show; empty if there is.
    problem: str = ""
    requests: tuple[RequestRow, ...] = ()
    seats: tuple[SeatRow, ...] = ()
    #: What happened, or one row that says why it can't be read.
    log: tuple[LogRow, ...] = ()
    #: Whose entries of the log may be shown alone: ids and names.
    players: tuple[tuple[str, str], ...] = ()


def when(moment: float) -> str:
    """Such as "8 Nov 2026, 07:30", on this computer's clock."""
    at = time.localtime(moment)
    return f"{at.tm_mday} {time.strftime('%b %Y, %H:%M', at)}"


def hosting_view(saga: SagaReads, desk: HostDesk) -> HostingView:
    status = f"Hosted for Remote seats at {desk.plan.address}."
    shown = HostingView(
        hosting=desk.hosting, status=status if desk.hosting else "Not hosted."
    )
    try:
        words, fingerprint = desk.key()
        seats = desk.seats()
    except DeskRefusal as error:
        return replace(shown, problem=str(error))
    named = _Names(seats)
    return replace(
        shown,
        words=words,
        fingerprint=fingerprint,
        requests=tuple(_request(each, named) for each in seats.waiting),
        seats=tuple(_seat(each, named) for each in seats.computers),
        log=_log(saga, desk, named),
        players=tuple((each.id, each.name) for each in by_name(seats)),
    )


def _log(saga: SagaReads, desk: HostDesk, named: _Names) -> tuple[LogRow, ...]:
    """The log alone fails if it can't be read: requests can still be answered."""
    try:
        lines = desk.log()
        changed = {each for line in lines for each in line.record_ids}
        with saga.snapshot():
            records = {each: _record_name(saga, each) for each in changed}
    except (DeskRefusal, StoreError) as error:
        words = f"The log can't be read: {error}"
        return (LogRow(key="", cells=("", words, "", ""), player_id="", for_all=True),)
    return tuple(_log_row(each, named, records) for each in lines)


class _Names:
    """What the players and computers named by id are called now."""

    def __init__(self, seats: Seats) -> None:
        self._seats = seats
        self._computers = {each.id: each.name for each in seats.computers}
        self._computers |= {each.id: each.computer for each in seats.waiting}

    def player(self, player_id: str) -> str:
        if not player_id:
            return ""
        player = self._seats.player(player_id)
        if player is None:
            return "(a deleted player)"
        marked = " (storyguide)" if player.role == "storyguide" else ""
        return player.name + marked

    def computer(self, computer_id: str) -> str:
        return self._computers.get(computer_id, "")


def _record_name(saga: SagaReads, record_id: str) -> str:
    found = saga.look_up(record_id)
    name = getattr(found.record, "name", "") if found else ""
    return str(name) or "(a deleted record)"


def _words(words: tuple[str, ...]) -> str:
    return " · ".join(words)


def _request(asked: Waiting, named: _Names) -> RequestRow:
    at = time.strftime("%H:%M", time.localtime(asked.asked))
    return RequestRow(
        key=_ask_key(asked),
        cells=(
            named.player(asked.player_id),
            asked.computer,
            "A new passcode" if asked.for_passcode else "A seat",
            _words(asked.words),
            at,
        ),
        player_id=asked.player_id,
        for_passcode=asked.for_passcode,
    )


def _seat(computer: Computer, named: _Names) -> SeatRow:
    seen = "Never" if computer.last_seen is None else when(computer.last_seen)
    return SeatRow(
        key=computer.id,
        cells=(
            named.player(computer.player_id),
            computer.name,
            _words(computer.words),
            seen,
            "Revoked" if computer.revoked else "Live",
        ),
        live=not computer.revoked,
    )


def _log_row(line: LogLine, named: _Names, records: Mapping[str, str]) -> LogRow:
    done = line.outcome in _DONE
    said, refused = _EVENTS.get(line.event, ("", "Change refused"))
    if not said:
        changed = ", ".join(map(records.__getitem__, line.record_ids))
        said = f"Changed: {changed}" if changed else "Changed the saga"
    return LogRow(
        key=f"{line.when}:{line.event}:{line.player_id}:{line.computer_id}",
        cells=(
            when(line.when),
            said if done else refused or f"{said}: refused",
            named.player(line.player_id),
            named.computer(line.computer_id),
        ),
        player_id=line.player_id,
    )


# What the buttons ask


def _noted(does: Callable[[], None], words: str) -> Step:
    """Do it, then say what came of it."""

    def step() -> Told:
        does()
        return Told(title=HOSTING_TITLE, words=words)

    return step


def host_form(desk: HostDesk) -> FormRequest[Step]:
    last = desk.plan

    def plan(answers: Mapping[str, Answer]) -> HostPlan:
        port = answers.get("port", last.port)
        named = answers.get("tunnel", last.tunnel)
        return HostPlan(
            str(answers.get("address", last.address)).strip().rstrip("/"),
            port if type(port) is int else last.port,
            "other" if named == "other" else "cloudflare",
        )

    def asks(given: Mapping[str, Answer]) -> Asked:
        now = plan(given)
        points = f"Point your tunnel at {now.target}."
        sends = f" Invites will send players to {now.address}."
        return Asked(
            questions=(
                Question(
                    key="address",
                    label="Tunnel address",
                    kind="text",
                    now=last.address,
                    example="https://saga.example.com",
                    note="The https address your tunnel gives you.",
                ),
                Question(
                    key="tunnel",
                    label="Tunnel",
                    kind="pick",
                    now=last.tunnel,
                    choices=tuple(
                        Choice(value=key, label=label)
                        for key, (label, _) in TUNNELS.items()
                    ),
                    note="So each player's own address is known, for the limits on "
                    "connections.",
                ),
                Question(
                    key="port",
                    label="Port",
                    kind="number",
                    now=last.port,
                    note="The port on this computer your tunnel points at, from "
                    f"{LOWEST_PORT} to {HIGHEST_PORT}.",
                ),
            ),
            about="Players use Armarius on their own computers and connect over the "
            "internet through your own tunnel (Cloudflare Tunnel, for one). Only the "
            "tunnel can reach the app: it listens on this computer alone.",
            says=points if now.problem else points + sends,
            problem=now.problem if given else "",
        )

    def build(answers: Mapping[str, Answer]) -> Step:
        chosen = plan(answers)
        return _noted(
            partial(desk.start, chosen),
            "Hosting for Remote seats. Players connect through your tunnel at "
            f"{chosen.address}.\nStop Hosting ends it; so does closing the app.",
        )

    return FormRequest(
        title="Host for Remote Seats", asks=asks, build=build, confirm="Host"
    )


def stop_form(desk: HostDesk) -> FormRequest[Step]:
    words = (
        "Stop hosting? Every player's connection closes at once; what they have "
        "saved is kept."
    )
    done = "Stopped hosting. Every player's connection has closed."
    return agree_form("Stop Hosting", words, _noted(desk.stop, done))


def leave_form(what: str) -> FormRequest[Step]:
    """What closing `what` ("the app", or "the saga" alone) asks while hosting."""
    words = (
        f"The saga is hosted. Closing {what} stops hosting, and every player's "
        "connection ends at once; what they saved is kept."
    )
    return agree_form(
        "Stop Hosting?", words, lambda: None, confirm="Close and Stop Hosting"
    )


def invite_form(desk: HostDesk, player_id: str = "") -> FormRequest[Step] | Told:
    """Whom to send an Invite, `player_id` at first; why no one can be sent
    one, if so."""
    title = "Issue Invite"
    players = by_name(desk.seats())
    able = [each for each in players if each.has_passcode]
    if not players:
        return Told(title=title, words="Add the players first, under Players.")
    if not desk.hosting:
        return Told(
            title=title,
            words="An Invite says where to connect: host for Remote seats first.",
        )
    lacking = "\n".join(
        f"{each.name}: has no passcode yet."
        for each in players
        if not each.has_passcode
    )
    if not able:
        return Told(title=title, words=lacking)
    ids = [each.id for each in able]

    def invite(answers: Mapping[str, Answer]) -> Step:
        return partial(desk.issue_invite, str(answers["player"]))

    return FormRequest(
        title=title,
        asks=lambda _: Asked(
            questions=(
                Question(
                    key="player",
                    label="Player",
                    kind="pick",
                    now=player_id if player_id in ids else ids[0],
                    choices=tuple(
                        Choice(value=each.id, label=each.name) for each in able
                    ),
                    note="Each Invite works once, for one computer, for 24 hours. A "
                    "storyguide's computer will see everything in the saga, Secrets "
                    "included.",
                ),
            ),
            says=lacking,
        ),
        build=invite,
        confirm="Issue",
    )


def new_passcode_form(
    saga: SagaReads, desk: HostDesk, key: str
) -> FormRequest[Step] | Told | None:
    """The Player's form, for the new passcode they ask for."""
    found = _waiting(desk, key)
    if found is None:
        return Told(title="Set New Passcode", words=NOT_ASKING)
    asked = found[1]
    return edit_player_form(saga, desk, asked.player_id, asked)


def _ask_key(asked: Waiting) -> str:
    """Names that one ask: a later one from the same computer has its own."""
    kind = "passcode" if asked.for_passcode else "seat"
    return f"{kind}:{asked.id}:{asked.asked}"


def _waiting(desk: HostDesk, key: str) -> tuple[Seats, Waiting] | None:
    seats = desk.seats()
    for each in seats.waiting:
        if _ask_key(each) == key:
            return seats, each
    return None


def _no_longer(title: str) -> Told:
    return Told(
        title=title,
        words="That request is no longer waiting: it was decided, or it lapsed "
        "after an hour.",
    )


def approve_form(desk: HostDesk, key: str) -> FormRequest[Step] | Told:
    title = "Approve Computer"
    found = _waiting(desk, key)
    if found is None:
        return _no_longer(title)
    seats, asked = found
    player = seats.player(asked.player_id)
    name = player.name if player else ""
    words = (
        f"Approve {name}'s computer, {asked.computer}?\n\n"
        f"Check they read you these three words: {_words(asked.words)}."
    )
    if player and player.role == "storyguide":
        words += (
            f"\n\n☞ {name} is a storyguide, so this computer will see everything, "
            "including Secrets."
        )

    done = (
        f"Approved. {asked.computer} collects its seat the next time it asks. Then "
        f"{name} signs in with their passcode."
    )
    approve = _noted(partial(desk.approve, asked.id), done)
    return agree_form(title, words, approve, "Approve")


def reject_form(desk: HostDesk, key: str) -> FormRequest[Step] | Told:
    """Turn away a computer, or a Player's ask for a new passcode."""
    resetting = key.startswith("passcode:")
    title = "Turn Down" if resetting else "Reject Request"
    found = _waiting(desk, key)
    if found is None:
        return Told(title=title, words=NOT_ASKING) if resetting else _no_longer(title)
    seats, asked = found
    player = seats.player(asked.player_id)
    name = player.name if player else ""
    if resetting:
        words = (
            f"Turn down {name}'s ask for a new passcode, from {asked.computer}?\n\n"
            "Do so if it wasn't really them."
        )
        turn_down = partial(desk.turn_down_passcode, asked)
        done = f"Turned down. {name} keeps the passcode they have."
        return agree_form(title, words, _noted(turn_down, done))
    words = (
        f"Reject {asked.computer}'s request for {name}?\n\nIts Invite is spent: if "
        "it was really theirs, issue a new one."
    )
    done = f"Rejected. {asked.computer} gets no seat."
    reject = _noted(partial(desk.reject, asked.id), done)
    return agree_form(title, words, reject, "Reject")


def revoke_form(desk: HostDesk, computer_id: str) -> FormRequest[Step] | Told:
    title, seats = "Revoke Seat", desk.seats()
    found = next((each for each in seats.computers if each.id == computer_id), None)
    if found is None or found.revoked:
        return Told(title=title, words="That seat has already ended.")
    player = seats.player(found.player_id)
    name = player.name if player else ""
    words = (
        f"Revoke {name}'s seat on {found.name}?\n\nIt is "
        "cut off at once, and cannot sign in again without a new Invite."
    )
    done = (
        f"Revoked. {found.name} is cut off now; {name} needs a new Invite to come "
        "back from it."
    )
    revoke = _noted(partial(desk.revoke, computer_id), done)
    return agree_form(title, words, revoke, "Revoke")


def rotate_form(desk: HostDesk) -> FormRequest[Step]:
    title = "Rotate Host Key"
    words = (
        "Give the host a new key? Every Invite, waiting request and Remote seat ends "
        "at once, and every player needs a new Invite."
    )

    done = (
        "The host has a new key. Every Invite and seat has ended: send each player a "
        "new Invite, and read them the new six words."
    )
    return agree_form(title, words, _noted(desk.rotate_key, done))


def invite_words(issued: IssuedInvite) -> tuple[str, str, str]:
    """What is said over an Invite's line, over the host's words, and over the
    passcode."""
    return (
        f"Send {issued.player} this line by chat or email. It works once, on one "
        f"computer, until {when(issued.expires)}.",
        "On your call, read them your six words. Their app shows the same six; if any "
        "differs, they must not go on.",
        f"Tell {issued.player} their passcode. It is shown only now.",
    )
