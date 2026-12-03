"""What can be done at the table, as one interface: while a Session is
under way, roll (and roll other dice), spend Confidence, answer a Roll
request, send a Message, open a form's roll, Show something and open a
Show's copy, set and end a Scene, and take a fight's turn; and at any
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

from . import chronicle, handout_arrangement, handout_list, references, shows
from .models import Session

if TYPE_CHECKING:
    from . import fight_turns


@dataclass(frozen=True)
class Opening:
    """What a form roll is, as the host is told before its first die: the
    form's name, the character (none: the storyguide's own) and who sees
    it."""

    form: str
    character_id: str
    visibility: str


class FormRoll(Protocol):
    """One form roll being saved: where its dice come from, and how it
    ends. `finish` writes it with the form's result lines (the reason it
    couldn't be, or None); `cancel` writes the dice drawn so far as
    cancelled."""

    @property
    def dice(self) -> random.Random: ...

    def finish(self, lines: list[str]) -> str | None: ...

    def cancel(self) -> None: ...


class Table(Protocol):
    """The table, as whoever sits here acts at it. Each verb gives None
    once its entry is in the Chronicle, else the reason it wasn't (refused,
    or couldn't be saved or sent)."""

    def roll(self, request: chronicle.RollRequest) -> str | None: ...

    def roll_dice(self, request: chronicle.DiceRequest) -> str | None: ...

    def spend(self, number: int, points: int) -> str | None: ...

    def answer(self, number: int, character_id: str, specialty: bool) -> str | None: ...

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

    def open_form_roll(self, opening: Opening) -> FormRoll:
        """A form's roll opened at the table; ValueError says why it
        can't be made."""
        ...

    def show(self, call: chronicle.ShowCall) -> str | None: ...

    def open_show(self, entry: chronicle.Entry) -> shows.Shown | str:
        """The copy Show `entry` names, as this person may open it, or why
        it can't be opened."""
        ...

    def withdraw(self, number: int) -> str | None:
        """Withdraw Show `number` (the Session's storyguide's alone)."""
        ...

    def handouts(self, player_id: str) -> list[handout_list.Kept] | str:
        """Player `player_id`'s Handouts, as this person may read them (their
        own; any Player's for a storyguide), or why not."""
        ...

    def search_handouts(self, player_id: str, words: str) -> set[str] | str:
        """The keys of Player `player_id`'s Handouts whose copies hold
        `words`, searched where the copies are kept, or why not."""
        ...

    def arrangement(self, player_id: str) -> handout_arrangement.Arrangement | str:
        """Player `player_id`'s own arrangement of their Handouts, for them
        alone, or why not."""
        ...

    def arrange(self, player_id: str, call: handout_arrangement.Arrange) -> str | None:
        """Carry out `call` on Player `player_id`'s arrangement (theirs
        alone): None once it is kept, else why not."""
        ...

    def open_handout(self, copy: handout_list.Copy) -> shows.Shown | str:
        """A Handout's copy, from any Session, as this person may open it
        (a Show they saw, not withdrawn), or why not."""
        ...

    def set_scene(self, call: chronicle.SceneCall) -> str | None: ...

    def end_scene(self) -> str | None: ...

    def act(self, call: fight_turns.ActCall) -> str | None:
        """Take the fight's turn `call` names, from its action card: the
        host plays it with every die and posts the blow and the next turn
        (whoever acts for the unit, or the storyguide, alone)."""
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
