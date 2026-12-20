"""What can be done at the table, as one interface: while a Session is
under way, roll (and roll other dice), spend Confidence, answer a Roll
request, send a Message, open a form's roll, Show something (and fetch a
Handout's pictures), set and end a Scene, and take a fight's turn; and at any
time, read a played Session's Chronicle. The host's own window does each
in its Chronicle
(host_table.HostTable); a Remote seat asks its host (seat_session's
SeatTable). The pane, the sheet's Roll and the Table roll forms take a
Table and never ask which one they have.

At a Remote seat the window hands its seat's Table here (`use_seat`)
while a game is joined, for the forms opened from a sheet or the
Sessions list, which have no pane to ask.

Pattern: Remote Proxy, as the saga store (ADR 0011): one interface, an
adapter at the host and one at a seat."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from . import chronicle, handout_arrangement, references
from .models import Session

if TYPE_CHECKING:
    from . import aegis_invites, fight_turns, tribunal_proxies


@dataclass(frozen=True)
class Opening:
    """What a form roll is, as the host is told before its first die: the
    form's name, the character (none: the storyguide's own), who sees it,
    and whether the character `suffered` it (harm taken, not an action:
    made whether or not they can act)."""

    form: str
    character_id: str
    visibility: str
    suffered: bool = False


class FormRoll(Protocol):
    """One form roll being saved: where its dice come from, and how it
    ends. `finish` writes it with the form's result lines and what it
    `kept` besides (a spell's effects), giving the reason it couldn't be,
    or None; `cancel` writes the dice drawn so far as cancelled."""

    @property
    def dice(self) -> random.Random: ...

    def finish(
        self, lines: list[str], kept: chronicle.FormRollKept | None = None
    ) -> str | None: ...

    def cancel(self) -> None: ...

    def secret_invocation(self, rolled: int) -> bool:
        """The storyguide's secret die against `rolled`, an invocation
        this roll made (RoP: The Divine p. 87), drawn by the host as a
        Blind roll of the storyguide's: only whether it is heard.
        table_rolls.DiceUnavailable says why it can't be."""
        ...


class Table(Protocol):
    """The table, as whoever sits here acts at it. Each verb gives None
    once its entry is in the Chronicle, else the reason it wasn't (refused,
    or couldn't be saved or sent)."""

    def roll(
        self, request: chronicle.RollRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        """A Free roll; with `faces`, the faces a person entered for it, in
        the order thrown (a seat sends them, protocol 5)."""
        ...

    def roll_dice(
        self, request: chronicle.DiceRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        """Other dice; with `faces`, the faces a person read off them, one
        for each die."""
        ...

    def spend(self, number: int, points: int) -> str | None: ...

    def mythic_feat(self, character_id: str, feat: str) -> str | None: ...

    def answer(
        self,
        number: int,
        character_id: str,
        specialty: bool,
        faces: tuple[int, ...] = (),
    ) -> str | None:
        """Answer Roll request `number` for `character_id`; with `faces`,
        the faces a person entered for it, in the order thrown."""
        ...

    def say(
        self,
        words: str,
        to: tuple[str, ...],
        links: tuple[references.Ref, ...],
        speaker: str = "",
    ) -> str | None:
        """Send a Message (to `to`; none: the Table) linking `links`, spoken
        as `speaker`: a character or creature by id, or "" for out of
        character (table_rules.speaking_as says whom)."""
        ...

    def open_form_roll(
        self, opening: Opening, entered: random.Random | None = None
    ) -> FormRoll:
        """A form's roll opened at the table, its dice the faces `entered`
        gives when a person enters them; ValueError says why it can't be
        made."""
        ...

    def show(self, call: chronicle.ShowCall) -> str | None: ...

    def withdraw(self, number: int) -> str | None:
        """Withdraw Show `number` (the Session's storyguide's alone)."""
        ...

    def picture(self, folder: str, name: str) -> bytes | None:
        """A picture the saga names, for a Handout drawn here: from this
        computer's folders, or as a seat holds the host's (None: it isn't
        there, or is still on its way)."""
        ...

    def picture_coming(self, folder: str, name: str) -> bool:
        """Whether the picture is on its way from the host, at a seat."""
        ...

    def arrangement(self, player_id: str) -> handout_arrangement.Arrangement | str:
        """Player `player_id`'s own arrangement of their Handouts, for them
        alone, or why not."""
        ...

    def arrange(self, player_id: str, call: handout_arrangement.Arrange) -> str | None:
        """Carry out `call` on Player `player_id`'s arrangement (theirs
        alone): None once it is kept, else why not."""
        ...

    def set_scene(self, call: chronicle.SceneCall) -> str | None: ...

    def end_scene(self) -> str | None: ...

    def act(self, call: fight_turns.ActCall) -> str | None:
        """Take the fight's turn `call` names, from its action card: the
        host plays it with every die and posts the blow and the next turn
        (whoever acts for the unit, or the storyguide, alone)."""
        ...

    def aegis(self, call: aegis_invites.AegisCall) -> str | None:
        """Invite someone into a covenant's Aegis, or revoke an
        invitation, as a participating magus whoever sits here plays,
        without the right to change the covenant: the host checks and makes
        it (aegis_invites.at_host). None once saved, else why not."""
        ...

    def proxy(self, call: tribunal_proxies.Call) -> str | None:
        """Name who holds a magus's sigil and its directions, or disown a
        free proxy's vote, for a magus whoever sits here plays: the host
        checks and makes it (tribunal_proxies.at_host). None once saved,
        else why not."""
        ...

    def held(self) -> chronicle.HasEntries | None:
        """The Chronicle as this copy holds it (None: it can't be read)."""
        ...

    def played(self, session: Session) -> chronicle.HasEntries | str:
        """A played Session's Chronicle, to read through chronicle.Reader
        (at a seat, only what its Player may see), or why not."""
        ...


_seat: Table | None = None


def use_seat(table: Table | None) -> None:
    """Act at the table through `table` (a Remote seat's), or at the host's
    own Chronicle (None)."""
    global _seat
    _seat = table


def seat() -> Table | None:
    """The Remote seat's Table, while a game is joined; None on the
    host's own computer."""
    return _seat
