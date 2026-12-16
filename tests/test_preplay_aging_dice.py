"""Pre-play aging and the Grogs Aging Chart take entered dice: the
worksheet's Roll pre-play aging and Use the Grogs Aging Chart go through
the one wrapper off the table (table_rolls.away), and I'll roll it opens
Advance Season's dice table (forms/season_dice): a row a year, any Crisis
following on, or a row a decade for the chart's Apparent Age die.

Rules: aging from the Winter after 35, a stress die (no botch) + age/10
(round up) - Living Conditions - Longevity Ritual, a Crisis a simple die
(Ars Magica Definitive Edition pp. 391-392); the chart's Apparent Age a
simple die a decade (Grogs p. 65). The Errata's only note here, that the
Crisis table's survival rolls are stress (ArM5 p. 170), is in the
Definitive Edition already. Stopping at any box and entered faces playing
as rolled ones are in test_entered_dice_forms's guard."""

from __future__ import annotations

from typing import Any

import pytest

from ars_magica_manager import entered_dice, table_rolls
from ars_magica_manager.commands import (
    CANCELLED,
    Finished,
    Form,
    Question,
    Then,
    drive,
)
from ars_magica_manager.entered_dice import ALLOWED, ENTER, EVERY_DIE, WhoRolls
from ars_magica_manager.forms import season_dice
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.models import (
    AnimalForm,
    Character,
    CharacterType,
    Covenant,
    Saga,
)

MARK = "(entered by the storyguide)"


def _saga(
    age: int, who_rolls: WhoRolls = ALLOWED, kind: CharacterType = "grog"
) -> Saga:
    paul = Character(
        id="g1", name="Paul", type=kind, covenant_id="cov1", in_creation=True
    )
    paul.background.year_born = 1220 - age
    return Saga(
        id="s",
        name="Saga",
        covenants=[Covenant(id="cov1", saga_id="s", name="Keep")],
        characters=[paul],
        who_rolls=who_rolls,
    )


def _paul(saga: Saga) -> Character:
    found = saga.character("g1")
    assert found is not None
    return found


def _rows(form: Form) -> list[str]:
    return [str(f.value) for f in form.fields() if f.key.startswith("_row_")]


def _faces(form: Form, face: int) -> dict[str, Any]:
    """Every row I'll roll it, `face` in each box shown."""
    fields = form.fields()
    shown = {f.key: f.value for f in fields if f.kind != "info"}
    typed = {f.key: face for f in fields if f.key.startswith(("face_", "botch_"))}
    if season_dice.SET_ALL in shown:
        shown[season_dice.SET_ALL] = ENTER
    return {**shown, **typed}


def _entered(saga: Saga, command: Any, face: int) -> Any:
    """I'll roll it, then `face` in every box of every table."""

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        keys = [f.key for f in question.fields()]
        if season_dice.SET_ALL in keys or season_dice.APP_REST in keys:
            return _faces(question, face)
        return {f.key: f.value for f in question.fields()} | {"dice": ENTER}

    return drive(command, ask)


def _table(command: Any, values: dict[str, Any] | None = None) -> Form:
    assert isinstance(command, Form)
    shown = {f.key: f.value for f in command.fields()}
    found = command.apply({**shown, **(values or {}), "dice": ENTER})
    assert isinstance(found, Form)
    return found


# -- pre-play aging --


def test_pre_play_aging_offers_the_dice_choice() -> None:
    saga = _saga(37)
    command = wf.roll_pre_play_aging(saga, _paul(saga))
    assert isinstance(command, Form)
    assert "dice" in [f.key for f in command.fields()]


def test_i_ll_roll_it_opens_one_table_a_row_a_year() -> None:
    saga = _saga(38)
    table = _table(wf.roll_pre_play_aging(saga, _paul(saga)))
    assert _rows(table) == [
        f"Paul's aging roll at {age}: stress die" for age in (35, 36, 37)
    ]
    assert season_dice.SET_ALL in [f.key for f in table.fields()]


