"""A Longevity Ritual given at creation, and the pre-play aging rolls under
it (Ars Magica Definitive Edition pp. 261-262, 390-391)."""

from __future__ import annotations

import random

from ars_magica_manager import creation
from ars_magica_manager.models import AnimalForm, Character, Saga
from ars_magica_manager.rules import creation_magus


def _saga(age: int, *, bonus: int = 0, made_at: int | None = None) -> Saga:
    grog = Character(id="g1", name="Berta", type="grog", in_creation=True)
    grog.background.year_born = 1220 - age
    grog.aging.longevity_modifier = bonus
    if made_at is not None:
        grog.aging.longevity_year = grog.background.year_born + made_at
    return Saga(id="s", name="Saga", characters=[grog])


def _berta(saga: Saga) -> Character:
    found = saga.character("g1")
    assert found is not None
    return found


def _rolls(saga: Saga) -> list[str]:
    creation.pre_play_aging(saga, _berta(saga), random.Random(1))
    return [e.details for e in _berta(saga).diary]


def test_the_ritual_counts_only_from_the_year_it_was_made() -> None:
    rolls = _rolls(_saga(40, bonus=6, made_at=38))
    assert ["Longevity Ritual 6" in r for r in rolls] == [
        False,
        False,
        False,
        True,
        True,
    ]


def test_a_ritual_with_no_year_counts_for_every_roll() -> None:
    rolls = _rolls(_saga(37, bonus=6))
    assert ["Longevity Ritual 6" in r for r in rolls] == [True, True]


def test_each_year_under_the_ritual_gives_one_warping_point() -> None:
    """DE p. 390: a point a year, none before the ritual was made."""
    saga = _saga(40, bonus=6, made_at=38)
    rolls = _rolls(saga)
    assert _berta(saga).aging.warping_points == 2
    assert ["Warping Points +1" in r for r in rolls] == [
        False,
        False,
        False,
        True,
        True,
    ]


def test_an_animal_gains_one_a_year_however_often_it_rolls() -> None:
    saga = _saga(8, bonus=6)
    _berta(saga).animal = AnimalForm("clawed", "Dog", "Dog", None)
    _berta(saga).aging.longevity_year = 1219
    _rolls(saga)
    assert _berta(saga).aging.warping_points == 1


def test_a_ritual_made_before_35_starts_the_rolls_at_that_age() -> None:
    saga = _saga(36, bonus=6, made_at=33)
    assert creation_magus.aging_due(saga, _berta(saga)) == 3
    assert [
        r.split(":")[0]
        for r in creation.pre_play_aging(saga, _berta(saga), random.Random(1))
    ] == ["33", "34", "35"]
