"""The load seam for fights, sieges, battles, alchemy, Mystery Cults and the
other supplement records: a value of the wrong kind (a bool, or text that
looks like a number) is refused naming its field, never quietly turned into
a number first; a siege's days and engines stay inside the app's limit; a
stray word in a siege resets and is reported (the shape check, ADR 0012,
0041)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import pytest
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.models.common import COUNT_LIMIT

Data = dict[str, Any]


def _data() -> Data:
    return json.loads(json.dumps(asdict(everything_saga())))


def _fight(data: Data) -> Data:
    return data["fights"][0]


def _siege(data: Data) -> Data:
    return data["sieges"][0]


def _magus(data: Data) -> Data:
    return data["characters"][0]


def _initiative(data: Data, value: object) -> None:
    _fight(data)["initiative"] = {"a1": value}


def _grip(data: Data, value: object) -> None:
    _fight(data)["grips"] = [{"held": "a1", "by": "b1", "strength": value}]


def _wounds(data: Data, value: object) -> None:
    boglin = {"name": "Boglin", "wounds": {"light": value}}
    _fight(data)["sides"][0]["combatants"] = [boglin]


def _engines(data: Data, value: object) -> None:
    _siege(data)["engines"] = {"Mangonel": value}


def _walls(data: Data, value: object) -> None:
    _siege(data)["besieger_walls"] = [value, 0, 0, 0]


def _digestion(data: Data, value: object) -> None:
    _magus(data)["alchemy"] = {"digestion": {"shape_bonus": value}}


def _ingredient(data: Data, value: object) -> None:
    ingredient = {"name": "Phoenix ash", "bonus": value}
    _magus(data)["alchemy"] = {"ingredients": [ingredient]}


def _cult(data: Data, value: object) -> None:
    cult = {"id": "custom_cult_weavers", "name": "Weavers", "lore": "Weaver Lore"}
    data["custom_cults"] = [{**cult, "founded": value}]


def _component(data: Data, value: object) -> None:
    script = {"name": "The Loom", "components": [{"key": "quest", "bonus": value}]}
    degree = {"id": "weaver", "name": "Weaver", "script": script}
    cult = {"id": "custom_cult_weavers", "name": "Weavers", "lore": "Weaver Lore"}
    data["custom_cults"] = [{**cult, "degrees": [degree]}]


def _script_part(data: Data, value: object) -> None:
    plan = {
        "character_id": _magus(data)["id"],
        "year": 1220,
        "season": "Spring",
        "activity": "initiation",
        "script_components": [{"key": "quest", "bonus": value}],
    }
    data["season_plans"] = [plan]


def _rally(data: Data, value: object) -> None:
    data["battles"][0]["rallies"] = [{"before": value}]


#: Where a count is saved, and its field as a refusal names it.
COUNTS = [
    pytest.param(_initiative, "fights[*].initiative[a1]", id="initiative"),
    pytest.param(_grip, "fights[*].grips[*].strength", id="grip"),
    pytest.param(_wounds, "fights[*].sides[*].combatants[*].wounds.light", id="wounds"),
    pytest.param(_engines, "sieges[*].engines[Mangonel]", id="engines"),
    pytest.param(_walls, "sieges[*].besieger_walls[*]", id="walls"),
    pytest.param(_digestion, "characters[*].alchemy.digestion.shape_bonus", id="dig"),
    pytest.param(_ingredient, "characters[*].alchemy.ingredients[*].bonus", id="ing"),
    pytest.param(_cult, "custom_cults[*].founded", id="cult"),
    pytest.param(
        _component,
        "custom_cults[*].degrees[*].script.components[*].bonus",
        id="cult-script",
    ),
    pytest.param(_script_part, "season_plans[*].script_components[*].bonus", id="plan"),
    pytest.param(_rally, "battles[*].rallies[*].before", id="rally"),
]


def _star(name: str) -> str:
    """A field's name with each record or place as "[*]"."""
    return re.sub(r"\[[^\]]*\]", "[*]", name)


def _named(message: str) -> str:
    """A refusal's field, each record or place as "[*]"."""
    where, _, _ = message.partition(": ")
    return _star(where)


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("value", ["3", True])
@pytest.mark.parametrize(("put", "field"), COUNTS)
def test_a_count_of_the_wrong_kind_is_refused_by_its_field(
    put: Callable[[Data, object], None], field: str, value: object, strict: bool
):
    data = _data()
    put(data, value)
    with pytest.raises(ValueError) as refused:
        storage.saga_from_data(data, strict=strict)
    assert _named(str(refused.value)) == _star(field)


