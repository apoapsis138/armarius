"""A tomb's Overcome It takes entered dice (Lands of the Nile pp. 32-33,
35, 42, 44): each character's roll against the trap or ward, and each
look for it, goes through the one wrapper (`table_rolls.rolled`), rolled
for the character facing it, Roll for me or I'll roll it, and at a
Session posted to the Chronicle naming the character and the trap or
ward."""

from __future__ import annotations

from typing import Any

import pytest

from ars_magica_manager import chronicle, entered_dice, table_rolls, tombs, viewing
from ars_magica_manager.commands import (
    CANCELLED,
    Confirm,
    Finished,
    Form,
    Question,
    drive,
)
from ars_magica_manager.entered_dice import ENTER, ROLL
from ars_magica_manager.models import Character, Neighbour, Saga, Session
from tests.chronicle_support import Faces as _Faces
from tests.test_egyptian_tombs import _tomb

MARK = "(entered by the storyguide)"


def _saga() -> tuple[Saga, Neighbour]:
    """Gregor (Quickness 1, Perception 2) at the Giant's Grave, with dice
    allowed."""
    place = _tomb()
    place.details["tomb_traps"][0]["spot"] = 9
    gregor = Character(id="gregor", name="Gregor", type="grog")
    gregor.characteristics.quickness = 1
    gregor.characteristics.perception = 2
    saga = Saga(
        id="s",
        name="S",
        neighbours=[place],
        characters=[gregor],
        who_rolls=entered_dice.ALLOWED,
    )
    return saga, place


#: Gregor leaps clear, Qik + Athletics against Drop's 12.
LEAP = {"who": "gregor", "roll": "Qik + Athletics", "action": "leaps"}


def _table(values: dict[str, Any], *faces: int, stop_after: int = 99) -> Any:
    """Answers each step with `values` and I'll roll it, each die box with
    the next face (or stops after `stop_after` boxes), keeping the titles
    of the boxes asked."""
    left = list(faces)
    asked: list[str] = []

    def ask(question: Question) -> Any:
        if isinstance(question, Confirm):
            return True
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            asked.append(question.title)
            if len(asked) > stop_after:
                return CANCELLED
            return {"face": left.pop(0)}
        return {**values, "dice": ENTER}

    ask.asked = asked  # type: ignore[attr-defined]
    return ask


def _rolled(values: dict[str, Any]) -> Any:
    def ask(question: Question) -> Any:
        if isinstance(question, Confirm):
            return True
        return {**values, "dice": ROLL}

    return ask


def _diary(place: Neighbour) -> str:
    return tombs.place_events.diary(place)[-1]["text"]


def test_a_trap_asks_for_the_die_of_the_one_facing_it() -> None:
    saga, place = _saga()
    table = _table(LEAP, 9)
    outcome = drive(tombs.overcome_trap(saga, place, 0), table)
    assert table.asked == ["Gregor Acts: Drop"]
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    # Quickness 1 + Athletics 0 + 9 = 10 against 12.
    assert _diary(place).startswith(
        f"Gregor, leaps, fails (Quickness 1 + Athletics 0 + 9 = 10 against 12). {MARK}"
    )
    assert " ".join(outcome.end).count(MARK) == 1


def test_a_trap_s_entered_die_plays_as_the_same_face_rolled() -> None:
    seeded, seeded_place = _saga()
    drive(tombs.overcome_trap(seeded, seeded_place, 0, _Faces(9)), _rolled(LEAP))
    entered, entered_place = _saga()
    drive(tombs.overcome_trap(entered, entered_place, 0), _table(LEAP, 9))
    assert _diary(entered_place).replace(f" {MARK}", "") == _diary(seeded_place)
    assert MARK not in _diary(seeded_place)


def test_a_ward_asks_for_the_die_of_the_one_facing_it() -> None:
    saga, place = _saga()
    values = {"who": "gregor", "roll": "Sta"}
    table = _table(values, 3)
    drive(tombs.overcome_ward(saga, place, 1), table)
    assert table.asked == ["Gregor Acts: Turn"]
    # Stamina 0 + 3 against Turn's 9 + magnitude 6.
    assert _diary(place).startswith(
        f"Gregor fails (Stamina 0 + 3 = 3 against 15). {MARK}"
    )


def test_looking_for_a_trap_asks_each_looker_s_die() -> None:
    saga, place = _saga()
    values = {**LEAP, "look": True, "light": "Torches or lanterns", "then": tombs.LEAVE}
    table = _table(values, 8)
    drive(tombs.overcome_trap(saga, place, 0), table)
    assert table.asked == ["Gregor looks for Drop"]
    # Perception 2 + Awareness 0 + 8 = 10 against 9: spotted, and left be.
    assert _diary(place) == (
        "Gregor: Perception 2 + Awareness 0 + 8 = 10 against 9: spots it. "
        f"{MARK} Gregor found Drop before it sprang, and left it be."
    )


def test_the_look_goes_in_the_whole_account() -> None:
    saga, place = _saga()
    values = {**LEAP, "look": True, "light": "Torches or lanterns", "then": tombs.DEAL}
    outcome = drive(tombs.overcome_trap(saga, place, 0), _table(values, 3, 9))
    # Perception 2 + 3 = 5 against 9: unseen, so it springs.
    look = f"Gregor: Perception 2 + Awareness 0 + 3 = 5 against 9: sees nothing. {MARK}"
    assert _diary(place).startswith(f"{look} Gregor, leaps, fails")
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end[0] == look


