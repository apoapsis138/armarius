"""The load seam for covenants, labs, holdings and Tribunals: a word
outside its field's set, in a file of this computer's, is reset and
reported rather than stopping the saga opening, and data from the network
with one is refused (the shape check, ADR 0041)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import pytest
from support import everything_saga

from ars_magica_manager import shapes, storage
from ars_magica_manager.models import Covenant, Laboratory

Data = dict[str, Any]


def _data() -> Data:
    return json.loads(json.dumps(asdict(everything_saga())))


def _covenant(data: Data) -> Data:
    return data["covenants"][0]


def _magus(data: Data) -> str:
    return data["characters"][0]["id"]


def _censure(data: Data, word: str) -> None:
    clause: Data = {"number": "1", "status": "Broken"}
    clause["censure"] = {"character_id": _magus(data), "penalty": word}
    _covenant(data)["charter_of_covenant"]["clauses"] = [clause]


def _clause(data: Data, word: str) -> None:
    clause = {"number": "1", "status": word}
    _covenant(data)["charter_of_covenant"]["clauses"] = [clause]


def _seal(data: Data, word: str) -> None:
    seal = {"character_id": _magus(data), "standing": word}
    _covenant(data)["charter_of_covenant"]["seals"] = [seal]


def _possession(data: Data, word: str) -> None:
    _covenant(data)["possessions"][0]["kind"] = word


def _inhabitant(data: Data, word: str) -> None:
    _covenant(data)["inhabitants"][0]["kind"] = word


def _land(key: str) -> Callable[[Data, str], None]:
    def put(data: Data, word: str) -> None:
        project = {"id": "isle", "name": "The Isle", key: word}
        _covenant(data)["land_projects"] = [project]

    return put


def _hall(data: Data, word: str) -> None:
    data["tribunals"][0]["hall"] = word


#: Each stray word's place, the field it is reported by (within its
#: covenant or Tribunal), and its default.
STRAYS = [
    pytest.param(
        _censure,
        "charter_of_covenant.clauses[0].censure.penalty",
        "Privileges withheld",
        id="censure",
    ),
    pytest.param(
        _clause, "charter_of_covenant.clauses[0].status", "In force", id="clause"
    ),
    pytest.param(
        _seal, "charter_of_covenant.seals[0].standing", "Full member", id="seal"
    ),
    pytest.param(_possession, "kind", "item", id="possession"),
    pytest.param(_inhabitant, "kind", "inhabitant", id="inhabitant"),
    pytest.param(_land("shape"), "shape", "Open-ended cylinder", id="land-shape"),
    pytest.param(_land("wall_material"), "wall_material", "Stone", id="land-wall"),
    pytest.param(_land("fill"), "fill", "Soil or clay", id="land-fill"),
    pytest.param(_hall, "hall", "amphitheatre", id="hall"),
]


@pytest.mark.parametrize(("put", "key", "default"), STRAYS)
def test_a_stray_word_is_reset_and_reported(
    put: Callable[[Data, str], None], key: str, default: str
):
    data = _data()
    put(data, "Mazelike")
    _, resets = storage.opened_from_data(data)
    assert [(r.field, r.new) for r in resets if r.old == "Mazelike"] == [(key, default)]


@pytest.mark.parametrize(("put", "key", "default"), STRAYS)
def test_strict_refuses_a_stray_word(
    put: Callable[[Data, str], None], key: str, default: str
):
    data = _data()
    put(data, "Mazelike")
    with pytest.raises(ValueError, match=re.escape(f"{key}: not one of")):
        storage.saga_from_data(data, strict=True)


# -- ids the load gives records saved without one --

LONG = "c" * 198


def _ids_are_plain_unique_and_the_same_next_time(build: Callable[[], list[str]]):
    ids = build()
    assert all(shapes.is_plain_id(i) for i in ids), ids
    assert len(set(ids)) == len(ids)
    assert build() == ids


@pytest.mark.parametrize("owner", [LONG, ""], ids=["long-id", "no-id"])
def test_a_covenants_boons_and_hooks_get_plain_ids(owner: str):
    data = {
        "id": owner,
        "name": "C",
        "saga_id": "s",
        "boons_hooks": [{"vf_id": "a"}, {"vf_id": "a"}],
    }
    _ids_are_plain_unique_and_the_same_next_time(
        lambda: [bh.id for bh in Covenant.from_dict(data).boons_hooks]
    )


def test_a_boon_keeps_the_id_an_older_version_gave_it():
    data = {"id": "cov", "name": "C", "saga_id": "s", "boons_hooks": [{"vf_id": "a"}]}
    assert Covenant.from_dict(data).boons_hooks[0].id == "cov-bh0"


def test_a_boon_loads_as_an_instance_does():
    data = {
        "id": "cov",
        "name": "C",
        "saga_id": "s",
        "boons_hooks": [{"vf_id": "vf_brother_priest"}],
    }
    assert Covenant.from_dict(data).boons_hooks[0].vf_id == "vf_brother_chaplain"


def test_two_old_vis_stocks_of_one_art_get_two_plain_ids():
    data = {
        "id": LONG,
        "name": "C",
        "saga_id": "s",
        "vis_stock": {"Vim": 3, "vim": 2, "Ash wood": 1},
    }

    def ids() -> list[str]:
        cov = Covenant.from_dict(data)
        return [p.id for p in cov.possessions if p.kind == "vis_store"]

    _ids_are_plain_unique_and_the_same_next_time(ids)


def test_an_old_vis_stock_keeps_its_older_id():
    data = {"id": "cov", "name": "C", "saga_id": "s", "vis_stock": {"Vim": 3}}
    (store,) = Covenant.from_dict(data).possessions
    assert store.id == "vis_store_vim"


@pytest.mark.parametrize("owner", [LONG, ""], ids=["long-id", "no-id"])
def test_a_laboratorys_virtues_and_old_features_get_plain_ids(owner: str):
    data = {
        "id": owner,
        "name": "L",
        "covenant_id": "c",
        "virtues_flaws": [{"vf_id": "a"}, {"vf_id": "a"}],
        "features": ["Greater Feature: a window", "Lesser Feature: a door"],
    }

    def ids() -> list[str]:
        lab = Laboratory.from_dict(data)
        return [vf.id for vf in lab.virtues_flaws] + [f.id for f in lab.features]

    _ids_are_plain_unique_and_the_same_next_time(ids)


def test_an_old_tribunal_name_of_any_length_gives_a_plain_id():
    data = _data()
    data["covenants"][0]["tribunal_id"] = None
    data["covenants"][0]["tribunal"] = "The Tribunal of " + "Very " * 60 + "Long"
    opened, _ = storage.opened_from_data(data)
    tribunal_id = opened.covenants[0].tribunal_id
    assert tribunal_id is not None and shapes.is_plain_id(tribunal_id)


def test_old_secrets_of_the_same_words_get_different_ids():
    data = {
        "id": "cov",
        "name": "C",
        "saga_id": "s",
        "secrets": [{"text": "The spring is poisoned."}],
        "notes": "Shown.\n\nSecrets:\nThe spring is poisoned.",
    }
    secrets = Covenant.from_dict(data).secrets
    assert len(secrets) == 2
    assert secrets[0].id != secrets[1].id


def test_a_boon_given_an_id_never_takes_one_already_saved():
    data = {
        "id": "cov",
        "name": "C",
        "saga_id": "s",
        "boons_hooks": [{"vf_id": "a", "id": "cov-bh1"}, {"vf_id": "b"}],
    }
    _ids_are_plain_unique_and_the_same_next_time(
        lambda: [bh.id for bh in Covenant.from_dict(data).boons_hooks]
    )


def test_a_lab_virtue_given_an_id_never_takes_one_already_saved():
    data = {
        "id": "lab",
        "name": "L",
        "covenant_id": "c",
        "virtues_flaws": [{"vf_id": "a", "id": "lab-vf1"}, {"vf_id": "b"}],
    }
    _ids_are_plain_unique_and_the_same_next_time(
        lambda: [vf.id for vf in Laboratory.from_dict(data).virtues_flaws]
    )


def test_an_old_vis_stock_opens_and_saves():
    data = _data()
    _covenant(data)["vis_stock"] = {"Vim": 3.0}
    opened, _ = storage.opened_from_data(data)
    (store,) = [p for p in opened.covenants[0].possessions if p.art == "Vim"]
    assert store.pawns == 3
    storage.checked(opened)


def test_an_old_vis_stock_that_isnt_a_mapping_is_refused_by_name():
    data = {"id": "cov", "name": "C", "saga_id": "s", "vis_stock": ["Vim"]}
    with pytest.raises(ValueError, match="vis_stock"):
        Covenant.from_dict(data)


def test_an_old_tribunal_name_that_isnt_words_is_refused_by_name():
    data = _data()
    data["covenants"][0]["tribunal_id"] = None
    data["covenants"][0]["tribunal"] = 7
    with pytest.raises(ValueError, match="Tribunal"):
        storage.opened_from_data(data)


# -- the app's safety limits, on numbers the rules raise to a power --


def _beast_size(data: Data, value: float) -> None:
    beast = {"id": "goat", "name": "Goat", "size": value}
    project = {"id": "zoo", "name": "Zoo", "kind": "Menagerie", "beasts": [beast]}
    _covenant(data)["hermetic_projects"] = [project]


def _land_number(key: str) -> Callable[[Data, float], None]:
    def put(data: Data, value: float) -> None:
        project = {"id": "isle", "name": "The Isle", key: value}
        _covenant(data)["land_projects"] = [project]

    return put


def _economics(key: str) -> Callable[[Data, float], None]:
    def put(data: Data, value: float) -> None:
        _covenant(data)["economics"][key] = value

    return put


def _pawns(data: Data, value: float) -> None:
    _covenant(data)["possessions"][0]["pawns"] = value


MILLION = 1_000_000

#: Each number's place, its field and the most it may be (either way).
LIMITS = [
    pytest.param(_beast_size, "size", 30, id="beast-size"),
    pytest.param(_land_number("across_miles"), "across_miles", MILLION, id="across"),
    pytest.param(_land_number("wall_height"), "wall_height", MILLION, id="wall-high"),
    pytest.param(
        _land_number("wall_thickness"), "wall_thickness", MILLION, id="wall-thick"
    ),
    pytest.param(_land_number("aegis"), "aegis", MILLION, id="aegis"),
    pytest.param(
        _land_number("manors_settled"), "manors_settled", MILLION, id="manors"
    ),
    pytest.param(
        _land_number("forest_trees"), "forest_trees", 1000 * MILLION, id="trees"
    ),
    pytest.param(_economics("magic_grain"), "magic_grain", MILLION, id="grain"),
    pytest.param(
        _economics("ritual_magnitudes"), "ritual_magnitudes", MILLION, id="rituals"
    ),
    pytest.param(_pawns, "pawns", MILLION, id="vis"),
]


@pytest.mark.parametrize(("put", "key", "most"), LIMITS)
def test_a_number_at_the_apps_limit_opens(
    put: Callable[[Data, float], None], key: str, most: int
):
    data = _data()
    put(data, most)
    opened, _ = storage.opened_from_data(data)
    storage.checked(opened)


@pytest.mark.parametrize(("put", "key", "most"), LIMITS)
def test_a_number_past_the_apps_limit_is_refused_by_name(
    put: Callable[[Data, float], None], key: str, most: int
):
    data = _data()
    put(data, most + 1)
    with pytest.raises(ValueError, match=re.escape(f"{key}: outside the app's limit")):
        storage.opened_from_data(data)


def test_a_beast_too_small_for_the_app_is_refused_by_name():
    data = _data()
    _beast_size(data, -31)
    with pytest.raises(ValueError, match=re.escape("size: outside the app's limit")):
        storage.opened_from_data(data)


@pytest.mark.parametrize("value", [float("inf"), float("nan")])
def test_an_endless_island_is_refused_by_name(value: float):
    data = _data()
    _land_number("across_miles")(data, value)
    with pytest.raises(ValueError, match="across_miles"):
        storage.opened_from_data(data)
