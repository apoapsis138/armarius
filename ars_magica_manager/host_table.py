"""The table on the host's own computer: each verb done in the Session's
Chronicle open here, by whoever uses this copy of the app.

Pattern: an Adapter at the Table's seam (at_table.Table); the seat's is
seat_session.SeatTable."""

from __future__ import annotations

import random
from collections.abc import Callable

from . import (
    aegis_invites,
    at_table,
    chronicle,
    entered_dice,
    fight_turns,
    handout_arrangement,
    picture_files,
    players,
    references,
    scene_play,
    shows,
    table_rolls,
    table_rules,
    tribunal_proxies,
)
from .at_table import FormRoll, Opening, Table
from .models import Saga, Session


def _kept(_saga: Saga) -> None:
    """The window's saga, saved by the window itself."""


#: The faces entered for a roll aren't the dice it now takes (its sheet or
#: the saga changed while they were asked for).
FACES_CHANGED = table_rolls.FACES_CHANGED


class HostTable:
    """The table at the host: `who` acts in `session`'s Chronicle."""

    def __init__(self, saga: Saga, session: Session, who: str) -> None:
        self.saga, self.session, self.who = saga, session, who

    def _write(
        self, act: Callable[[chronicle.Chronicle], object], saved: str
    ) -> str | None:
        """Do `act` in the Chronicle: None, or why it wasn't done."""
        try:
            act(chronicle.read(self.saga, self.session))
        except ValueError as problem:
            return str(problem)
        except OSError:
            return saved
        return None

    def roll(
        self, request: chronicle.RollRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        if faces:
            return self._write(
                lambda book: table_rolls.entered_free_roll(
                    book,
                    self.saga,
                    self.session,
                    request,
                    faces,
                    by=self.who,
                    entered_by=entered_dice.enterer(),
                ),
                "The roll couldn't be saved.",
            )
        return self._write(
            lambda book: chronicle.free_roll(
                book, self.saga, self.session, request, by=self.who
            ),
            "The roll couldn't be saved.",
        )

    def roll_dice(
        self, request: chronicle.DiceRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        if faces:
            return self._write(
                lambda book: table_rolls.entered_dice_roll(
                    book,
                    self.saga,
                    self.session,
                    request,
                    faces,
                    by=self.who,
                    entered_by=entered_dice.enterer(),
                ),
                "The roll couldn't be saved.",
            )
        return self._write(
            lambda book: chronicle.dice_roll(
                book, self.saga, self.session, request, by=self.who
            ),
            "The roll couldn't be saved.",
        )

    def spend(self, number: int, points: int) -> str | None:
        return self._write(
            lambda book: chronicle.spend_confidence(
                book, self.saga, self.session, number, points, by=self.who
            ),
            "The Chronicle couldn't be saved.",
        )

    def mythic_feat(self, character_id: str, feat: str) -> str | None:
        return self._write(
            lambda book: chronicle.mythic_feat(
                book, self.saga, self.session, character_id, feat, by=self.who
            ),
            "The Chronicle couldn't be saved.",
        )

    def answer(
        self,
        number: int,
        character_id: str,
        specialty: bool,
        faces: tuple[int, ...] = (),
    ) -> str | None:
        if faces:
            return self._write(
                lambda book: table_rolls.entered_answer(
                    book,
                    self.saga,
                    self.session,
                    number,
                    character_id,
                    faces,
                    by=self.who,
                    specialty=specialty,
                    entered_by=entered_dice.enterer(),
                ),
                "The roll couldn't be saved.",
            )
        return self._write(
            lambda book: chronicle.answer(
                book,
                self.saga,
                self.session,
                number,
                character_id,
                by=self.who,
                specialty=specialty,
            ),
            "The roll couldn't be saved.",
        )

    def say(
        self,
        words: str,
        to: tuple[str, ...],
        links: tuple[references.Ref, ...],
        speaker: str = table_rules.OUT_OF_CHARACTER,
    ) -> str | None:
        return self._write(
            lambda book: chronicle.message(
                book,
                self.saga,
                self.session,
                words,
                to=to,
                links=links,
                speaker=speaker,
                by=self.who,
            ),
            "The Message couldn't be saved.",
        )

    def open_form_roll(
        self, opening: Opening, entered: random.Random | None = None
    ) -> FormRoll:
        return table_rolls.HostRoll(
            self.saga,
            self.session,
            opening,
            by=self.who,
            source=entered,
            entered_by=entered_dice.enterer() if entered is not None else "",
        )

    def show(self, call: chronicle.ShowCall) -> str | None:
        # The window saves its own saga once the Show is made (run_saga).
        return self._write(
            lambda book: shows.show(
                book, self.saga, self.session, call, by=self.who, save=_kept
            ),
            "The Show couldn't be saved.",
        )

    def picture(self, folder: str, name: str) -> bytes | None:
        return picture_files.local_picture(folder, name)

    def picture_coming(self, folder: str, name: str) -> bool:
        return False  # this computer's own folders

    def arrangement(self, player_id: str) -> handout_arrangement.Arrangement | str:
        return handout_arrangement.arrangement_of(self.saga.id, player_id, self.who)

    def arrange(self, player_id: str, call: handout_arrangement.Arrange) -> str | None:
        return handout_arrangement.arrange(self.saga, player_id, call, by=self.who)

    def withdraw(self, number: int) -> str | None:
        return self._write(
            lambda book: shows.withdraw(
                book, self.saga, self.session, number, by=self.who, save=_kept
            ),
            "The Show couldn't be withdrawn just now.",
        )

    def set_scene(self, call: chronicle.SceneCall) -> str | None:
        return self._write(
            lambda book: scene_play.set_scene(
                book, self.saga, self.session, call, by=self.who
            ),
            "The Scene couldn't be saved.",
        )

    def end_scene(self) -> str | None:
        return self._write(
            lambda book: scene_play.end_scene(
                book, self.saga, self.session, by=self.who
            ),
            "The Scene's end couldn't be saved.",
        )

    def act(self, call: fight_turns.ActCall) -> str | None:
        # The window saves its own saga once the turn is taken (run_saga).
        return self._write(
            lambda book: fight_turns.act(
                book, self.saga, self.session, call, by=self.who, save=_kept
            ),
            "The blow couldn't be saved.",
        )

    def aegis(self, call: aegis_invites.AegisCall) -> str | None:
        player = players.player_by_id(self.saga, self.who)
        if player is None:
            return aegis_invites.UNKNOWN
        return aegis_invites.at_window(self.saga, player, call)

    def proxy(self, call: tribunal_proxies.Call) -> str | None:
        player = players.player_by_id(self.saga, self.who)
        if player is None:
            return tribunal_proxies.UNKNOWN
        return tribunal_proxies.at_window(self.saga, player, call)

    def held(self) -> chronicle.HasEntries | None:
        try:
            return chronicle.read(self.saga, self.session)
        except OSError, ValueError:
            return None

    def played(self, session: Session) -> chronicle.HasEntries | str:
        found = chronicle.played_session(self.saga, session.id)
        if isinstance(found, str):
            return found
        try:
            return chronicle.read(self.saga, found)
        except OSError:
            return "That Session's Chronicle can't be read just now."
        except ValueError as problem:
            return str(problem)


def here(saga: Saga, session: Session, who: str) -> Table:
    """The table as this copy acts at it: the Remote seat's, while a game
    is joined, else the host's own Chronicle by `who`."""
    seat = at_table.seat()
    return seat if seat is not None else HostTable(saga, session, who)
