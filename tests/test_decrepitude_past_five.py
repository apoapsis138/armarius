"""Decrepitude past 5: the book prints no cap, Aging Points keep counting
as an Ability's experience (DE p. 392, totals DE p. 375), and 5 or more
is bedridden and dying (DE p. 392)."""

import random

import pytest

from ars_magica_manager import seasons
from ars_magica_manager.book_packs import builder
from ars_magica_manager.book_packs.builder import StatBlock
from ars_magica_manager.models import (
    Aging,
    Character,
    Characteristics,
    Covenant,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import aging, body_state


class _Faces(random.Random):
    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args: object, **kwargs: object) -> int:
        return self.faces.pop(0) if self.faces else 5

    def randint(self, a: int, b: int) -> int:
        return self.faces.pop(0) if self.faces else 5


@pytest.mark.parametrize("score", [0, 5, 6, 9])
def test_a_typed_decrepitude_of_any_whole_score_stands(score: int):
    assert aging.decrepitude_problem(score) is None


def test_a_typed_decrepitude_below_none_is_refused():
    assert aging.decrepitude_problem(-1)


@pytest.mark.parametrize(
    ("points", "score"),
    [(74, 4), (75, 5), (104, 5), (105, 6), (139, 6), (140, 7)],
)
def test_aging_points_raise_decrepitude_past_5_on_the_ability_scale(
    points: int, score: int
):
    assert aging.decrepitude_score(points) == score


def test_a_pack_block_past_the_next_step_builds_at_the_score_its_points_give():
    block: StatBlock = {"decrepitude": (5, 30)}
    built = builder.Builder("Test", source="B&S").stats(
        Character(id="a", name="A", type="magus"), block
    )
    assert (built.aging.decrepitude, built.aging.decrepitude_points) == (6, 105)


def test_unnatural_vitality_need_not_die_at_5():
    priest = Character(id="p", name="Amenhotep", type="magus")
    priest.aging.decrepitude = 6
    priest.virtues_flaws = [VirtueFlawInstance("vf_unnatural_vitality")]
    assert not aging.dying(priest)
    assert body_state.may_act(priest).reasons == ()


def test_the_unaging_still_die_at_5():
    magus = Character(id="m", name="Tiberius", type="magus")
    magus.aging.decrepitude = 5
    magus.virtues_flaws = [VirtueFlawInstance("vf_unaging")]
    assert aging.dying(magus)


def _old_saga(longevity: int) -> Saga:
    covenant = Covenant(id="cov", saga_id="s", name="Keep", living_conditions_magi=1)
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="cov")
    magus.characteristics = Characteristics(stamina=1, intelligence=3)
    magus.background.year_born = 1160
    magus.aging = Aging(
        decrepitude=5, decrepitude_points=100, longevity_modifier=longevity
    )
    saga = Saga(id="s", name="S", covenants=[covenant], characters=[magus])
    saga.current_season = "Winter"
    return saga


def test_a_terminal_aging_crisis_kills():
    saga = _old_saga(0)
    seasons.year_end_aging(saga, _Faces(1, 4, 9))
    [magus] = saga.characters
    assert "Terminal illness" in magus.diary[-1].details
    assert magus.wounds.dead
    [died] = [e for e in magus.diary if e.name == "Died"]
    assert (died.year, died.season, died.details) == (
        saga.current_year,
        "Winter",
        "An Aging Crisis",
    )


def test_the_longevity_ritual_sees_a_terminal_crisis_through():
    saga = _old_saga(1)
    seasons.year_end_aging(saga, _Faces(9, 9))
    [magus] = saga.characters
    assert "Terminal illness" in magus.diary[-1].details
    assert not magus.wounds.dead


@pytest.mark.parametrize(("score", "points"), [(5, 75), (6, 105), (7, 140)])
def test_the_least_points_for_a_score_past_5(score: int, points: int):
    assert aging.points_for_score(score) == points


def test_adding_aging_points_at_5_carries_decrepitude_to_6():
    record = Aging(decrepitude=5, decrepitude_points=100)
    aging.add_decrepitude(record, 5)
    assert (record.decrepitude, record.decrepitude_points) == (6, 105)


def test_a_character_past_5_is_still_flagged_dying_at_their_own_score():
    magus = Character(id="m", name="Tiberius", type="magus")
    magus.aging.decrepitude = 6
    [reason] = body_state.may_act(magus).reasons
    assert reason.text.startswith("Decrepitude 6: bedridden")


def test_a_crisis_roll_at_5_needs_the_points_to_reach_6():
    magus = Character(id="m", name="Tiberius", type="magus")
    magus.aging = Aging(decrepitude=5, decrepitude_points=75)
    magus.background.year_born = 1150
    result = aging.roll(magus, 70, 0, 0, _Faces(6))
    assert (result.total, result.crisis) == (13, True)
    assert result.any_points == 30


def test_one_point_short_of_6_needs_one_more():
    magus = Character(id="m", name="Tiberius", type="magus")
    magus.aging = Aging(decrepitude=5, decrepitude_points=104)
    magus.background.year_born = 1150
    assert aging.roll(magus, 70, 0, 0, _Faces(6)).any_points == 1
