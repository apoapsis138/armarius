"""The one wrapper for entered dice (table_rolls.rolled; ADR 0032 as
amended): a form says how to rebuild itself against a saga, and "I'll roll
it" plays it on a copy with the faces so far, asks for each whole die it
lacks in growing boxes, then plays it for real on the saga. Ars Magica
Definitive Edition p. 7, Die Rolls (a stress 1 is rolled again and
doubled; a first 0 calls for the situation's botch dice); the Errata has
nothing on these."""

from __future__ import annotations

import random
from collections.abc import Iterator
from typing import Any

import pytest

from ars_magica_manager import (
    at_table,
    chronicle,
    entered_dice,
    table_rolls,
    table_rules,
    viewing,
)
from ars_magica_manager.commands import (
    CANCELLED,
    Finished,
    Form,
    Question,
    drive,
    notes,
)
from ars_magica_manager.entered_dice import ENTER, ROLL
from ars_magica_manager.models import Character, Player, Saga, Session
from ars_magica_manager.rules import dice

HOST = viewing.HOST
ALLOWED = entered_dice.ALLOWED


class Faces(random.Random):
    """A d10 that shows the given faces in turn."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return self.faces.pop(0)


def _build(on: Saga, source: random.Random) -> Form:
    """A roll of a stress die with two botch dice that renames the saga."""

    def apply(_values: dict[str, Any]) -> list[str]:
        dice.rolling(source, "Bero's Defence")
        die = dice.stress_die(source, 2)
        on.name = f"rolled {die.value} with {die.botches} botches"
        return notes(f"Bero rolled {die.value}.")

    return Form("Defend", list, apply, save_label="Roll")


def _saga() -> Saga:
    bero = Character(id="bero", name="Bero", type="grog")
    return Saga(id="s", name="S", characters=[bero], who_rolls=ALLOWED)


class _Table:
    """Chooses I'll roll it, then types each prompt's faces in turn (or
    stops after `stop_after` prompts), keeping what each prompt showed."""

    def __init__(self, *rolls: dict[str, int], stop_after: int = 99) -> None:
        self.rolls = list(rolls)
        self.asked: list[str] = []
        self.stop_after = stop_after
        self.values: dict[str, Any] = {}

    def __call__(self, question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            self.asked.append(question.title)
            if len(self.asked) > self.stop_after:
                return CANCELLED
            return self.rolls.pop(0)
        return {**self.values, "dice": ENTER}


def test_the_choice_is_offered_beside_the_form_s_own_fields() -> None:
    form = table_rolls.rolled(_saga(), _build)
    assert [f.key for f in form.fields()] == ["dice"]


def test_no_choice_when_the_app_rolls() -> None:
    saga = _saga()
    saga.who_rolls = entered_dice.APP_ROLLS
    assert table_rolls.rolled(saga, _build).fields() == []


def test_every_die_entered_asks_for_the_dice_with_no_choice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = _saga()
    saga.who_rolls = entered_dice.EVERY_DIE
    monkeypatch.setattr(table_rolls, "plain_source", _no_draw)
    form = table_rolls.rolled(saga, _build)
    assert form.fields() == []
    asked: list[str] = []

    def table(question: Question) -> Any:
        assert isinstance(question, Form)
        asked.append(question.title)
        return {"face": 6} if question.title == "Bero's Defence" else {}

    drive(form, table)
    # The form itself, then its die.
    assert asked == ["Defend", "Bero's Defence"]
    assert saga.name == "rolled 6 with 0 botches"


def _no_draw() -> random.Random:
    raise AssertionError("Under Every die entered the app draws no die.")


def _seeded(saga: Saga, monkeypatch: pytest.MonkeyPatch, *faces: int) -> Any:
    """The form rolled for me, its dice the given faces."""
    monkeypatch.setattr(table_rolls, "plain_source", lambda: Faces(*faces))
    return table_rolls.rolled(saga, _build).apply({"dice": ROLL})


def test_roll_for_me_rolls_as_before(monkeypatch: pytest.MonkeyPatch) -> None:
    saga = _saga()
    told = _seeded(saga, monkeypatch, 6)
    assert saga.name == "rolled 6 with 0 botches"
    assert told == ["Bero rolled 6.", "Stress die 6"]


def test_a_whole_die_is_asked_in_one_prompt_named_for_the_roll() -> None:
    saga = _saga()
    table = _Table({"face": 1, "again_1": 1, "again_2": 4})
    drive(table_rolls.rolled(saga, _build), table)
    assert table.asked == ["Bero's Defence"]
    assert saga.name == "rolled 16 with 0 botches"


@pytest.mark.parametrize(
    "typed",
    [
        {"face": 7},
        {"face": 1, "again_1": 0},
        {"face": 1, "again_1": 1, "again_2": 3},
        {"face": 0, "botch_1": 4, "botch_2": 0},
        {"face": 0, "botch_1": 4, "botch_2": 5},
    ],
)
def test_entered_faces_play_as_the_same_faces_rolled(
    typed: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    keys = ("face", "again_1", "again_2", "botch_1", "botch_2")
    seeded = _saga()
    rolled = _seeded(seeded, monkeypatch, *(typed[k] for k in keys if k in typed))
    entered = _saga()
    outcome = drive(table_rolls.rolled(entered, _build), _Table(typed))
    assert entered.name == seeded.name
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end[0] == rolled[0]
    assert outcome.end[-1] == f"{rolled[-1]} (entered by the storyguide)"


def test_a_roll_stopped_at_its_box_leaves_the_saga_unchanged() -> None:
    saga = _saga()
    drive(table_rolls.rolled(saga, _build), _Table(stop_after=0))
    assert saga.name == "S"


def test_a_roll_needing_a_further_run_of_ones_asks_again() -> None:
    saga = _saga()
    table = _Table({"face": 1, "again_1": 1, "again_2": 1, "again_3": 1}, {"face": 2})
    drive(table_rolls.rolled(saga, _build), table)
    assert table.asked == ["Bero's Defence", "Bero's Defence"]
    assert saga.name == "rolled 32 with 0 botches"


# -- at the table --


@pytest.fixture
def session() -> Iterator[tuple[Saga, chronicle.Chronicle]]:
    saga = _saga()
    saga.sessions.append(Session("tonight"))
    book = chronicle.begin(saga, saga.sessions[-1], by=HOST)
    yield saga, book


def _form_rolls(book: chronicle.Chronicle) -> list[chronicle.Entry]:
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL]


def test_i_ll_roll_it_is_offered_during_a_session(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    saga, _ = session
    keys = [f.key for f in table_rolls.rolled(saga, _build).fields()]
    assert "dice" in keys and table_rolls.VISIBILITY in keys


def test_entered_dice_at_the_table_go_to_the_chronicle_marked(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    saga, book = session
    table = _Table({"face": 5})
    table.values = {table_rolls.VISIBILITY: chronicle.PUBLIC}
    drive(table_rolls.rolled(saga, _build), table)
    [entry] = _form_rolls(book)
    assert entry.body["faces"] == [5]
    # Who entered the dice is kept apart, and marks the dice, not the result.
    assert entry.body["entered_by"] == "the storyguide"
    assert entry.body["lines"] == ["Bero rolled 5."]
    assert chronicle.form_roll_line(entry.body) == (
        "Defend: Stress die 5 (entered by the storyguide); Bero rolled 5."
    )
    assert saga.name == "rolled 5 with 0 botches"


def test_a_trial_at_the_table_writes_nothing_to_the_chronicle(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    saga, book = session
    table = _Table(stop_after=0)
    table.values = {table_rolls.VISIBILITY: chronicle.PUBLIC}
    drive(table_rolls.rolled(saga, _build), table)
    assert _form_rolls(chronicle.read(saga, saga.sessions[-1])) == []
    assert _form_rolls(book) == []


def test_a_blind_roll_s_dice_are_the_storyguide_s_to_enter(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    saga, _ = session
    ann = Player("ann", "Ann", "player")
    saga.players = [ann]
    viewing.use(viewing.Viewer(viewing.PLAYER, ann))
    try:
        table = _Table({"face": 5})
        table.values = {table_rolls.VISIBILITY: chronicle.BLIND}
        outcome = drive(table_rolls.rolled(saga, _build), table)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert table.asked == []
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "storyguide" in " ".join(outcome.end)
    assert saga.name == "S"


def test_the_storyguide_enters_a_blind_roll_s_dice(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    saga, book = session
    table = _Table({"face": 5})
    table.values = {table_rolls.VISIBILITY: chronicle.BLIND}
    drive(table_rolls.rolled(saga, _build), table)
    [entry] = _form_rolls(book)
    assert entry.body["faces"] == [5]
    assert saga.name == "rolled 5 with 0 botches"


def test_a_roll_the_person_may_not_make_is_refused_before_its_dice(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    saga, _ = session
    ann = Player("ann", "Ann", "player")
    saga.players = [ann]  # Ann doesn't play Bero tonight
    viewing.use(viewing.Viewer(viewing.PLAYER, ann))
    try:
        table = _Table({"face": 5})
        table.values = {table_rolls.VISIBILITY: chronicle.PUBLIC}
        outcome = drive(table_rolls.rolled(saga, _build, character_id="bero"), table)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert table.asked == []
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert saga.name == "S"


def test_a_roll_drawing_another_s_dice_is_theirs_to_enter_too(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    """A roll with both sides' dice (a Certamen duel) asks whether the
    person may roll for the other side as well."""
    saga, _ = session
    ann = Player("ann", "Ann", "player")
    saga.players = [ann]  # Ann doesn't play Bero tonight
    viewing.use(viewing.Viewer(viewing.PLAYER, ann))
    try:
        table = _Table({"face": 5})
        table.values = {table_rolls.VISIBILITY: chronicle.PUBLIC}
        form = table_rolls.rolled(saga, _build, also=lambda _values: ["bero"])
        outcome = drive(form, table)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert table.asked == []
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert saga.name == "S"


@pytest.mark.parametrize("entered", [True, False], ids=["allowed", "app-rolls"])
def test_roll_for_me_drawing_another_s_dice_is_theirs_to_roll_too(
    session: tuple[Saga, chronicle.Chronicle], entered: bool
) -> None:
    """Roll for me at a Session asks of the other side (`also`) what it
    asks of the roll's own character: a player can't draw the dice of a
    Disputatio's other disputant whom someone else plays."""
    saga, book = session
    if not entered:
        saga.who_rolls = entered_dice.APP_ROLLS
    ann = Player("ann", "Ann", "player")
    saga.players = [ann]  # Ann doesn't play Bero tonight
    viewing.use(viewing.Viewer(viewing.PLAYER, ann))
    try:
        form = table_rolls.rolled(saga, _build, also=lambda _values: ["bero"])
        told = form.apply({"dice": ROLL, table_rolls.VISIBILITY: chronicle.PUBLIC})
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert told == [table_rules.NOT_YOURS_TO_ROLL]
    assert saga.name == "S"
    assert _form_rolls(book) == []


