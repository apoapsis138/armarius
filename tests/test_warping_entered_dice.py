"""Gaining Warping takes entered dice: Edit Aging's Gain Warping Points now
and a Constant Effect's first point (DE p. 390; Twilight, DE p. 228; a
monist's Ascent at one point, The Church p. 23) roll on the one wrapper
off the table, the Dice choice shown only while Warping is gained. The
Errata has nothing on these pages. The entered faces play as rolled ones,
and stopping part way changes nothing (test_entered_dice_forms)."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

import pytest

from ars_magica_manager import form_spec, seasons, table_rolls
from ars_magica_manager.commands import (
    CANCELLED,
    Finished,
    Form,
    Question,
    Then,
    drive,
)
from ars_magica_manager.entered_dice import ALLOWED, ENTER, EVERY_DIE, WhoRolls
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import constant_effect, warping_response
from ars_magica_manager.models import Character, ConstantEffect, Saga
from ars_magica_manager.rules import divine_state, mysticism


def _saga(who_rolls: WhoRolls = ALLOWED) -> tuple[Saga, Character]:
    magus = Character(id="m", name="Terrena", type="magus")
    return Saga(id="s", name="S", characters=[magus], who_rolls=who_rolls), magus


def _dice_shown(form: Form, values: dict[str, object]) -> bool:
    return any(f.key == "dice" and form_spec.shown(f, values) for f in form.fields())


def test_edit_aging_shows_the_dice_only_while_a_tradition_s_answer_rolls() -> None:
    """Wizard's Twilight is asked once saved, with dice of its own; a
    monist's Ascent at one point rolls at once (The Church p. 23)."""
    saga, magus = _saga()
    form = character_forms.description_edits(saga, magus)["Aging"]
    assert not _dice_shown(form, {"gain_warping": 0})
    assert not _dice_shown(form, {"gain_warping": 2})
    divine_state.set_path(magus, mysticism.MONISTIC)
    form = character_forms.description_edits(saga, magus)["Aging"]
    assert _dice_shown(form, {"gain_warping": 1})


def _adding(saga: Saga, magus: Character) -> Form:
    add = constant_effect.ops(saga, magus).add
    assert add is not None
    form = add()
    assert isinstance(form, Form)
    return form


def test_adding_a_constant_effect_shows_the_dice_only_when_it_sets_one_off() -> None:
    """Its first point (DE p. 390) tests a monist (The Church p. 23)."""
    saga, magus = _saga()
    divine_state.set_path(magus, mysticism.MONISTIC)
    form = _adding(saga, magus)
    assert not _dice_shown(form, {"powerful": False})
    assert not _dice_shown(form, {"powerful": True, "designed_for": True})
    assert _dice_shown(form, {"powerful": True, "designed_for": False})


def test_a_first_point_that_sets_nothing_off_offers_no_dice() -> None:
    """One point is below a plain magus's Twilight (DE p. 228)."""
    saga, magus = _saga()
    form = _adding(saga, magus)
    assert not _dice_shown(form, {"powerful": True, "designed_for": False})


def test_edit_aging_offers_no_dice_for_warping_that_comes_apart() -> None:
    """Points from transits come apart and set off nothing, nor does one
    point for a plain magus (DE p. 228)."""
    saga, magus = _saga()
    form = character_forms.description_edits(saga, magus)["Aging"]
    apart = {"gain_warping": 3, "warping_cause": character_forms.TRANSITS}
    assert not _dice_shown(form, apart)
    assert not _dice_shown(form, {"gain_warping": 1})


def test_editing_a_constant_effect_gains_no_warping_and_offers_no_dice() -> None:
    saga, magus = _saga()
    magus.constant_effects.append(ConstantEffect("Ring", powerful=True))
    edit = constant_effect.ops(saga, magus).edit
    assert edit is not None
    form = edit(0)
    assert isinstance(form, Form)
    assert "dice" not in [f.key for f in form.fields()]
    assert form.apply({"name": "Ring of Flight", "powerful": True}) is None
    assert magus.constant_effects[0].name == "Ring of Flight"
    assert magus.aging.warping_points == 0


def test_under_every_die_entered_there_is_no_choice_to_show() -> None:
    saga, magus = _saga(EVERY_DIE)
    form = character_forms.description_edits(saga, magus)["Aging"]
    assert "dice" not in [f.key for f in form.fields()]