def test_typed_dice_reach_the_offer_after_a_crisis() -> None:
    """A 9 on every die: a ritual of 1 ends in a Crisis at 41."""
    saga = _saga(45)
    _paul(saga).aging.longevity_modifier = 1
    out = _entered(saga, wf.roll_pre_play_aging(saga, _paul(saga)), 9)
    assert isinstance(out, Then)
    assert _paul(saga).creation_conditions.aged_to == 41
    assert out.step.title == "Longevity Ritual"
    out.step.apply({})
    assert _paul(saga).aging.longevity_modifier == 1


def test_an_offer_keeps_the_note_on_faces_gone_astray() -> None:
    saga = _saga(45)
    _paul(saga).aging.longevity_modifier = 1
    table = _table(wf.roll_pre_play_aging(saga, _paul(saga)))
    _paul(saga).creation_conditions.aged_to = 35
    out = table.apply(_faces(table, 9))
    while isinstance(out, Form):
        out = out.apply(_faces(out, 9))
    assert isinstance(out, Then)
    assert "in the Diary" in out.told[-1]


def test_entered_years_are_marked_in_the_result_and_the_diary() -> None:
    saga = _saga(37)
    outcome = _entered(saga, wf.roll_pre_play_aging(saga, _paul(saga)), 5)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    lines = "; ".join(str(line) for line in outcome.end).split("; ")
    assert lines[0].startswith("35: ") and lines[0].endswith(MARK)
    assert lines[1].startswith("36: ") and lines[1].endswith(MARK)
    paul = _paul(saga)
    assert [e.name.split(":")[0] for e in paul.diary] == [
        "Pre-play aging at 35",
        "Pre-play aging at 36",
    ]
    assert all(MARK in e.details for e in paul.diary)
    assert paul.creation_conditions.aged_to == 36


def test_a_crisis_the_dice_call_for_follows_on_in_the_table() -> None:
    """9 + 4 (age 35/10, rounded up) = 13: Aging Points and a Crisis (DE
    p. 392); its simple die is asked in a further table."""
    saga = _saga(36)
    table = _table(wf.roll_pre_play_aging(saga, _paul(saga)))
    more = table.apply(_faces(table, 9))
    assert isinstance(more, Form)
    assert more.title == "More Pre-play Aging Dice"
    assert _rows(more) == ["Paul's Crisis at 35: simple die"]
    more.apply(_faces(more, 4))
    assert "Crisis" in _paul(saga).diary[-1].details


def test_stopping_at_the_crisis_leaves_the_saga_as_it_was() -> None:
    saga = _saga(36)
    table = _table(wf.roll_pre_play_aging(saga, _paul(saga)))
    more = table.apply(_faces(table, 9))
    assert isinstance(more, Form)
    assert _paul(saga).diary == [] and _paul(saga).creation_conditions.aged_to is None


def test_every_die_entered_asks_straight_away_and_lets_the_app_roll_the_rest() -> None:
    saga = _saga(37, EVERY_DIE)
    command = wf.roll_pre_play_aging(saga, _paul(saga))
    assert isinstance(command, Form)
    assert "dice" not in [f.key for f in command.fields()]
    table = command.apply({})
    assert isinstance(table, Form)
    assert season_dice.APP_REST in [f.key for f in table.fields()]
    values = {f.key: f.value for f in table.fields() if f.kind != "info"}
    # The first year typed, the second left to the app.
    values = {**values, "face_0": 5, season_dice.APP_REST: True}
    notes = table.apply(values)
    assert isinstance(notes, list)
    lines = "; ".join(notes).split("; ")
    assert lines[0].endswith(MARK)
    assert lines[1].endswith(entered_dice.APP_MARK)


def test_the_app_rolls_them_as_before() -> None:
    saga = _saga(37)
    command = wf.roll_pre_play_aging(saga, _paul(saga))
    assert isinstance(command, Form)
    notes = command.apply({"dice": entered_dice.ROLL})
    assert isinstance(notes, list)
    assert _paul(saga).creation_conditions.aged_to == 36
    assert MARK not in " ".join(notes)


def test_a_character_gone_while_the_dice_are_entered_ages_no_one() -> None:
    saga = _saga(37)
    table = _table(wf.roll_pre_play_aging(saga, _paul(saga)))
    saga.characters = []
    assert table.apply(_faces(table, 5)) == [entered_dice.GONE]


