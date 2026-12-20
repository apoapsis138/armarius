"""Living Conditions (rules/living.py): the seasons a guest stay takes from
home, a covenant with no season, a siege's days in a year, and what a place
adds."""

from __future__ import annotations

from support import everything_saga

from ars_magica_manager.models import (
    Character,
    Covenant,
    GuestStay,
    LabCharacteristics,
    Laboratory,
    Saga,
)
from ars_magica_manager.rules import living, sites


def _guest(stay: GuestStay) -> tuple[Saga, Character]:
    """A companion at a Summer covenant (+1) with a Health 4 laboratory
    (+2 while home half the year), away on `stay`, in 1220."""
    guest = Character(
        id="c",
        name="C",
        type="companion",
        covenant_id="cov",
        assigned_lab_id="lab",
        stay=stay,
    )
    saga = Saga(
        id="s",
        name="S",
        current_year=1220,
        covenants=[
            Covenant(id="cov", saga_id="s", name="Keep", covenant_season="Summer")
        ],
        laboratories=[
            Laboratory(
                id="lab",
                name="Lab",
                covenant_id="cov",
                owner_id="c",
                characteristics=LabCharacteristics(health=4),
            )
        ],
        characters=[guest],
    )
    return saga, guest


def test_a_stay_begun_last_winter_takes_all_this_year():
    saga, guest = _guest(GuestStay(host_id="other", year=1219, season="Winter"))
    assert living.living_conditions(saga, guest) == 1


def test_a_stay_not_yet_begun_takes_nothing():
    saga, guest = _guest(GuestStay(host_id="other", year=1221, season="Spring"))
    assert living.living_conditions(saga, guest) == 3


def test_a_stay_ending_this_year_takes_all_of_it():
    stay = GuestStay(host_id="other", year=1219, season="Spring", until_year=1220)
    saga, guest = _guest(stay)
    assert living.living_conditions(saga, guest) == 1


def test_a_covenant_with_no_season_gives_nothing():
    covenant = Covenant(id="cov", saga_id="s", name="Keep", covenant_season="")
    assert living.season_living(covenant, magi=True) == 0
    assert living.season_living(covenant, magi=False) == 0


def test_a_siege_over_before_the_year_has_no_days_in_it():
    assert living.siege_days_in("Spring", 1218, 91, 1220) == 0


def test_a_place_s_living_conditions_reach_those_who_live_there():
    saga = everything_saga()
    magus = saga.character("mag1")
    assert magus is not None
    covenant = saga.covenants[0]
    covenant.place_id, covenant.place_level = "drachenfels", 2
    before = living.living_conditions(saga, magus)
    drachenfels = sites.place(saga, "drachenfels")
    assert drachenfels is not None
    sites.effects(drachenfels).append(
        {"what": "living_conditions", "amount": 3, "where": "all"}
    )
    assert living.living_conditions(saga, magus) == before + 3