def test_an_edit_that_rolls_nothing_runs_no_trial(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Under Every die entered, saving scars or Decrepitude alone plays no
    trial on a copy of the saga: the values say nothing rolls."""
    saga, magus = _saga(EVERY_DIE)
    form = character_forms.description_edits(saga, magus)["Aging"]

    def no_trial(*_: object) -> None:
        raise AssertionError("a trial was run")

    monkeypatch.setattr(table_rolls, "_first_need", no_trial)
    values = {f.key: f.value for f in form.fields()}
    form.apply({**values, "decrepitude": 1})
    assert magus.aging.decrepitude == 1


def _typing_sevens(values: dict[str, Any]) -> Callable[[Question], Any]:
    """The form saved with `values`; then Resist, I'll roll it, and 7 in
    every box."""

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        keys = [f.key for f in question.fields()]
        if "face" in keys:
            return dict.fromkeys(keys, 7)
        if question.title == warping_response.ROLL:
            shown = {f.key: f.value for f in question.fields()}
            return {**shown, "answer": warping_response.RESIST, "dice": ENTER}
        return values

    return ask


def test_twilight_s_entered_dice_are_marked_in_the_diary() -> None:
    """Two points at once in an aura of 5, resisted with the dice entered
    on the question (DE p. 228)."""
    saga, magus = _saga()
    form = character_forms.description_edits(saga, magus)["Aging"]
    values = {f.key: f.value for f in form.fields() if f.key != "dice"}
    ask = _typing_sevens({**values, "gain_warping": 2, "warping_aura": 5})
    kept = drive(form, ask)
    assert isinstance(kept, Then)
    drive(kept.step, ask)
    assert "Avoiding Twilight" in magus.diary[-1].details
    assert "(entered by the storyguide)" in magus.diary[-1].details


def _asked_twilight(saga: Saga) -> Form:
    """The Wizard's Twilight question two points at once ask, once the
    Aging & Warping form is saved."""
    form = character_forms.description_edits(saga, saga.characters[0])["Aging"]
    values = {f.key: f.value for f in form.fields() if f.key != "dice"}
    kept = form.apply({**values, "gain_warping": 2, "warping_aura": 5})
    assert isinstance(kept, Then) and isinstance(kept.step, Form)
    return kept.step


def test_closing_the_question_under_every_die_entered_resists_with_the_app_s_dice():
    """Closing resists (DE p. 228) at once, asking for no die."""
    saga, magus = _saga(EVERY_DIE)
    asked: list[str] = []

    def close(question: Question) -> Any:
        asked.append(question.title)
        return CANCELLED

    outcome = drive(_asked_twilight(saga), close)
    assert asked == [warping_response.ROLL]
    assert isinstance(outcome, Finished)
    assert "Avoiding Twilight" in magus.diary[-1].details
    assert "(entered by" not in magus.diary[-1].details


def test_closing_a_die_prompt_of_the_question_resists_with_the_app_s_dice():
    """Choosing Enter with I'll roll it, then closing the die's prompt:
    the question is closed, and so resisted, with the app's dice."""
    saga, magus = _saga()
    question = _asked_twilight(saga)

    def ask(step: Question) -> Any:
        assert isinstance(step, Form)
        if step.title == warping_response.ROLL:
            shown = {f.key: f.value for f in step.fields()}
            return {**shown, "answer": warping_response.ENTER, "dice": ENTER}
        return CANCELLED

    outcome = drive(question, ask)
    assert isinstance(outcome, Finished)
    assert "Avoiding Twilight" in magus.diary[-1].details
    assert "(entered by" not in magus.diary[-1].details


def test_a_twilight_the_app_rolls_inside_an_entered_play_is_unmarked() -> None:
    """A rule rolling with a source of its own (a laboratory disaster's)
    while a form plays with entered dice: those dice were the app's."""
    saga, magus = _saga()
    with table_rolls._playing(random.Random(7)):
        seasons.gain_warping(saga, magus, 2, random.Random(3), aura=5)
    assert magus.diary[-1].name == "Wizard's Twilight"
    assert "(entered by" not in magus.diary[-1].details


def test_a_gain_with_no_die_to_roll_is_saved_unmarked() -> None:
    # One point sets off no Twilight (DE p. 228): nothing to enter.
    saga, magus = _saga()
    form = character_forms.description_edits(saga, magus)["Aging"]
    values = {f.key: f.value for f in form.fields()}
    notes = form.apply({**values, "gain_warping": 1, "dice": ENTER})
    assert magus.aging.warping_points == 1
    assert not any("entered by" in line for line in notes)


def test_a_dice_line_marked_in_place_shows_marked_on_the_question(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the step before already said its dice, marking that line as
    entered marks it where the question shows it too, not only in what is
    kept for the Chronicle."""
    monkeypatch.setattr(table_rolls, "_mark", lambda: "(entered)")
    told = ("Casting Total 12 (die 7).",)
    asked = Form(
        "Wizard's Twilight",
        lambda: [form_spec.DialogField("_said", "", "info", "\n".join(told))],
        lambda _values: [],
    )
    result = table_rolls.with_dice(Then(asked, told=told), "die 7")
    assert isinstance(result, Then)
    assert result.told == ("Casting Total 12 (die 7). (entered)",)
    [shown] = result.step.fields()
    assert shown.value == "Casting Total 12 (die 7). (entered)"
