"""Gaining Warping takes entered dice: Edit Aging's Gain Warping Points now
and a Constant Effect's first point (DE p. 390; Twilight, DE p. 228; a
monist's Ascent at one point, The Church p. 23) roll on the one wrapper
off the table, the Dice choice shown only while Warping is gained. The
Errata has nothing on these pages. The entered faces play as rolled ones,
and stopping part way changes nothing (test_entered_dice_forms)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ars_magica_manager import form_spec
from ars_magica_manager.commands import Form, Question, drive
from ars_magica_manager.entered_dice import ALLOWED, ENTER, EVERY_DIE, WhoRolls
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import constant_effect
from ars_magica_manager.models import Character, ConstantEffect, Saga


def _saga(who_rolls: WhoRolls = ALLOWED) -> tuple[Saga, Character]:
    magus = Character(id="m", name="Terrena", type="magus")
    return Saga(id="s", name="S", characters=[magus], who_rolls=who_rolls), magus


def _dice_shown(form: Form, values: dict[str, object]) -> bool:
    return any(f.key == "dice" and form_spec.shown(f, values) for f in form.fields())


def test_edit_aging_shows_the_dice_only_while_warping_is_gained() -> None:
    saga, magus = _saga()
    form = character_forms.description_edits(saga, magus)["Aging"]
    assert not _dice_shown(form, {"gain_warping": 0})
    assert _dice_shown(form, {"gain_warping": 2})


def test_adding_a_constant_effect_shows_the_dice_only_when_it_warps_at_once() -> None:
    saga, magus = _saga()
    form = constant_effect.ops(saga, magus).add()
    assert isinstance(form, Form)
    assert not _dice_shown(form, {"powerful": False})
    assert not _dice_shown(form, {"powerful": True, "designed_for": True})
    assert _dice_shown(form, {"powerful": True, "designed_for": False})


def test_editing_a_constant_effect_gains_no_warping_and_offers_no_dice() -> None:
    saga, magus = _saga()
    magus.constant_effects.append(ConstantEffect("Ring", powerful=True))
    form = constant_effect.ops(saga, magus).edit(0)
    assert isinstance(form, Form)
    assert "dice" not in [f.key for f in form.fields()]
    assert form.apply({"name": "Ring of Flight", "powerful": True}) is None
    assert magus.constant_effects[0].name == "Ring of Flight"
    assert magus.aging.warping_points == 0


def test_under_every_die_entered_there_is_no_choice_to_show() -> None:
    saga, magus = _saga(EVERY_DIE)
    form = character_forms.description_edits(saga, magus)["Aging"]
    assert "dice" not in [f.key for f in form.fields()]


def _typing_sevens(values: dict[str, Any]) -> Callable[[Question], Any]:
    """I'll roll it, then 7 in every box."""

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        keys = [f.key for f in question.fields()]
        if "face" in keys:
            return dict.fromkeys(keys, 7)
        return {**values, "dice": ENTER}

    return ask


def test_twilight_s_entered_dice_are_marked_in_the_diary() -> None:
    """Two points at once in an aura of 5 (DE p. 228)."""
    saga, magus = _saga()
    form = character_forms.description_edits(saga, magus)["Aging"]
    values = {f.key: f.value for f in form.fields() if f.key != "dice"}
    drive(form, _typing_sevens({**values, "gain_warping": 2, "warping_aura": 5}))
    assert "(entered by the storyguide)" in magus.diary[-1].details


def test_a_gain_with_no_die_to_roll_is_saved_unmarked() -> None:
    # One point sets off no Twilight (DE p. 228): nothing to enter.
    saga, magus = _saga()
    form = character_forms.description_edits(saga, magus)["Aging"]
    values = {f.key: f.value for f in form.fields()}
    notes = form.apply({**values, "gain_warping": 1, "dice": ENTER})
    assert magus.aging.warping_points == 1
    assert not any("entered by" in line for line in notes)
