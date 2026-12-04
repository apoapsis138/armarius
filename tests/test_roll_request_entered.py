"""Answering a Roll request with entered dice (roll_request.answer_roll):
while the saga lets people enter their own dice, the one answering gets
"Roll for me / I'll roll it" (Entered dice allowed) or the die's boxes
straight away (Every die entered), and the faces go to the Table with the
answer; a Blind request answered by a player is rolled by the app at the
host, since a Blind roll's dice are the storyguide's to enter."""

from __future__ import annotations

from typing import Any

import pytest
from chronicle_support import begun

from ars_magica_manager import chronicle, entered_dice, host_table
from ars_magica_manager.commands import Act, Finished, Form, Question, Refuse, drive
from ars_magica_manager.entered_dice import ALLOWED, APP_ROLLS, ENTER, EVERY_DIE
from ars_magica_manager.forms import roll_request
from ars_magica_manager.viewing import HOST


class _Sent:
    """The Table's answer, as far as the form calls it: the faces sent."""

    def __init__(self) -> None:
        self.faces: list[tuple[int, ...]] = []

    def __call__(self, faces: tuple[int, ...]) -> str | None:
        self.faces.append(faces)
        return None


def _asked(setting: str, visibility: str = chronicle.PUBLIC, who: str = "ana") -> Any:
    saga, session, book = begun()
    saga.who_rolls = setting
    number = chronicle.request_rolls(
        book,
        saga,
        session,
        chronicle.RollCall(
            characters=("aelfric",),
            characteristic="Perception",
            visibility=visibility,
        ),
        by=HOST,
    ).number
    sent = _Sent()
    found = roll_request.answer_roll(
        book, saga, session, number, "aelfric", who, specialty=False, submit=sent
    )
    return found, sent


def _faces(*faces: int, dice: str = ENTER) -> Any:
    left = list(faces)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        fields = question.fields()
        keys = {f.key for f in fields}
        if "face" in keys:
            return {"face": left.pop(0), **{f"again_{i}": None for i in (1, 2, 3)}}
        values = {f.key: f.value for f in fields}
        values["dice"] = dice
        return values

    return ask


def _ask_nothing(question: Question) -> Any:
    raise AssertionError(f"nothing to ask, asked {question}")


def test_while_the_app_rolls_the_answer_is_sent_with_no_faces() -> None:
    found, sent = _asked(APP_ROLLS)
    assert isinstance(found, Act)
    assert sent.faces == []
    assert drive(found, _ask_nothing) == Finished([])
    assert sent.faces == [()]


def test_a_refused_answer_sent_to_the_host_says_why() -> None:
    saga, session, book = begun()
    number = chronicle.request_rolls(
        book,
        saga,
        session,
        chronicle.RollCall(characters=("aelfric",), characteristic="Perception"),
        by=HOST,
    ).number
    found = roll_request.answer_roll(
        book,
        saga,
        session,
        number,
        "aelfric",
        "ana",
        specialty=False,
        submit=lambda _faces: "The saga can't be read just now.",
    )
    assert drive(found, _ask_nothing) == Finished(["The saga can't be read just now."])


def test_while_entered_dice_are_allowed_the_answer_offers_the_choice() -> None:
    found, sent = _asked(ALLOWED)
    assert isinstance(found, Form)
    assert "dice" in {f.key for f in found.fields()}
    assert sent.faces == []
    assert isinstance(drive(found, _faces(7)), Finished)
    assert sent.faces == [(7,)]


def test_roll_for_me_sends_the_answer_with_no_faces() -> None:
    found, sent = _asked(ALLOWED)
    drive(found, _faces(dice=entered_dice.ROLL))
    assert sent.faces == [()]


def test_under_every_die_entered_the_answer_asks_for_its_die() -> None:
    found, sent = _asked(EVERY_DIE)
    asked: list[set[str]] = []
    ask = _faces(4)

    def noting(question: Question) -> Any:
        assert isinstance(question, Form)
        asked.append({f.key for f in question.fields()})
        return ask(question)

    drive(found, noting)
    assert asked and "face" in asked[0]
    assert sent.faces == [(4,)]


@pytest.mark.parametrize("setting", [ALLOWED, EVERY_DIE])
def test_a_players_blind_answer_is_the_app_s(setting: str) -> None:
    found, sent = _asked(setting, chronicle.BLIND)
    assert isinstance(found, Act)
    drive(found, _ask_nothing)
    assert sent.faces == [()]


def test_the_storyguide_s_blind_answer_is_entered() -> None:
    found, sent = _asked(EVERY_DIE, chronicle.BLIND, who=HOST)
    drive(found, _faces(6))
    assert sent.faces == [(6,)]


def test_at_the_host_the_answer_s_faces_are_marked_entered_there() -> None:
    saga, session, book = begun()
    saga.who_rolls = EVERY_DIE
    number = chronicle.request_rolls(
        book,
        saga,
        session,
        chronicle.RollCall(characters=("aelfric",), characteristic="Perception"),
        by=HOST,
    ).number
    table = host_table.HostTable(saga, session, HOST)
    assert table.answer(number, "aelfric", False, (5,)) is None
    [answer] = chronicle.answers(book, number)
    assert answer.body["faces"] == [5]
    assert answer.body["entered_by"] == "the storyguide"


def test_an_answer_that_can_t_be_made_says_why_and_sends_nothing() -> None:
    found, sent = _asked(EVERY_DIE, who="ben")
    assert found == Refuse("Roll", "Another Player rolls for that character.")
    assert sent.faces == []
