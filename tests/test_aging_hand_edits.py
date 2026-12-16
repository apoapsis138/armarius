"""Aging Points and the Longevity Ritual edited by hand on the Aging &
Warping form. Aging Points count toward Decrepitude, which rises as an
Ability does: 5 points for Score 1, 15 for Score 2 (DE p. 392)."""

from __future__ import annotations

from typing import Any

import pytest
from test_character_edit_forms import _magus, run

from ars_magica_manager.forms import character as cf
from ars_magica_manager.models import Alchemy, Character, ExperimentalEffect


def _edit(typed: dict[str, Any], **was: Any) -> Character:
    saga, magus = _magus()
    for name, value in was.items():
        setattr(magus.aging, name, value)
    run(cf.description_edits(saga, magus)["Aging"], typed)
    return magus


def _points(**typed: int) -> dict[str, str]:
    names = [key for _, key in _grid().options]
    return {name: str(typed.get(name, 0)) for name in names}


def _grid():
    _, magus = _magus()
    return next(s for s in cf.aging_fields(magus.aging) if s.key == "aging_points")


def test_adding_aging_points_raises_decrepitude_and_no_characteristic():
    saga, magus = _magus()
    magus.characteristics.stamina = 0
    magus.aging.decrepitude_points = 4
    run(
        cf.description_edits(saga, magus)["Aging"],
        {"aging_points": _points(stamina=1)},
    )
    assert magus.aging.aging_points == {"stamina": 1}
    assert (magus.aging.decrepitude_points, magus.aging.decrepitude) == (5, 1)
    assert magus.characteristics.stamina == 0


@pytest.mark.parametrize(("typed", "score"), [(2, (5, 1)), (1, (4, 0))])
def test_taking_aging_points_off_lowers_decrepitude(typed: int, score: tuple[int, int]):
    magus = _edit(
        {"aging_points": _points(stamina=typed)},
        aging_points={"stamina": 3},
        decrepitude=1,
        decrepitude_points=6,
    )
    assert (magus.aging.decrepitude_points, magus.aging.decrepitude) == score


def test_taking_points_off_never_takes_decrepitude_below_none():
    magus = _edit({"aging_points": _points(stamina=0)}, aging_points={"stamina": 3})
    assert (magus.aging.decrepitude_points, magus.aging.decrepitude) == (0, 0)
    assert magus.aging.aging_points == {}


def test_a_typed_decrepitude_wins_over_the_points_typed_with_it():
    magus = _edit({"aging_points": _points(stamina=4), "decrepitude": "2"})
    assert magus.aging.aging_points == {"stamina": 4}
    assert (magus.aging.decrepitude_points, magus.aging.decrepitude) == (15, 2)


def test_the_apparent_age_and_the_ritual_save():
    magus = _edit(
        {
            "apparent_age": "40",
            "longevity_modifier": "7",
            "longevity_year": "1218",
            "longevity_by": "Tasgetia",
        }
    )
    a = magus.aging
    assert (a.apparent_age, a.longevity_modifier) == (40, 7)
    assert (a.longevity_year, a.longevity_by) == (1218, "Tasgetia")


def test_a_bonus_of_none_removes_the_ritual():
    magus = _edit(
        {"longevity_modifier": "0"},
        longevity_modifier=7,
        longevity_year=1218,
        longevity_by="Tasgetia",
    )
    assert (magus.aging.longevity_year, magus.aging.longevity_by) == (None, "")


def test_saving_keeps_the_record_of_a_ritual_a_crisis_ended():
    magus = _edit({"effects": "Grey"}, longevity_year=1218, longevity_by="Tasgetia")
    assert (magus.aging.longevity_year, magus.aging.longevity_by) == (1218, "Tasgetia")


@pytest.mark.parametrize(
    "typed",
    [
        {"aging_points": _points(stamina=-1)},
        {"longevity_modifier": "-1"},
        {"apparent_age": "-1"},
    ],
)
def test_a_figure_below_none_is_refused(typed: dict[str, Any]):
    saga, magus = _magus()
    assert run(cf.description_edits(saga, magus)["Aging"], typed)[0] == "refused"


def test_the_score_the_points_give_keeps_every_point():
    magus = _edit({"aging_points": _points(stamina=20), "decrepitude": "2"})
    assert (magus.aging.decrepitude_points, magus.aging.decrepitude) == (20, 2)


def test_an_emptied_box_is_none_of_them():
    typed = _points() | {"stamina": ""}
    magus = _edit({"aging_points": typed}, aging_points={"stamina": 3})
    assert magus.aging.aging_points == {}


@pytest.mark.parametrize(("was", "typed"), [(7, "0"), (0, "6")])
def test_an_old_ritual_s_effects_do_not_outlive_it(was: int, typed: str):
    """Removed by hand, or replacing one a Crisis spent."""
    effect = ExperimentalEffect(result="side effect", description="Smells of pitch")
    magus = _edit(
        {"longevity_modifier": typed},
        longevity_modifier=was,
        longevity_effects=[effect],
    )
    assert magus.aging.longevity_effects == []


def test_removing_the_ritual_ends_its_lesser_elixir():
    saga, magus = _magus()
    magus.aging.longevity_modifier = 7
    magus.alchemy = Alchemy(elixir_active=True)
    run(cf.description_edits(saga, magus)["Aging"], {"longevity_modifier": "0"})
    assert not magus.alchemy.elixir_active


def test_a_changed_bonus_keeps_the_ritual_s_effects_and_elixir():
    saga, magus = _magus()
    effect = ExperimentalEffect(result="side effect", description="Smells of pitch")
    magus.aging.longevity_modifier = 7
    magus.aging.longevity_effects = [effect]
    magus.alchemy = Alchemy(elixir_active=True)
    run(cf.description_edits(saga, magus)["Aging"], {"longevity_modifier": "8"})
    assert magus.aging.longevity_effects == [effect]
    assert magus.alchemy.elixir_active


def test_a_blanked_apparent_age_is_the_actual_age():
    magus = _edit({"apparent_age": ""}, apparent_age=40)
    assert magus.aging.apparent_age is None