@pytest.mark.parametrize("strict", [False, True])
def test_a_covenant_era_dated_true_is_refused(strict: bool):
    data = _data()
    era = {"name": "Founding", "year": True}
    data["covenants"][0]["history"] = {"eras": [era]}
    with pytest.raises(ValueError, match="history"):
        storage.saga_from_data(data, strict=strict)


def test_an_older_lords_battle_with_engaged_ships_of_the_wrong_kind_is_refused():
    data = _data()
    battle = {"name": "Old fight", "events": [{"engaged_other": 5}]}
    data["neighbours"][0]["details"]["battles"] = [battle]
    with pytest.raises(ValueError, match="engaged_other"):
        storage.opened_from_data(data)


@pytest.mark.parametrize("product", ["", None])
def test_a_digestion_saved_with_no_product_makes_vis(product: object):
    data = _data()
    _magus(data)["alchemy"] = {"digestion": {"product": product}}
    opened, resets = storage.opened_from_data(data)
    assert resets == []
    alchemy = opened.characters[0].alchemy
    assert alchemy is not None
    assert alchemy.digestion is not None
    assert alchemy.digestion.product == "vis"


def test_a_plans_saved_die_of_the_wrong_kind_is_refused_by_name():
    data = _data()
    plan = {
        "character_id": _magus(data)["id"],
        "year": 1220,
        "season": "Spring",
        "activity": "study",
        "horoscope_die": 3.0,
    }
    data["season_plans"] = [plan]
    with pytest.raises(ValueError, match=r"season_plans\[.*\]\.horoscope_die: "):
        storage.opened_from_data(data)


def test_a_grapple_saved_without_its_holder_is_refused_by_name():
    data = _data()
    _fight(data)["grips"] = [{"held": "a1"}]
    with pytest.raises(ValueError, match=re.escape("grips[0].by: missing")):
        storage.opened_from_data(data)


# -- the app's safety limits on a siege --


def _days(data: Data, value: int) -> None:
    _siege(data)["days"] = value


def _garrison_engines(data: Data, value: int) -> None:
    _siege(data)["garrison_engines"] = {"Ballista": value}


def _supply_rolls(data: Data, value: int) -> None:
    _siege(data)["supply_rolls"] = value
    _siege(data)["next_supply_day"] = None


LIMITS = [
    pytest.param(_days, "days", id="days"),
    pytest.param(_engines, "engines[Mangonel]", id="engines"),
    pytest.param(_garrison_engines, "garrison_engines[Ballista]", id="garrison"),
    pytest.param(_supply_rolls, "supply_rolls", id="supply-rolls"),
]


@pytest.mark.parametrize("put", [p.values[0] for p in LIMITS])
def test_a_siege_at_the_apps_limit_opens(put: Callable[[Data, int], None]):
    data = _data()
    put(data, COUNT_LIMIT)
    opened, _ = storage.opened_from_data(data)
    storage.checked(opened)


@pytest.mark.parametrize(("put", "key"), LIMITS)
def test_a_siege_past_the_apps_limit_is_refused_by_name(
    put: Callable[[Data, int], None], key: str
):
    data = _data()
    put(data, COUNT_LIMIT + 1)
    with pytest.raises(ValueError, match=re.escape(f"{key}: outside the app's limit")):
        storage.opened_from_data(data)


def test_a_siege_with_supply_rolls_far_below_the_limit_is_refused_not_worked_out():
    data = _data()
    _supply_rolls(data, -(10**15))
    with pytest.raises(ValueError, match=re.escape("supply_rolls: outside the app's")):
        storage.opened_from_data(data)


# -- a stray word in a siege --


def _stray(data: Data, key: str) -> None:
    """A stray word in a siege saved before a whole wall's measure was
    kept, which the load works out."""
    _siege(data)[key] = "Mazelike"
    _siege(data)["days"] = 3
    _siege(data)["wall_max"] = None
    _siege(data)["next_supply_day"] = None


@pytest.mark.parametrize("key", ["defenses", "supplies"])
def test_a_stray_siege_quality_is_reset_and_reported(key: str):
    data = _data()
    _stray(data, key)
    opened, resets = storage.opened_from_data(data)
    assert [(r.field, r.new) for r in resets if r.old == "Mazelike"] == [
        (key, "Standard")
    ]
    assert getattr(opened.sieges[0], key) == "Standard"


@pytest.mark.parametrize("key", ["defenses", "supplies"])
def test_strict_refuses_a_stray_siege_quality(key: str):
    data = _data()
    _stray(data, key)
    with pytest.raises(ValueError, match=re.escape(f"{key}: not one of")):
        storage.saga_from_data(data, strict=True)