@pytest.mark.parametrize("entered", [True, False], ids=["allowed", "app-rolls"])
def test_roll_for_me_away_from_the_scene_is_theirs_to_roll_too(
    session: tuple[Saga, chronicle.Chronicle], entered: bool
) -> None:
    """Roll for me on a roll made away from any scene asks of its own
    character what I'll roll it asks: a player can't roll a career for a
    character someone else plays tonight."""
    saga, _ = session
    if not entered:
        saga.who_rolls = entered_dice.APP_ROLLS
    ann = Player("ann", "Ann", "player")
    saga.players = [ann]  # Ann doesn't play Bero tonight
    viewing.use(viewing.Viewer(viewing.PLAYER, ann))
    try:
        form = table_rolls.away(saga, _build, character_id="bero")
        told = form.apply({"dice": ROLL})
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert told == [table_rules.NOT_YOURS_TO_ROLL]
    assert saga.name == "S"


def test_a_roll_made_away_from_the_scene_shows_its_dice_and_never_posts(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    """A roll a person starts away from any scene (a season's business, a
    workshop): no Who sees it, its dice under its result, the Chronicle
    untouched, entered or rolled for them."""
    saga, book = session
    form = table_rolls.away(saga, _build, character_id="bero", where="Bero")
    assert [f.key for f in form.fields()] == ["dice"]
    table = _Table({"face": 5})
    outcome = drive(form, table)
    assert isinstance(outcome, Finished)
    assert outcome.end == ["Bero rolled 5.", "Stress die 5 (entered by the storyguide)"]
    assert table.asked == ["Bero's Defence"]
    assert _form_rolls(book) == []


def _rolls_nothing(on: Saga, _source: random.Random) -> Form:
    def apply(_values: dict[str, Any]) -> list[str]:
        on.name = "agreed"
        return notes("The lord agrees.")

    return Form("Bargain", list, apply, save_label="Save")


def test_i_ll_roll_it_on_a_roll_needing_no_die_plays_it_unmarked(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    """Nothing to enter: no box and no mark, at the table or not."""
    saga, _ = session
    table = _Table()
    table.values = {table_rolls.VISIBILITY: chronicle.PUBLIC}
    outcome = drive(table_rolls.rolled(saga, _rolls_nothing), table)
    assert table.asked == []
    assert isinstance(outcome, Finished) and outcome.end == ["The lord agrees."]
    assert saga.name == "agreed"


def _gone(_on: Saga, _source: random.Random) -> Form:
    def apply(_values: dict[str, Any]) -> list[str]:
        raise entered_dice.Gone(entered_dice.GONE)

    return Form("Duel", list, apply, save_label="Duel")


def test_a_record_gone_before_roll_for_me_says_so() -> None:
    told = table_rolls.rolled(_saga(), _gone).apply({"dice": ROLL})
    assert told == [entered_dice.GONE]


def test_entered_dice_drawn_then_cancelled_are_marked_in_the_chronicle(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    saga, book = session

    def build(on: Saga, source: random.Random) -> Form:
        def apply(_values: dict[str, Any]) -> list[str]:
            dice.stress_die(source)
            if on is saga:  # the real play fails after its die is drawn
                raise ValueError("the roll failed")
            return notes("tried")

        return Form("Defend", list, apply, save_label="Roll")

    table = _Table({"face": 5})
    table.values = {table_rolls.VISIBILITY: chronicle.PUBLIC}
    with pytest.raises(ValueError, match="the roll failed"):
        drive(table_rolls.rolled(saga, build), table)
    [entry] = _form_rolls(book)
    assert entry.body["faces"] == [5]
    assert entry.body["lines"] == []
    assert chronicle.form_roll_line(entry.body) == (
        "Defend: Stress die 5 (entered by the storyguide); drawn, then cancelled."
    )


def test_a_real_play_needing_a_die_its_trial_didn_t_says_what_it_left() -> None:
    saga = _saga()

    def build(on: Saga, source: random.Random) -> Form:
        def apply(_values: dict[str, Any]) -> list[str]:
            dice.stress_die(source)
            on.name = "changed"
            if on is saga:  # the real play draws one more than its trial
                dice.stress_die(source)
            return notes("done")

        return Form("Defend", list, apply, save_label="Roll")

    outcome = drive(table_rolls.rolled(saga, build), _Table({"face": 5}))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    said = " ".join(outcome.end)
    assert "may have changed" in said


def test_faces_a_changed_roll_no_longer_takes_are_refused_before_it_plays() -> None:
    """The saga changed while the dice were entered and the roll now takes
    fewer: nothing is rolled, as the host's table refuses such faces."""
    saga = _saga()

    def build(on: Saga, source: random.Random) -> Form:
        def apply(_values: dict[str, Any]) -> list[str]:
            dice.simple_die(source)
            if on.name == "S":
                dice.simple_die(source)
            on.name = "rolled"
            return notes("done")

        return Form("Defend", list, apply, save_label="Roll")

    class Changing(_Table):
        def __call__(self, question: Question) -> Any:
            if len(self.asked) == 1:
                saga.name = "changed"  # before the second face is given
            return super().__call__(question)

    outcome = drive(table_rolls.rolled(saga, build), Changing({"face": 5}, {"face": 6}))
    assert isinstance(outcome, Finished)
    assert outcome.end == [table_rolls.FACES_CHANGED]
    assert saga.name == "changed"


def test_a_real_play_leaving_faces_unused_says_so() -> None:
    saga = _saga()

    def build(on: Saga, source: random.Random) -> Form:
        def apply(_values: dict[str, Any]) -> list[str]:
            dice.simple_die(source)
            if on is not saga:  # the trial draws one more than the real play
                dice.simple_die(source)
            return notes("done")

        return Form("Defend", list, apply, save_label="Roll")

    outcome = drive(table_rolls.rolled(saga, build), _Table({"face": 5}, {"face": 6}))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end[-1] == table_rolls.FACES_LEFT_OVER


def test_a_real_play_ending_with_nothing_to_tell_still_says_faces_went_unused() -> None:
    saga = _saga()

    def build(on: Saga, source: random.Random) -> Form:
        def apply(_values: dict[str, Any]) -> None:
            dice.simple_die(source)
            if on is not saga:  # the trial draws one more than the real play
                dice.simple_die(source)

        return Form("Defend", list, apply, save_label="Roll")

    outcome = drive(table_rolls.rolled(saga, build), _Table({"face": 5}, {"face": 6}))
    assert isinstance(outcome, Finished)
    assert outcome.end == [table_rolls.FACES_LEFT_OVER]


class _Seat:
    """A Remote seat's Table, only as far as the choice looks."""


def test_a_remote_seat_is_offered_the_choice(
    session: tuple[Saga, chronicle.Chronicle],
) -> None:
    saga, _ = session
    at_table.use_seat(_Seat())  # type: ignore[arg-type]
    try:
        keys = [f.key for f in table_rolls.rolled(saga, _build).fields()]
    finally:
        at_table.use_seat(None)
    assert "dice" in keys
