"""A Remote seat's table for tests (at_table.Table): records what it is
asked, refuses nothing unless told, and opens form rolls through the
opener given."""

from __future__ import annotations

import random
from collections.abc import Callable

import pytest

from ars_magica_manager import (
    aegis_invites,
    chronicle,
    fight_turns,
    handout_arrangement,
    handout_list,
    recorded_dice,
    references,
    shows,
    table_rolls,
    tribunal_proxies,
)
from ars_magica_manager.models import Session

#: A seed whose dice leave the wolf of the turn tests standing after the
#: first blow: a felling blow ends the fight, and the wolf's turn a test
#: waits for never comes. Choose another if the fight rules come to draw
#: their dice differently.
STANDING_SEED = 0


def pin_turn_dice(monkeypatch: pytest.MonkeyPatch) -> list[recorded_dice.RecordingDice]:
    """Every turn taken at the host or a seat rolls from one source seeded
    with STANDING_SEED, not fresh dice. The dice each turn drew, so a test
    can check the pin took."""
    source = random.Random(STANDING_SEED)
    drawn: list[recorded_dice.RecordingDice] = []

    def pinned(rng: random.Random | None) -> recorded_dice.RecordingDice:
        dice = recorded_dice.recording(rng if rng is not None else source)
        drawn.append(dice)
        return dice

    monkeypatch.setattr(fight_turns, "recording", pinned)
    return drawn


class FakeTable:
    def __init__(
        self,
        opener: Callable[[table_rolls.Opening], table_rolls.FormRoll] | None = None,
        *,
        refuse: str | None = None,
        held: chronicle.HasEntries | None = None,
        played: chronicle.HasEntries | None = None,
    ) -> None:
        self.opener = opener
        self.refuse = refuse
        self._held = held
        self._played = played
        #: The ids of the played Sessions read.
        self.read_played: list[str] = []
        self.rolled: list[chronicle.RollRequest] = []
        self.faces: list[tuple[int, ...]] = []
        self.diced: list[chronicle.DiceRequest] = []
        self.spent: list[tuple[int, int]] = []
        self.answered: list[tuple[int, str, bool]] = []
        #: The faces entered with each answer in `answered`.
        self.answer_faces: list[tuple[int, ...]] = []
        #: The entered dice each form roll was opened with (None: the host's).
        self.entered: list[random.Random | None] = []
        self.said: list[tuple[str, tuple[str, ...]]] = []
        #: Who each Message in `said` was spoken as ("": out of character).
        self.speakers: list[str] = []
        #: The records each Message in `said` linked.
        self.linked: list[tuple[references.Ref, ...]] = []
        self.shown: list[chronicle.ShowCall] = []
        self.opened: list[int] = []
        self.scenes_set: list[chronicle.SceneCall] = []
        self.scenes_ended = 0
        self.withdrawn: list[int] = []
        self.arranged: list[handout_arrangement.Arrange] = []
        self.acted: list[fight_turns.ActCall] = []
        self.aegis_calls: list[aegis_invites.AegisCall] = []
        self.proxy_calls: list[tribunal_proxies.Call] = []

    def handouts(self, player_id: str) -> list[handout_list.Kept] | str:
        del player_id
        return self.refuse or []

    def open_handout(self, copy: handout_list.Copy) -> shows.Shown | str:
        return self.refuse or shows.Shown(copy.title, "Copy.")

    def search_handouts(self, player_id: str, words: str) -> set[str] | str:
        del player_id, words
        return self.refuse or set()

    def arrangement(self, player_id: str) -> handout_arrangement.Arrangement | str:
        del player_id
        return self.refuse or handout_arrangement.Arrangement()

    def arrange(self, player_id: str, call: handout_arrangement.Arrange) -> str | None:
        del player_id
        self.arranged.append(call)
        return self.refuse

    def withdraw(self, number: int) -> str | None:
        self.withdrawn.append(number)
        return self.refuse

    def roll(
        self, request: chronicle.RollRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        self.rolled.append(request)
        self.faces.append(faces)
        return self.refuse

    def roll_dice(
        self, request: chronicle.DiceRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        del faces
        self.diced.append(request)
        return self.refuse

    def spend(self, number: int, points: int) -> str | None:
        self.spent.append((number, points))
        return self.refuse

    def answer(
        self,
        number: int,
        character_id: str,
        specialty: bool,
        faces: tuple[int, ...] = (),
    ) -> str | None:
        self.answered.append((number, character_id, specialty))
        self.answer_faces.append(faces)
        return self.refuse

    def say(
        self,
        words: str,
        to: tuple[str, ...],
        links: tuple[references.Ref, ...],
        speaker: str = "",
    ) -> str | None:
        self.linked.append(links)
        self.said.append((words, to))
        self.speakers.append(speaker)
        return self.refuse

    def open_form_roll(
        self, opening: table_rolls.Opening, entered: random.Random | None = None
    ) -> table_rolls.FormRoll:
        self.entered.append(entered)
        if self.opener is None:
            raise ValueError("This table opens no form rolls.")
        return self.opener(opening)

    def show(self, call: chronicle.ShowCall) -> str | None:
        self.shown.append(call)
        return self.refuse

    def open_show(self, entry: chronicle.Entry) -> shows.Shown | str:
        self.opened.append(entry.number)
        return self.refuse or shows.Shown(str(entry.body.get("title", "")), "Copy.")

    def set_scene(self, call: chronicle.SceneCall) -> str | None:
        self.scenes_set.append(call)
        return self.refuse

    def end_scene(self) -> str | None:
        self.scenes_ended += 1
        return self.refuse

    def act(self, call: fight_turns.ActCall) -> str | None:
        self.acted.append(call)
        return self.refuse

    def aegis(self, call: aegis_invites.AegisCall) -> str | None:
        self.aegis_calls.append(call)
        return self.refuse

    def proxy(self, call: tribunal_proxies.Call) -> str | None:
        self.proxy_calls.append(call)
        return self.refuse

    def held(self) -> chronicle.HasEntries | None:
        return self._held

    def played(self, session: Session) -> chronicle.HasEntries | str:
        self.read_played.append(session.id)
        if self.refuse:
            return self.refuse
        return self._played if self._played is not None else chronicle.SeatChronicle()
