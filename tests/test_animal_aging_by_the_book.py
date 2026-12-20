"""Animal Aging as written (Grogs p. 138): a species' own lifespan scales the
human figures, each rounded down by the DE default (DE p. 6), and the
rolls over one a season all fall in Winter."""

from fractions import Fraction

import pytest

from ars_magica_manager.models import (
    SEASONS,
    AnimalForm,
    Character,
    VirtueFlawInstance,
)
from ars_magica_manager.models.character import AnimalKind
from ars_magica_manager.rules import aging
from ars_magica_manager.rules import animal_aging as aa
from ars_magica_manager.rules.animal_aging import AgingFigures


def _beast(kind: AnimalKind = "clawed", lifespan: int | None = None) -> Character:
    return Character(
        id="b",
        name="Beast",
        type="grog",
        animal=AnimalForm(kind, "Beast", "Beast", lifespan),
    )


@pytest.mark.parametrize(
    ("lifespan", "grown", "aging_from"),
    [(25, 2, 17), (10, 1, 7)],  # Grogs p. 138
)
def test_a_species_grown_and_aging_ages_round_down(
    lifespan: int, grown: int, aging_from: int
) -> None:
    found = aa.scaled(lifespan)
    assert (found.grown, found.aging_from) == (grown, aging_from)


def test_years_a_point_round_down():
    # 10 / (50 / 18) = 3.6 years a point.
    assert aa.scaled(18).years_a_point == 3


def test_rolls_a_year_round_down():
    assert aa.scaled(20).rolls_a_year == 2  # 50 / 20 = 2.5


def test_years_between_rolls_round_down():
    assert aa.scaled(125).rolls_a_year == Fraction(1, 2)  # every 2.5 years


def test_a_lifespan_of_fifty_is_a_man_s():
    assert aa.scaled(50) == aa.HUMAN


def test_a_tiny_lifespan_still_takes_a_year_a_point():
    assert aa.scaled(1) == AgingFigures(1, 1, 1, 1, Fraction(50))


def test_every_roll_over_one_a_season_falls_in_winter():
    six = _beast("clawed", 8)  # 50 / 8 = 6.25: six a year
    assert [aa.rolls_in_season(six, 9, s) for s in SEASONS] == [1, 1, 1, 3]
    horse = _beast("hoofed")
    assert [aa.rolls_in_season(horse, 21, s) for s in SEASONS] == [0, 0, 0, 2]
    assert aa.schedule_text(horse).endswith("2 rolls a year (2 in Winter)")


def test_a_trait_s_aging_start_is_scaled_to_the_animal_s_life():
    # Strong Faerie Blood's 50 for 35 (DE p. 110) is a man's figure: a
    # horse living 27 years starts at 50 x 27 / 50 = 27, past its kind's 20.
    horse = _beast("hoofed")
    horse.virtues_flaws = [VirtueFlawInstance("vf_strong_faerie_blood")]
    assert aging.start_age(horse) == 27
    # A dog living 9 years: 9, past its kind's 6.
    dog = _beast("clawed")
    dog.virtues_flaws = [VirtueFlawInstance("vf_strong_faerie_blood")]
    assert aging.start_age(dog) == 9
    person = Character(id="p", name="P", type="grog")
    person.virtues_flaws = [VirtueFlawInstance("vf_strong_faerie_blood")]
    assert aging.start_age(person) == 50


def test_a_scaled_aging_start_rounds_down():
    # 40 x 27 / 50 = 21.6 for a horse: 21, not 22 (DE p. 6).
    assert aa.scaled_start(_beast("hoofed"), 40) == 21
    assert aa.scaled_start(Character(id="p", name="P", type="grog"), 40) == 40


def test_an_animal_with_no_kind_uses_human_figures():
    unnamed = Character(
        id="u",
        name="Unnamed",
        type="grog",
        animal=AnimalForm("", "Unnamed", "Unnamed"),  # type: ignore[arg-type]
    )
    assert aa.figures(unnamed) == aa.HUMAN
    assert aa.scaled_start(unnamed, 40) == 40
