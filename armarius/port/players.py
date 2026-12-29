"""The saga's Players as the storyguide keeps them: the list on the saga page,
and what adding, editing or deleting one asks.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from typing import Final

from ..commands import Desk, Put, RecordsRead
from ..host_desk import (
    MIN_PASSCODE_LENGTH,
    DeskRefusal,
    HostDesk,
    HostedPlayer,
    IssuedInvite,
    Seats,
    Waiting,
)
from ..records import MAX_SEAT_NAME_LENGTH, ROLES, TROUPE, Character, Role
from ..store import SagaReads
from .forms import Answer, Asked, Choice, FormRequest, Question, Told
from .sheet import Entry, Fact, Summary

#: What agreeing to a form of the storyguide's desk does. What it gives is
#: shown next, or asked first; it raises `DeskRefusal` if it can't be done.
type Step = Callable[[], Told | IssuedInvite | FormRequest[Step] | None]
#: What adding a Player does, told whether to send them an Invite at once.
type Adding = Callable[[bool], Told | IssuedInvite | None]

ROLE_LABELS: Final[Mapping[Role, str]] = {
    "player": "Player",
    "storyguide": "Storyguide",
}
PLAYER_COLUMNS: Final = ("Name", "Role", "Plays", "Remote seat")
NO_PLAYERS: Final = "No players yet. Add makes the first one."
NOT_HOSTING: Final = (
    "Add and Invite needs hosting to be on, since the invite carries your address. "
    "Add only keeps them as a player to invite later."
)
NOT_ASKING: Final = "That player is no longer asking."
#: What a question about a character's player is answered under, before their id.
_PLAYS = "plays:"


def player_entries(saga: SagaReads, seats: Seats) -> tuple[Entry, ...]:
    """Each Player, by name."""
    characters = _characters(saga)
    return tuple(
        _entry(each, [who.name for who, _ in characters if who.owner == each.id])
        for each in by_name(seats)
    )


def by_name(seats: Seats) -> list[HostedPlayer]:
    return sorted(seats.players, key=lambda each: (each.name.casefold(), each.id))


def _entry(player: HostedPlayer, plays: list[str]) -> Entry:
    role = ROLE_LABELS[player.role]
    ready = "✔ Ready" if player.has_passcode else "✘ No passcode: table only"
    passcode = (
        "set (edit the player to give them a new one)"
        if player.has_passcode
        else "none: a table-only Player, who can't sign in (edit to give one)"
    )
    return Entry(
        key=player.id,
        cells=(player.name, role, ", ".join(plays), ready),
        details=Summary(
            title=player.name,
            subtitle=role,
            facts=(Fact(label="Passcode", value=passcode),),
        ),
    )


def _characters(saga: SagaReads) -> list[tuple[Character, int]]:
    """Each character, by name, with the version read."""
    found = [(each.record, each.version) for each in saga.find(Character)]
    return sorted(found, key=lambda each: (each[0].name.casefold(), each[0].id))


@dataclass(frozen=True, slots=True)
class _Playable:
    """A character a Player has or may be given, as read."""

    character: Character
    version: int
    theirs: bool = False

    @property
    def key(self) -> str:
        return _PLAYS + self.character.id

    def given_to(self, player_id: str, name: str) -> Put:
        """They play the character now; no one but the storyguide does if there
        is no id."""
        who = self.character
        words = f"{name} plays {who.name}." if player_id else f"{who.name}: no player."
        return Put(
            actor=Desk(),
            read=RecordsRead({who.id: self.version}),
            record=replace(who, owner=player_id),
            words=words,
        )


def _playable(saga: SagaReads, player_id: str) -> tuple[_Playable, ...]:
    """Every character they have, and each but a grog that no Player has."""
    found = (
        _Playable(who, version, bool(player_id) and who.owner == player_id)
        for who, version in _characters(saga)
    )
    return tuple(
        each
        for each in found
        if each.theirs
        or (each.character.owner in {"", TROUPE} and each.character.type != "grog")
    )


def add_player_form(
    saga: SagaReads, desk: HostDesk, suggested: str
) -> FormRequest[Adding]:
    """Who to add, with the passcode `suggested` for them."""
    names, playable = _names(desk.seats()), _playable(saga, "")

    def asks(given: Mapping[str, Answer]) -> Asked:
        return Asked(
            questions=(
                *_who(given, "", "player", playable),
                Question(
                    key="passcode",
                    label="Passcode",
                    kind="text",
                    now=suggested,
                    note="Suggested for you. Change it if you like (at least "
                    f"{MIN_PASSCODE_LENGTH} characters), and give it to them "
                    "yourself.",
                ),
            ),
            problem=_problem(given, names),
        )

    def build(answers: Mapping[str, Answer]) -> Adding:
        name, passcode = str(answers["name"]).strip(), str(answers["passcode"])
        role = _role(answers, "player")

        def add(inviting: bool) -> Told | IssuedInvite | None:
            player_id = desk.add_player(name, role, passcode)
            try:
                for give in _gives(desk, playable, answers, player_id, name):
                    give()
                if not inviting:
                    return None
                return replace(desk.issue_invite(player_id), passcode=passcode)
            except DeskRefusal as refused:
                words = f"{name} was added. {refused}"
                if inviting:
                    words += " No Invite was issued."
                return Told(title="Add Player", words=words)

        return add

    return FormRequest(
        title="Add Player", asks=asks, build=build, confirm="Add and Invite"
    )


def edit_player_form(
    saga: SagaReads, desk: HostDesk, player_id: str, asked: Waiting | None = None
) -> FormRequest[Step] | None:
    """None if there is no such Player any more. `asked` is the ask for a new
    passcode that it answers."""
    seats = desk.seats()
    player = seats.player(player_id)
    if player is None:
        return None
    names = _names(seats) - {player.name.casefold()}
    playable = _playable(saga, player_id)

    def asks(given: Mapping[str, Answer]) -> Asked:
        return Asked(
            questions=(
                *_who(given, player.name, player.role, playable),
                Question(
                    key="passcode",
                    label="New passcode",
                    kind="text",
                    now="",
                    note="Blank keeps the one they have."
                    if player.has_passcode
                    else "",
                ),
            ),
            problem=_problem(given, names, blank=True),
        )

    def build(answers: Mapping[str, Answer]) -> Step:
        name, passcode = str(answers["name"]).strip(), str(answers["passcode"])
        role = _role(answers, player.role)

        def edit() -> None:
            if passcode and asked and asked not in desk.seats().waiting:
                raise DeskRefusal(NOT_ASKING)
            changes: list[Callable[[], None]] = []
            if role != player.role:
                changes.append(partial(desk.set_role, player_id, role))
            if passcode:
                changes.append(partial(desk.set_passcode, player_id, passcode, asked))
            if name != player.name:
                changes.append(partial(desk.rename_player, player_id, name))
            changes += _gives(desk, playable, answers, player_id, name)
            for made, change in enumerate(changes):
                try:
                    change()
                except DeskRefusal as refused:
                    if not made:
                        raise
                    raise DeskRefusal(f"Only part was saved. {refused}") from refused

        def step() -> FormRequest[Step] | None:
            computers = ", ".join(each.name for each in desk.seats().live(player_id))
            if role != "storyguide" or player.role == role or not computers:
                return edit()
            words = (
                f"Make {player.name} a storyguide? Within seconds {computers} will see "
                "everything in the saga but another storyguide's stories, Secrets "
                "included, and may change any record in it but those."
            )
            return agree_form("Make Storyguide", words, edit)

        return step

    return FormRequest(
        title=f"Edit {player.name}", asks=asks, build=build, confirm="Save"
    )


def agree_form(
    title: str, words: str, does: Step, confirm: str = ""
) -> FormRequest[Step]:
    """A yes or no, whose yes `does` what it says."""
    return FormRequest(
        title=title,
        asks=lambda _: Asked(questions=(), says=words),
        build=lambda _: does,
        confirm=confirm or title,
    )


def delete_player_form(desk: HostDesk, player_id: str) -> FormRequest[Step] | None:
    """None if there is no such Player any more."""
    player = desk.seats().player(player_id)
    if player is None:
        return None
    words = (
        f"Delete the player {player.name}?\n\nThey will no longer be able to sign in."
    )
    return agree_form(
        "Delete Player", words, partial(desk.remove_player, player_id), "Delete"
    )


def _names(seats: Seats) -> set[str]:
    return {each.name.casefold() for each in seats.players}


def _role(answers: Mapping[str, Answer], role: Role) -> Role:
    named = answers.get("role", role)
    return "storyguide" if named == "storyguide" else "player"


def _who(
    given: Mapping[str, Answer],
    name: str,
    role: Role,
    playable: tuple[_Playable, ...],
) -> tuple[Question, ...]:
    """What is asked of any Player. A storyguide is offered no characters, but may
    give up those they have, which would keep them from being deleted."""
    asked = (
        Question(key="name", label="Name", kind="text", now=name),
        Question(
            key="role",
            label="Role",
            kind="pick",
            now=role,
            choices=tuple(
                Choice(value=each, label=ROLE_LABELS[each]) for each in ROLES
            ),
        ),
    )
    offering = _role(given, role) == "player"
    ticks = (
        Question(
            key=each.key,
            label=f"Plays {each.character.name}",
            kind="yes_no",
            now=each.theirs,
        )
        for each in playable
        if offering or each.theirs
    )
    return *asked, *ticks


def _problem(
    given: Mapping[str, Answer], names: set[str], *, blank: bool = False
) -> str:
    """What is wrong with what has been answered so far."""
    if "name" in given:
        name = str(given["name"]).strip()
        if not name:
            return "Name: type one."
        if len(name) > MAX_SEAT_NAME_LENGTH:
            return f"A name has at most {MAX_SEAT_NAME_LENGTH} characters."
        if name.casefold() in names:
            return f"There is already a player called {name}."
    if "passcode" in given:
        passcode = str(given["passcode"])
        if len(passcode) < MIN_PASSCODE_LENGTH and (passcode or not blank):
            return f"A passcode needs at least {MIN_PASSCODE_LENGTH} characters."
    return ""


def _gives(
    desk: HostDesk,
    playable: tuple[_Playable, ...],
    answers: Mapping[str, Answer],
    player_id: str,
    name: str,
) -> list[Callable[[], None]]:
    """What has the Player play the characters ticked, and no others of theirs."""
    return [
        partial(desk.put, each.given_to("" if each.theirs else player_id, name))
        for each in playable
        if answers.get(each.key, each.theirs) != each.theirs
    ]
