"""A Characteristic a saved record names is one of the eight (DE p. 27), by
its name ("Presence") or as the sheet keeps it ("presence"), or none: the
rules look it up on the character's Characteristics, so any other word is
refused from the network, and reset to none and reported in a file of this
computer's, instead of reaching a lookup that can't answer it."""

from dataclasses import asdict

import pytest

from ars_magica_manager import storage
from ars_magica_manager.models import AbilityDef, Saga, SeasonPlan


def _saga() -> Saga:
    return Saga(
        id="s",
        name="S",
        season_plans=[
            SeasonPlan(
                character_id="m",
                year=1220,
                season="Spring",
                activity="working_season",
                characteristic="presence",
            )
        ],
        custom_abilities=[
            AbilityDef(
                id="ab_sense",
                name="Sense the Hidden",
                category="Supernatural",
                characteristic="Perception",
            )
        ],
    )


def test_a_characteristic_by_its_name_or_its_sheet_key_loads() -> None:
    saga = storage.saga_from_data(asdict(_saga()), strict=True)
    assert saga.season_plans[0].characteristic == "presence"
    assert saga.custom_abilities[0].characteristic == "Perception"


@pytest.mark.parametrize("word", ["cunning", "from_dict", "Pre"])
def test_a_season_plans_characteristic_outside_the_eight_is_refused(
    word: str,
) -> None:
    data = asdict(_saga())
    data["season_plans"][0]["characteristic"] = word
    with pytest.raises(ValueError) as refused:
        storage.saga_from_data(data, strict=True)
    assert str(refused.value).startswith("season_plans[0].characteristic: not one of")


def test_a_files_characteristic_outside_the_eight_is_reset_and_reported() -> None:
    data = asdict(_saga())
    data["season_plans"][0]["characteristic"] = "cunning"
    saga, resets = storage.opened_from_data(data)
    assert saga.season_plans[0].characteristic == ""
    assert [(r.field, r.old, r.new) for r in resets] == [
        ("season_plans[0].characteristic", "cunning", "")
    ]


def test_a_saga_abilitys_characteristic_outside_the_eight_is_refused() -> None:
    data = asdict(_saga())
    data["custom_abilities"][0]["characteristic"] = "Luck"
    with pytest.raises(ValueError, match="unknown Characteristic 'Luck'"):
        storage.saga_from_data(data)
