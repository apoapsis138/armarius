"""Setting one Characteristic of a character, familiar or creature, as a
card's in-place edit does, without a front-end: an In Play character's
and a familiar's change asks first, as Characteristics are fixed for
most characters (Ars Magica Definitive Edition p. 27); an In Creation
character's and a creature's doesn't; an unchanged score runs nothing;
any whole number is taken (beasts go below -3, DE p. 436)."""

from __future__ import annotations

from screen_helpers import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import familiars as fam
from ars_magica_manager.commands import Act, Confirm
from ars_magica_manager.forms.character import set_characteristic
from ars_magica_manager.models import AnimalForm, Characteristics


def _character(in_creation: bool):
    saga = _sample_saga_with_covenant()
    character = saga.characters[0]
    character.in_creation = in_creation
    character.characteristics = Characteristics(strength=1)
    return character


def test_an_in_play_characters_change_asks_first() -> None:
    character = _character(in_creation=False)
    step = set_characteristic(character, "strength", 2)
    assert isinstance(step, Confirm)
    assert step.question == "Change Strength from +1 to +2?"
    assert character.characteristics.strength == 1
    act = step.apply()
    assert isinstance(act, Act)
    act.apply()
    assert character.characteristics.strength == 2


def test_an_in_creation_characters_change_saves_without_asking() -> None:
    character = _character(in_creation=True)
    step = set_characteristic(character, "strength", 4)
    assert isinstance(step, Act)
    step.apply()
    assert character.characteristics.strength == 4


def test_an_unchanged_score_runs_nothing() -> None:
    assert set_characteristic(_character(in_creation=False), "strength", 1) is None


def test_an_animal_characters_question_names_cunning() -> None:
    character = _character(in_creation=False)
    character.animal = AnimalForm("hoofed", "Horse", "Horse")
    step = set_characteristic(character, "intelligence", -2)
    assert isinstance(step, Confirm)
    assert step.question == "Change Cunning from 0 to -2?"


def test_a_familiars_change_always_asks() -> None:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = fam.bind_familiar(saga, magus, "Nox")
    familiar.characteristics = Characteristics(quickness=3)
    step = set_characteristic(familiar, "quickness", 2)
    assert isinstance(step, Confirm)
    assert step.question == "Change Quickness from +3 to +2?"
    act = step.apply()
    assert isinstance(act, Act)
    act.apply()
    assert familiar.characteristics.quickness == 2


def test_a_creatures_change_saves_without_asking_even_far_below_minus_3() -> None:
    saga = everything_saga()
    creature = saga.creatures[0]
    step = set_characteristic(creature, "communication", -6)
    assert isinstance(step, Act)
    step.apply()
    assert creature.characteristics.communication == -6
