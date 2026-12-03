"""The growing boxes: a die a person enters is typed as read, face by
face, 0 to 9, and the boxes grow as the rules need (Ars Magica Definitive
Edition p. 7, Die Rolls: on a stress die a 1 is rolled again and doubled,
a 0 after the first roll counting as 10; a first 0 calls for the
situation's botch dice, and with none it is simply 0). The Errata has
nothing on these. Each box is labelled with why, from the rule's own
draws (the trial's NeedDie)."""

from __future__ import annotations

from typing import Any

import pytest

from ars_magica_manager import form_spec
from ars_magica_manager.commands import Form
from ars_magica_manager.entered_dice import EnteringDice, NeedDie, roll_prompt
from ars_magica_manager.rules import dice


def _need(faces: list[int] | None = None, botch_dice: int = 1) -> NeedDie:
    source = EnteringDice(faces or [])
    dice.rolling(source, "Bero's Defence")
    with pytest.raises(NeedDie) as stopped:
        dice.stress_die(source, botch_dice)
    return stopped.value


def _prompt(need: NeedDie) -> tuple[Form, list[tuple[int, ...]]]:
    got: list[tuple[int, ...]] = []
    return roll_prompt("Test fray", need, got.append), got


def _shown(form: Form, values: dict[str, Any]) -> list[str]:
    return [f.label for f in form.fields() if form_spec.shown(f, values)]


def test_a_stress_die_s_need_says_its_botch_dice() -> None:
    need = _need(botch_dice=3)
    assert (need.label, need.part, need.botch_dice) == (
        "Bero's Defence",
        "stress die",
        3,
    )


def test_a_stress_die_starts_as_one_box_named_for_the_roll() -> None:
    form, _ = _prompt(_need(botch_dice=2))
    assert form.title == "Bero's Defence"
    assert _shown(form, {}) == ["Stress die"]
    assert _shown(form, {"face": 6}) == ["Stress die"]


def test_a_stress_one_adds_the_next_box_and_each_one_after_it() -> None:
    form, _ = _prompt(_need())
    again = "A 1: roll again and double"
    assert _shown(form, {"face": 1}) == ["Stress die", again]
    assert _shown(form, {"face": 1, "again_1": 1}) == ["Stress die", again, again]
    assert _shown(form, {"face": 1, "again_1": 0}) == ["Stress die", again]


def test_a_first_zero_adds_the_situation_s_botch_dice() -> None:
    form, _ = _prompt(_need(botch_dice=2))
    assert _shown(form, {"face": 0}) == [
        "Stress die",
        "A 0: botch die 1 of 2",
        "A 0: botch die 2 of 2",
    ]


def test_a_first_zero_with_no_botch_dice_ends_the_roll() -> None:
    form, _ = _prompt(_need(botch_dice=0))
    assert _shown(form, {"face": 0}) == ["Stress die"]


def test_the_faces_go_on_in_the_order_thrown() -> None:
    form, got = _prompt(_need(botch_dice=2))
    form.apply({"face": 1, "again_1": 1, "again_2": 5})
    form.apply({"face": 0, "botch_1": 3, "botch_2": 0})
    assert got == [(1, 1, 5), (0, 3, 0)]


def test_a_face_outside_nought_to_nine_is_refused() -> None:
    form, _ = _prompt(_need())
    assert form.validate is not None
    assert form.validate({"face": 10}) == "A d10's face is 0 to 9: Stress die is 10."
    assert form.validate({"face": 1, "again_1": -1}) is not None
    assert form.validate({"face": 9}) is None


def test_every_box_shown_must_be_typed() -> None:
    form, _ = _prompt(_need())
    box = next(f for f in form.fields() if f.key == "face")
    with pytest.raises(form_spec.FieldError):
        form_spec.parsed(box, "")


def test_a_simple_die_is_one_box() -> None:
    source = EnteringDice([])
    with pytest.raises(NeedDie) as stopped:
        dice.simple_die(source)
    form, got = _prompt(stopped.value)
    assert _shown(form, {"face": 1}) == ["Simple die"]
    form.apply({"face": 1})
    assert got == [(1,)]
