"""Free roll, the sheet's Roll and `/roll` with entered dice: under Entered dice allowed a Free roll offers "I'll roll it"; under Every
die entered it asks for its die with no choice, and `/roll` does too. The
faces go to the Chronicle at the host, the line marked "(entered by ...)"
(DE p. 7: a stress 1 is rolled again and doubled, a first 0 calls for its
botch dice)."""

from __future__ import annotations

import secrets
from typing import Any

import pytest
from chronicle_support import begun

from ars_magica_manager import chronicle, chronicle_commands, entered_dice, host_table
from ars_magica_manager.commands import Finished, Form, Question, drive
from ars_magica_manager.entered_dice import ALLOWED, APP_ROLLS, ENTER, EVERY_DIE
from ars_magica_manager.forms import free_roll, sheet_roll
from ars_magica_manager.remote import seat_session
from ars_magica_manager.viewing import HOST


class _NoDraw:
    def __init__(self) -> None:
        raise AssertionError("the app drew a die")


@pytest.fixture
def no_draw(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(secrets, "SystemRandom", _NoDraw)


def _table(*faces: int, dice: str = ENTER) -> tuple[list[str], Any]:
    asked: list[str] = []
    left = list(faces)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        fields = question.fields()
        keys = [f.key for f in fields]
        if "face" in keys:
            asked.append(question.title)
            return {"face": left.pop(0), **{f"again_{i}": None for i in (1, 2, 3)}}
        values = {f.key: f.value for f in fields}
        if "dice" in keys:
            values["dice"] = dice
        return values

    return asked, ask


def _free_roll(setting: str) -> tuple[Form, chronicle.Chronicle]:
    saga, session, book = begun()
    saga.who_rolls = setting
    table = host_table.HostTable(saga, session, HOST)
    return free_roll.free_roll_form(saga, session, HOST, table.roll), book


def test_the_free_roll_offers_the_dice_choice_only_when_allowed() -> None:
    for setting, offered in ((APP_ROLLS, False), (ALLOWED, True), (EVERY_DIE, False)):
        form, _book = _free_roll(setting)
        assert ("dice" in {f.key for f in form.fields()}) is offered


@pytest.mark.usefixtures("no_draw")
def test_i_ll_roll_it_asks_for_the_die_and_marks_the_line() -> None:
    form, book = _free_roll(ALLOWED)
    asked, ask = _table(7)
    assert isinstance(drive(form, ask), Finished)
    assert asked == ["Free roll"]
    entry = book.entries[-1]
    assert entry.kind == chronicle.ROLL
    assert entry.body["faces"] == [7]
    assert entry.body["entered_by"] == "the storyguide"
    line = chronicle.KINDS[chronicle.ROLL].line(entry.body)
    assert line.endswith("(entered by the storyguide)")


@pytest.mark.usefixtures("no_draw")
def test_under_every_die_entered_the_free_roll_asks_with_no_choice() -> None:
    form, book = _free_roll(EVERY_DIE)
    # A stress 1 asks for the next throw: 1, then 4, doubled to 8.
    asked, ask = _table(1, 4)

    def answer(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            asked.append(question.title)
            return {"face": 1, "again_1": 4, "again_2": None, "again_3": None}
        return ask(question)

    drive(form, answer)
    assert asked == ["Free roll"]
    assert book.entries[-1].body["faces"] == [1, 4]
    assert book.entries[-1].body["die"] == 8


def test_roll_for_me_draws_as_ever() -> None:
    form, book = _free_roll(ALLOWED)
    asked, ask = _table(dice=entered_dice.ROLL)
    drive(form, ask)
    assert asked == []
    assert "entered_by" not in book.entries[-1].body


def _at(setting: str) -> tuple[chronicle_commands.At, chronicle.Chronicle]:
    saga, session, book = begun()
    saga.who_rolls = setting
    table = host_table.HostTable(saga, session, HOST)
    return chronicle_commands.At(saga, session, HOST, table, ""), book


@pytest.mark.usefixtures("no_draw")
def test_under_every_die_entered_slash_roll_asks_for_the_die() -> None:
    at, book = _at(EVERY_DIE)
    before = len(book.entries)
    done = chronicle_commands.run_line(at, "/roll +3 for the wall", ())
    assert done.refused is None and done.then is not None
    assert len(book.entries) == before
    asked, ask = _table(6)
    drive(done.then, ask)
    assert asked == ["The wall"]
    assert book.entries[-1].body["total"] == 9
    assert book.entries[-1].body["entered_by"] == "the storyguide"


def test_under_every_die_entered_a_roll_that_can_t_be_made_is_refused_on_the_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    at, book = _at(EVERY_DIE)
    before = len(book.entries)

    def cannot(*_args: object) -> None:
        raise ValueError("No one to roll for.")

    monkeypatch.setattr(chronicle, "rolled_for", cannot)
    done = chronicle_commands.run_line(at, "/roll +3", ())
    assert done.refused == "No one to roll for."
    assert done.then is None
    assert len(book.entries) == before


def _other_dice(*faces: int) -> tuple[list[Form], Any]:
    asked: list[Form] = []

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        asked.append(question)
        return {f"face_{i}": face for i, face in enumerate(faces, 1)}

    return asked, ask


@pytest.mark.usefixtures("no_draw")
def test_under_every_die_entered_other_dice_ask_for_their_faces() -> None:
    at, book = _at(EVERY_DIE)
    before = len(book.entries)
    done = chronicle_commands.run_line(at, "/roll 3d6+1 for the bridge", ())
    assert done.refused is None and done.then is not None
    assert len(book.entries) == before
    asked, ask = _other_dice(6, 1, 4)
    drive(done.then, ask)
    [form] = asked
    assert [f.key for f in form.fields()] == ["face_1", "face_2", "face_3"]
    assert "1 to 6" in form.fields()[0].hint
    entry = book.entries[-1]
    assert entry.kind == chronicle.DICE_ROLL
    assert (entry.body["faces"], entry.body["total"]) == ([6, 1, 4], 12)
    assert entry.body["entered_by"] == "the storyguide"
    line = chronicle.dice_roll_line(entry.body)
    assert line.endswith("3d6+1: 6, 1, 4, +1 = 12 (entered by the storyguide)")


def test_another_die_s_face_must_be_one_of_its_sides() -> None:
    at, _book = _at(EVERY_DIE)
    done = chronicle_commands.run_line(at, "/roll 2d4", ())
    assert isinstance(done.then, Form)
    problem = done.then.validate({"face_1": 0, "face_2": 3})
    assert problem is not None and "1 to 4" in problem
    assert done.then.validate({"face_1": 4, "face_2": 3}) is None


def test_a_host_refuses_other_dice_whose_faces_don_t_fit() -> None:
    at, book = _at(EVERY_DIE)
    before = len(book.entries)
    request = chronicle.DiceRequest(2, 6)
    assert at.table.roll_dice(request, (3,)) is not None
    assert at.table.roll_dice(request, (3, 7)) is not None
    assert len(book.entries) == before


def test_slash_roll_is_the_app_s_while_entered_dice_are_only_allowed() -> None:
    at, book = _at(ALLOWED)
    done = chronicle_commands.run_line(at, "/roll +3", ())
    assert done.refused is None and done.then is None
    assert "entered_by" not in book.entries[-1].body


def test_the_host_refuses_faces_that_no_longer_fit_the_roll() -> None:
    saga, session, book = begun()
    saga.who_rolls = EVERY_DIE
    table = host_table.HostTable(saga, session, HOST)
    before = len(book.entries)
    # A stress 0 calls for a botch die that wasn't entered (the roll changed
    # while its faces were asked for); a simple die takes one face, not two.
    short = table.roll(chronicle.RollRequest(stress=True, botch_dice=1), (0,))
    extra = table.roll(chronicle.RollRequest(stress=False), (4, 5))
    assert short == host_table.FACES_CHANGED
    assert extra == host_table.FACES_CHANGED
    assert len(chronicle.read(saga, session).entries) == before


class _Seat:
    """A seat's session, as far as the Table asks it: what each verb sent."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, tuple[int, ...]]] = []

    def roll(self, request: object, faces: tuple[int, ...] = ()) -> None:
        self.sent.append(("roll", faces))

    def roll_dice(self, request: object, faces: tuple[int, ...] = ()) -> None:
        self.sent.append(("dice", faces))

    def answer(
        self, number: int, cid: str, specialty: bool, faces: tuple[int, ...] = ()
    ) -> None:
        self.sent.append(("answer", faces))


def test_a_remote_seat_sends_the_faces_entered_there_to_the_host() -> None:
    seat = _Seat()
    table = seat_session.SeatTable(seat, begun()[2])  # type: ignore[arg-type]
    table.roll(chronicle.RollRequest(), (5,))
    table.roll_dice(chronicle.DiceRequest(2, 6), (3, 4))
    table.answer(7, "aelfric", False, (1, 8))
    assert seat.sent == [("roll", (5,)), ("dice", (3, 4)), ("answer", (1, 8))]


@pytest.mark.usefixtures("no_draw")
def test_under_every_die_entered_the_sheet_s_roll_asks_for_the_die() -> None:
    saga, _session, book = begun()
    saga.who_rolls = EVERY_DIE
    form = sheet_roll.roll_form(saga, saga.characters[0])
    assert isinstance(form, Form)
    assert "dice" not in {f.key for f in form.fields()}
    asked, ask = _table(5)
    drive(form, ask)
    assert asked == ["Aelfric"]
    roll = next(e for e in reversed(book.entries) if e.kind == chronicle.ROLL)
    assert roll.body["entered_by"] == "the storyguide"
