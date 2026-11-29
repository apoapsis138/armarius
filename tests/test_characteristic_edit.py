"""Setting one Characteristic of a character, familiar or creature, as a
card's in-place edit does, without a front-end: an In Play character's
and a familiar's change asks first, as Characteristics are fixed for
most characters (Ars Magica Definitive Edition p. 27); an In Creation
character's and a creature's doesn't; an unchanged score runs nothing;
any whole number is taken (beasts go below -3, DE p. 436); and the score
is saved through the record's own Characteristics form."""

from __future__ import annotations

from typing import Any

import pytest
from screen_helpers import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import familiars as fam
from ars_magica_manager.commands import Act, Command, Confirm
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import creature as creature_forms
from ars_magica_manager.forms import familiar as familiar_forms
from ars_magica_manager.forms.character import characteristic_points
from ars_magica_manager.forms.characteristic import set_characteristic
from ars_magica_manager.models import (
    AnimalForm,
    Character,
    Characteristics,
    Creature,
    Familiar,
    Saga,
)


def _character(in_creation: bool) -> tuple[Saga, Character]:
    saga = _sample_saga_with_covenant()
    character = saga.characters[0]
    character.in_creation = in_creation
    character.characteristics = Characteristics(strength=1)
    return saga, character


def _familiar() -> tuple[Saga, Familiar]:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = fam.bind_familiar(saga, magus, "Nox")
    familiar.characteristics = Characteristics(quickness=3)
    return saga, familiar


def _creature() -> tuple[Saga, Creature]:
    saga = everything_saga()
    return saga, saga.creatures[0]


def _applied(step: Command | None) -> None:
    """Answer Yes to any question, then run the change."""
    if isinstance(step, Confirm):
        step = step.apply()
    assert isinstance(step, Act)
    step.apply()


def test_an_in_play_characters_change_asks_first() -> None:
    saga, character = _character(in_creation=False)
    step = set_characteristic(saga, character, "strength", 2)
    assert isinstance(step, Confirm)
    assert step.question == "Change Strength from +1 to +2?"
    assert character.characteristics.strength == 1
    _applied(step)
    assert character.characteristics.strength == 2


def test_an_in_creation_characters_change_saves_without_asking() -> None:
    saga, character = _character(in_creation=True)
    step = set_characteristic(saga, character, "strength", 4)
    assert isinstance(step, Act)
    step.apply()
    assert character.characteristics.strength == 4


def test_an_unchanged_score_runs_nothing() -> None:
    saga, character = _character(in_creation=False)
    assert set_characteristic(saga, character, "strength", 1) is None


def test_an_animal_characters_question_names_cunning() -> None:
    saga, character = _character(in_creation=False)
    character.animal = AnimalForm("hoofed", "Horse", "Horse")
    step = set_characteristic(saga, character, "intelligence", -2)
    assert isinstance(step, Confirm)
    assert step.question == "Change Cunning from 0 to -2?"


def test_a_familiars_change_always_asks() -> None:
    saga, familiar = _familiar()
    step = set_characteristic(saga, familiar, "quickness", 2)
    assert isinstance(step, Confirm)
    assert step.question == "Change Quickness from +3 to +2?"
    _applied(step)
    assert familiar.characteristics.quickness == 2


@pytest.mark.parametrize(
    ("record", "module"),
    [
        (lambda: _character(in_creation=False), character_forms),
        (_familiar, familiar_forms),
        (_creature, creature_forms),
    ],
    ids=["character", "familiar", "creature"],
)
def test_the_score_is_saved_through_the_records_own_form(
    monkeypatch: pytest.MonkeyPatch, record: Any, module: Any
) -> None:
    """The all-in-one Characteristics form's apply is what saves it, so
    whatever that form does on saving happens here too."""
    saga, shown = record()
    seen: list[dict[str, Any]] = []
    real = module.characteristics_from

    def spy(values: dict[str, Any]) -> Characteristics:
        seen.append(dict(values))
        return real(values)

    monkeypatch.setattr(module, "characteristics_from", spy)
    _applied(set_characteristic(saga, shown, "presence", -4))
    assert [values["presence"] for values in seen] == [-4]
    assert shown.characteristics.presence == -4


def _plain(in_creation: bool) -> tuple[Saga, Character]:
    """The saga and a character with every score 0 and no Virtues, so
    the budget is the book's 7 points (DE p. 48)."""
    saga = _sample_saga_with_covenant()
    character = saga.characters[0]
    character.in_creation = in_creation
    character.characteristics = Characteristics()
    character.virtues_flaws = []
    return saga, character


def test_the_points_line_counts_the_score_being_typed() -> None:
    saga, character = _plain(in_creation=True)
    # +3 costs 6 of the 7 points (DE p. 48).
    points = characteristic_points(saga, character, "strength", 3)
    assert points is not None
    assert "6 of 7 spent, 1 left" in points
    assert "Str +6" in points
    # Nothing is saved by the line.
    assert character.characteristics.strength == 0


def test_the_points_line_warns_past_plus_3_and_over_budget() -> None:
    saga, character = _plain(in_creation=True)
    points = characteristic_points(saga, character, "strength", 4)
    assert points is not None
    assert "too many" in points
    assert "Strength: bought from -3 to +3" in points


def test_no_points_line_in_play() -> None:
    saga, character = _plain(in_creation=False)
    assert characteristic_points(saga, character, "strength", 3) is None


def test_a_creatures_change_saves_without_asking_even_far_below_minus_3() -> None:
    saga, creature = _creature()
    step = set_characteristic(saga, creature, "communication", -6)
    assert isinstance(step, Act)
    step.apply()
    assert creature.characteristics.communication == -6