def test_stopping_at_any_box_leaves_the_saga_unchanged() -> None:
    for stop_after in (0, 1):
        saga, place = _saga()
        values = {
            **LEAP,
            "look": True,
            "light": "Torches or lanterns",
            "then": tombs.DEAL,
        }
        drive(
            tombs.overcome_trap(saga, place, 0),
            _table(values, 0, stop_after=stop_after),
        )
        assert tombs.place_events.diary(place) == []
        assert "sprung" not in tombs.traps(place)[0]


def test_the_dice_are_offered_only_while_the_step_rolls() -> None:
    saga, place = _saga()
    opening = tombs.overcome_trap(saga, place, 0)
    assert isinstance(opening, Form)
    dice = next(f for f in opening.fields() if f.key == "dice")
    assert dice.show_if is not None
    assert not dice.show_if({"who": "gregor"})
    assert dice.show_if({"who": "gregor", "look": True})
    step = opening.apply({"who": "gregor", "dice": ROLL})
    assert isinstance(step, Form)
    dice = next(f for f in step.fields() if f.key == "dice")
    assert dice.show_if is not None
    assert dice.show_if({"roll": "Qik + Athletics"})
    assert not dice.show_if({"roll": ""})
    assert not dice.show_if({"roll": "Sta", "fast_cast": True})


def test_no_choice_is_offered_when_the_app_rolls() -> None:
    saga, place = _saga()
    saga.who_rolls = entered_dice.APP_ROLLS
    opening = tombs.overcome_trap(saga, place, 0)
    assert isinstance(opening, Form)
    assert "dice" not in {f.key for f in opening.fields()}


def _tonight(saga: Saga) -> chronicle.Chronicle:
    tonight = Session("tonight")
    saga.sessions.append(tonight)
    return chronicle.begin(saga, tonight, by=viewing.HOST)


def test_at_a_session_each_roll_posts_naming_the_character_and_the_trap() -> None:
    saga, place = _saga()
    book = _tonight(saga)
    values = {
        **LEAP,
        "look": True,
        "light": "Torches or lanterns",
        "then": tombs.SPRINGS,
    }
    drive(tombs.overcome_trap(saga, place, 0), _table(values, 3, 9))
    rolls = [e for e in book.entries if e.kind == chronicle.FORM_ROLL]
    assert [e.body["form"] for e in rolls] == [
        "Gregor looks for Drop",
        "Gregor Acts: Drop",
    ]
    assert [e.body["character_id"] for e in rolls] == ["gregor", "gregor"]
    assert [e.body["faces"] for e in rolls] == [[3], [9]]
    line = chronicle.form_roll_line(rolls[1].body)
    assert (
        "Gregor, leaps, fails (Quickness 1 + Athletics 0 + 9 = 10 against 12)" in line
    )
    assert MARK in line


def test_at_a_session_rolled_for_me_posts_too(monkeypatch: pytest.MonkeyPatch) -> None:
    saga, place = _saga()
    book = _tonight(saga)
    monkeypatch.setattr(table_rolls, "host_source", lambda: _Faces(9))
    drive(tombs.overcome_trap(saga, place, 0), _rolled(LEAP))
    [entry] = [e for e in book.entries if e.kind == chronicle.FORM_ROLL]
    assert entry.body["form"] == "Gregor Acts: Drop" and entry.body["faces"] == [9]
    assert MARK not in chronicle.form_roll_line(entry.body)


def test_a_roll_the_chronicle_couldn_t_keep_is_said(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga, place = _saga()
    _tonight(saga)
    monkeypatch.setattr(
        table_rolls.HostRoll, "finish", lambda *_a: "The Chronicle couldn't be saved."
    )
    outcome = drive(tombs.overcome_trap(saga, place, 0), _table(LEAP, 9))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end[-1] == (
        "Gregor Acts: Drop isn't in the Chronicle: The Chronicle couldn't be saved."
    )
    assert "Chronicle" not in _diary(place)


def _brag(saga: Saga) -> Character:
    """Brag, an Unconscious grog, with Gregor."""
    brag = Character(id="brag", name="Brag", type="grog")
    brag.fatigue_level = "unconscious"
    saga.characters.append(brag)
    return brag


def test_at_a_session_one_who_can_t_roll_is_asked_again_not_ended() -> None:
    saga, place = _saga()
    brag = _brag(saga)
    _tonight(saga)
    gregor = saga.characters[0]
    obstacle = tombs._trap_obstacle(tombs.traps(place)[0])
    spring = tombs.Springing(saga, place, obstacle, [gregor, brag])
    spring.acted.append(tombs.Acted(gregor, "Gregor makes no roll.", False))
    turn = tombs.action_form(spring)
    assert turn.validate is not None
    assert turn.validate({"roll": "Qik + Athletics"}) == "Brag is Unconscious."
    assert turn.validate({"roll": ""}) is None


def test_at_a_session_every_looker_is_checked_before_any_look() -> None:
    saga, place = _saga()
    _brag(saga)
    _tonight(saga)
    opening = tombs.overcome_trap(saga, place, 0)
    assert isinstance(opening, Form) and opening.validate is not None
    values = {"who": "gregor", "with_brag": True, "look": True}
    assert opening.validate(values) == "Brag is Unconscious."
    assert opening.validate({**values, "look": False}) is None


def test_a_ward_deleted_while_its_dice_are_entered_ends_saying_so() -> None:
    saga, place = _saga()
    command = tombs.overcome_ward(saga, place, 1)
    assert isinstance(command, Form)
    step = command.apply({"who": "gregor", "dice": ROLL})
    assert isinstance(step, Form)
    die_box = step.apply({"roll": "Sta", "dice": ENTER})
    assert isinstance(die_box, Form)
    del tombs.wards(place)[1]
    said = die_box.apply({"face": 3})
    assert isinstance(said, list) and "gone" in " ".join(said)
    assert tombs.place_events.diary(place) == []
