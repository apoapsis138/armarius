"""Body's saved fields come back from a save as they went in, an older save
without them loads with their defaults, and a hand-edited Incapacitated
flag with no count loads as one wound."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import storage
from ars_magica_manager.models import (
    Character,
    Condition,
    Disease,
    Saga,
    Wounds,
    WoundState,
)


def _loaded(**saved: Any) -> Character:
    return Character.from_dict({"id": "c", "name": "C", "type": "grog", **saved})


def test_every_saved_body_field_survives_a_save_and_load() -> None:
    patient = Character(
        id="patient",
        name="Patient",
        type="grog",
        fatigue_level="weary",
        long_term_fatigue=1,
        wounds=Wounds(
            light=1,
            incapacitating=2,
            dead=True,
            death_cause="Fell from the tower",
            deprived_fatigue=1,
            states=[WoundState("light", "poison", 3, 2, days=4.5)],
            diseases=[Disease("The Ague", days=6.5)],
        ),
        conditions=[Condition("Clumsy", days=2.5)],
    )
    saga = Saga(id="body_saved", name="Body", characters=[patient], season_day=37)
    storage.save_saga(saga)

    loaded = storage.load_saga(saga.id)

    assert loaded.season_day == 37
    assert loaded.characters[0] == patient


def test_an_older_save_without_body_fields_loads_with_their_defaults() -> None:
    patient = _loaded(
        wounds={
            "light": 1,
            "states": [{"severity": "light"}],
            "diseases": [{"name": "The Ague"}],
        },
        conditions=[{"name": "Clumsy"}],
    )
    wounds = patient.wounds
    assert (wounds.incapacitating, wounds.incapacitated) == (0, False)
    assert (wounds.death_cause, wounds.deprived_fatigue) == ("", 0)
    assert [s.days for s in wounds.states] == [0]
    assert [c.days for c in patient.conditions] == [0]
    assert [d.days for d in wounds.diseases] == [0]
    assert Saga.from_dict({"id": "old", "name": "Old"}).season_day == 0


def test_a_hand_edited_incapacitated_flag_with_no_count_loads_as_one_wound() -> None:
    wounds = _loaded(wounds={"incapacitated": True}).wounds
    assert (wounds.incapacitating, wounds.incapacitated) == (1, True)