def test_a_year_rolled_elsewhere_while_entering_names_its_face_unused() -> None:
    """The age 35 roll made in another window before Continue: its typed
    face has no die left, and the result says which roll to check."""
    saga = _saga(37)
    table = _table(wf.roll_pre_play_aging(saga, _paul(saga)))
    _paul(saga).creation_conditions.aged_to = 35
    notes = table.apply(_faces(table, 5))
    assert isinstance(notes, list)
    assert _paul(saga).creation_conditions.aged_to == 36
    assert "check Paul's aging roll at 35 in the Diary" in notes[-1]


def test_every_year_rolled_elsewhere_while_entering_says_so() -> None:
    saga = _saga(37)
    table = _table(wf.roll_pre_play_aging(saga, _paul(saga)))
    _paul(saga).creation_conditions.aged_to = 36
    assert table.apply(_faces(table, 5)) == ["No aging rolls to make."]


def test_an_animal_s_rolls_in_a_year_are_rows_of_their_own() -> None:
    """A dog of 7 rolls in each season, twice in Winter (Book of Beasts'
    aging, as animal_aging spreads them): each roll its own row."""
    saga = _saga(8)
    paul = _paul(saga)
    paul.animal = AnimalForm("clawed", "Dog", "Dog", None)
    table = _table(wf.roll_pre_play_aging(saga, paul))
    rows = [row for row in _rows(table) if " at 7 " in row]
    assert rows == [
        "Paul's aging roll at 7 in Spring: stress die",
        "Paul's aging roll at 7 in Summer: stress die",
        "Paul's aging roll at 7 in Autumn: stress die",
        "Paul's aging roll at 7 in Winter: stress die",
        "Paul's aging roll at 7 in Winter, roll 2: stress die",
    ]


class _Copies:
    """Counts the copies of the saga the trials play on."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.count = 0
        real = table_rolls._copied

        def counted(saga: Saga) -> Saga:
            self.count += 1
            return real(saga)

        monkeypatch.setattr(table_rolls, "_copied", counted)


def test_a_hundred_year_old_s_entered_run_plays_few_copies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """65 years in one table: a low and a high trial to open it, one more
    to find that its faces bring nothing (2 + 10 at 99 is no Crisis, DE
    p. 392), then the real play on the saga."""
    copies = _Copies(monkeypatch)
    saga = _saga(100)
    table = _table(wf.roll_pre_play_aging(saga, _paul(saga)))
    assert len(_rows(table)) == 65
    assert copies.count == 2
    table.apply(_faces(table, 2))
    assert copies.count == 3
    assert _paul(saga).creation_conditions.aged_to == 99


# -- the Grogs Aging Chart --


def test_the_chart_asks_a_row_a_decade_for_the_apparent_age() -> None:
    saga = _saga(60)
    table = _table(wf.grog_aging_chart(saga, _paul(saga)), {"kind": "average"})
    assert _rows(table) == [
        "Paul's apparent age, ages 35-44: simple die",
        "Paul's apparent age, ages 45-54: simple die",
        "Paul's apparent age, ages 55-59: simple die",
    ]


def test_the_chart_takes_the_apparent_age_die_entered() -> None:
    """At or under the decade's 5 points the whole decade shows (Grogs
    p. 65)."""
    saga = _saga(45)
    table = _table(wf.grog_aging_chart(saga, _paul(saga)), {"kind": "average"})
    notes = table.apply(_faces(table, 3))
    assert isinstance(notes, list)
    assert "Ages 35-44 (10 years)" in notes[0]
    assert f"apparent age +10 (die 3). {MARK};" in notes[0]
    paul = _paul(saga)
    assert paul.aging.apparent_age == 44
    assert MARK in paul.diary[-1].details


def test_stopping_at_the_chart_s_table_changes_nothing() -> None:
    saga = _saga(45)
    command = wf.grog_aging_chart(saga, _paul(saga))
    asked: list[Form] = []

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if season_dice.SET_ALL in [f.key for f in question.fields()]:
            asked.append(question)
            return CANCELLED
        return {"kind": "average", "crises": False, "dice": ENTER}

    drive(command, ask)
    assert asked
    assert _paul(saga).diary == [] and _paul(saga).aging.apparent_age is None
