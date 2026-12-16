"""A Longevity Ritual given at creation, and the pre-play aging rolls under
it (Ars Magica Definitive Edition pp. 261-262, 390-391)."""

from __future__ import annotations

import random

from ars_magica_manager import aging_chart, creation
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    AnimalForm,
    Character,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import aging, creation_magus, grog_aging, work_virtues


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


def test_susceptibility_to_warping_adds_a_point_each_ritual_year() -> None:
    saga = _saga(37, bonus=6)
    _berta(saga).virtues_flaws.append(VirtueFlawInstance(work_virtues.SUSCEPTIBLE))
    _rolls(saga)
    assert _berta(saga).aging.warping_points == 4


def test_a_bird_gains_one_in_a_year_with_no_roll() -> None:
    saga = _saga(58, bonus=6, made_at=55)
    _berta(saga).animal = AnimalForm("bird", "Raven", "Raven", None)
    _rolls(saga)
    assert _berta(saga).aging.warping_points == 3


def test_a_caller_can_keep_the_warping_to_itself() -> None:
    saga = _saga(37, bonus=6)
    creation.pre_play_aging(saga, _berta(saga), random.Random(1), warping=False)
    assert _berta(saga).aging.warping_points == 0


class _Nines(random.Random):
    """Every die a 9: with bonus 1, a Crisis at 41 (9 + 5 - 1) and none
    before."""

    def randrange(self, *_args: object, **_kwargs: object) -> int:
        return 9


def test_the_rolls_stop_after_a_crisis_ends_the_ritual() -> None:
    saga = _saga(45, bonus=1)
    said = creation.pre_play_aging(saga, _berta(saga), _Nines())
    assert [r.split(":")[0] for r in said] == [str(a) for a in range(35, 42)]
    assert _berta(saga).creation_conditions.aged_to == 41
    assert _berta(saga).aging.longevity_modifier == 0
    assert creation_magus.aging_due(saga, _berta(saga)) == 3


def _offer(saga: Saga) -> Form:
    command = wf.pre_play_aging_form(saga, _berta(saga), _Nines())
    ended = command.apply({})
    assert isinstance(ended, Then)
    assert isinstance(ended.step, Form)
    return ended.step


def test_a_crisis_offers_to_renew_the_ritual() -> None:
    offer = _offer(_saga(45, bonus=1))
    said = str(offer.fields()[0].value)
    assert "41: " in said
    assert "Berta's Longevity Ritual ended in that Crisis. 3 years are" in said
    assert "Renew it at the same bonus (+1)" in said
    assert (offer.save_label, offer.cancel_label) == (
        "Renew the ritual",
        "Carry on without it",
    )


def test_renewing_covers_the_years_after_the_crisis() -> None:
    saga = _saga(45, bonus=1)
    _offer(saga).apply({})
    aging_ = _berta(saga).aging
    assert aging_.longevity_modifier == 1
    assert aging_.longevity_year == _born(saga) + 42
    assert creation_magus.aging_due(saga, _berta(saga)) == 3


def test_a_crisis_in_the_last_year_offers_nothing() -> None:
    saga = _saga(42, bonus=1)
    command = wf.pre_play_aging_form(saga, _berta(saga), _Nines())
    assert isinstance(command.apply({}), list)
    assert _berta(saga).aging.longevity_modifier == 0
    assert _berta(saga).creation_conditions.aged_to == 41


def test_the_renewed_ritual_can_end_in_a_second_crisis() -> None:
    saga = _saga(45, bonus=1)
    _offer(saga).apply({})
    assert isinstance(
        wf.pre_play_aging_form(saga, _berta(saga), _Nines()).apply({}), Then
    )
    assert _berta(saga).creation_conditions.aged_to == 42


def test_a_magus_s_renewal_keeps_its_maker() -> None:
    saga = _saga(45, bonus=1)
    _berta(saga).aging.longevity_by = "Lucan"
    _offer(saga).apply({})
    assert _berta(saga).aging.longevity_by == "Lucan"


def test_a_name_with_brackets_is_kept_in_the_offer() -> None:
    saga = _saga(45, bonus=1)
    _berta(saga).name = "Berta [the Younger]"
    said = plain(str(_offer(saga).fields()[0].value))
    assert "Berta [the Younger]'s Longevity Ritual" in said


def test_no_offer_when_the_years_left_hold_no_roll() -> None:
    """A slow animal can have years to live through and no aging roll."""
    saga = _saga(63, bonus=1)
    _berta(saga).animal = AnimalForm("bird", "Raven", "Raven", None)
    command = wf.pre_play_aging_form(saga, _berta(saga), _Nines())
    assert isinstance(command.apply({}), list)
    assert _berta(saga).creation_conditions.aged_to == 61


def _born(saga: Saga) -> int:
    born = _berta(saga).background.year_born
    assert born is not None
    return born


def test_under_35_a_ritual_roll_never_reaches_10() -> None:
    saga = _saga(36, bonus=1, made_at=33)
    result = aging.roll(_berta(saga), 33, -20, 0, random.Random(1), saga)
    assert result.total == 9


def test_the_chart_score_ignores_a_ritual_not_made_yet() -> None:
    saga = _saga(40, bonus=6, made_at=38)
    scores = [grog_aging.aging_score(_berta(saga), a, 0, saga) for a in (37, 38)]
    assert scores == [4, -2]


def test_the_chart_starts_at_35_and_still_warps_the_ritual_years() -> None:
    saga = _saga(36, bonus=6, made_at=33)
    found = aging_chart.decades(saga, _berta(saga), "average")
    assert [(d.first, d.last) for d in found] == [(35, 35)]
    aging_chart.apply(saga, _berta(saga), "average", False, False, random.Random(1))
    assert _berta(saga).aging.warping_points == 3
