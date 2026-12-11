"""A Tribunal package names the type of the data it keeps, and the saga's
load checks that data against it (ADR 0012): a value of the wrong kind
refuses the open, naming the field, and a key an older save lacks is
filled once with its default, so the package's screens read each key
directly."""

from dataclasses import asdict
from typing import Any, cast

import pytest

from ars_magica_manager import storage
from ars_magica_manager.models import Meeting, Saga, Tribunal
from ars_magica_manager.tribunal_packages import rhine_library


def _data(
    package: str, package_data: dict[str, Any], meeting: dict[str, Any] | None = None
) -> dict[str, Any]:
    tribunal = Tribunal(
        id="t",
        name="T",
        package=package,
        package_data=package_data,
        meeting=cast(Meeting, meeting),
    )
    return asdict(Saga(id="s", name="S", tribunals=[tribunal]))


WRONG = [
    (
        "rhine",
        {"rhine": {"library_credit": [{"magus_id": "m", "used": "three"}]}},
        None,
        "package_data.rhine.library_credit[0].used: expected int, not str",
    ),
    (
        "rhine",
        {"rhine": {"library_credit": [{"magus_id": "m", "given": [{"seasons": "2"}]}]}},
        None,
        "package_data.rhine.library_credit[0].given[0].seasons: expected int, not str",
    ),
    (
        "rhine",
        {"rhine": {"library_searches": [{"magus_id": "m", "year": "1220"}]}},
        None,
        "package_data.rhine.library_searches[0].year: expected int, not str",
    ),
    (
        "rhine",
        {"rhine": {"library_credit": ["m"]}},
        None,
        "package_data.rhine.library_credit[0]: expected a record",
    ),
    (
        "theban",
        {"theban": {"magi": [{"character_id": "m", "shards": [1]}]}},
        None,
        "package_data.theban.magi[0].shards: expected int, not list",
    ),
    (
        "theban",
        {},
        {"theban": {"assembly": {"reparations": {"m": {"what": "", "pawns": "7"}}}}},
        "meeting.theban.assembly.reparations[m].pawns: expected int, not str",
    ),
    (
        "theban",
        {},
        {"theban": {"ostrakismos": {"rounds": [{"sherds": {"m": 3}, "no_one": "1"}]}}},
        "meeting.theban.ostrakismos.rounds[0].no_one: expected int, not str",
    ),
    (
        "theban",
        {},
        {"theban": {"presentation": [{"name": "Ilya", "tokens": "2"}]}},
        "meeting.theban.presentation[0].tokens: expected int, not str",
    ),
    (
        "grand",
        {"grand": {"delegates": [{"id": "d", "proxies": "2"}]}},
        None,
        "package_data.grand.delegates[d].proxies: expected int, not str",
    ),
    (
        "rhine",
        {"rhine": []},
        None,
        "package_data[rhine]: expected a record",
    ),
    # A package's data is checked when the Tribunal follows another now:
    # switching back finds it again.
    (
        "core",
        {"rhine": {"library_credit": [{"magus_id": "m", "granted": 1.5}]}},
        None,
        "package_data.rhine.library_credit[0].granted: expected int, not float",
    ),
]


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize(("package", "package_data", "meeting", "field"), WRONG)
def test_a_wrong_kind_of_value_in_a_packages_data_refuses_the_open(
    package: str,
    package_data: dict[str, Any],
    meeting: dict[str, Any] | None,
    field: str,
    strict: bool,
) -> None:
    with pytest.raises(ValueError) as refused:
        storage.saga_from_data(_data(package, package_data, meeting), strict=strict)
    assert str(refused.value) == f"tribunals[t].{field}"


def test_a_ledger_saved_without_a_count_opens_with_0() -> None:
    data = _data(
        "rhine", {"rhine": {"library_credit": [{"magus_id": "m", "given": [{}]}]}}
    )
    tribunal = storage.saga_from_data(data).tribunals[0]
    ledger = rhine_library.ledgers(tribunal)[0]
    assert (ledger["granted"], ledger["used"], ledger["given"][0]["seasons"]) == (
        0,
        0,
        0,
    )
    assert rhine_library.credit_left(ledger) == 0


def test_a_theban_entry_saved_with_a_count_of_none_opens_with_0() -> None:
    data = _data(
        "theban", {"theban": {"magi": [{"character_id": "m", "shards": None}]}}
    )
    tribunal = storage.saga_from_data(data).tribunals[0]
    assert tribunal.package_data["theban"]["magi"][0] == {
        "character_id": "m",
        "tokens": 0,
        "shards": 0,
    }


def test_a_search_saved_without_a_level_keeps_none() -> None:
    data = _data(
        "rhine",
        {"rhine": {"library_searches": [{"magus_id": "m", "year": 1220}]}},
    )
    search = rhine_library.searches(storage.saga_from_data(data).tribunals[0])[0]
    assert search["level"] is None


def test_a_search_saved_without_a_year_keeps_none() -> None:
    data = _data("rhine", {"rhine": {"library_searches": [{"magus_id": "m"}]}})
    search = rhine_library.searches(storage.saga_from_data(data).tribunals[0])[0]
    assert search["year"] is None


def test_a_key_that_may_be_left_out_opens_when_saved_as_none() -> None:
    data = _data(
        "grand",
        {"grand": {"delegates": [{"id": "d", "proxies": None}]}},
        {"theban": {"ostrakismos": {"before": None}}},
    )
    tribunal = storage.saga_from_data(data).tribunals[0]
    assert tribunal.package_data["grand"]["delegates"] == [{"id": "d"}]
    assert cast(dict[str, Any], tribunal.meeting)["theban"] == {"ostrakismos": {}}


def test_the_meetings_theban_part_saved_without_its_counts_opens_with_0() -> None:
    data = _data(
        "theban",
        {},
        {
            "theban": {
                "assembly": {"reparations": {"m": {"what": "a book"}}},
                "ostrakismos": {"rounds": [{"sherds": {"m": 3}}]},
                "presentation": [{"name": "Ilya"}],
            }
        },
    )
    meeting = cast(dict[str, Any], storage.saga_from_data(data).tribunals[0].meeting)
    held = meeting["theban"]
    assert held["assembly"]["reparations"]["m"] == {
        "what": "a book",
        "pawns": 0,
        "wanted": 0,
    }
    assert held["ostrakismos"]["rounds"] == [{"sherds": {"m": 3}, "no_one": 0}]
    assert held["presentation"] == [{"name": "Ilya", "tokens": 0}]


def test_a_tribunal_without_any_package_data_opens() -> None:
    tribunal = storage.saga_from_data(_data("rhine", {})).tribunals[0]
    assert tribunal.package_data == {}


def test_a_package_that_names_no_type_keeps_its_data_as_saved() -> None:
    data = _data("levant", {"levant": {"anything": ["as", {"it": "was"}]}})
    tribunal = storage.saga_from_data(data, strict=True).tribunals[0]
    assert tribunal.package_data == {"levant": {"anything": ["as", {"it": "was"}]}}


def test_a_tribunal_with_no_package_data_opens() -> None:
    tribunal = storage.saga_from_data(_data("rhine", {"rhine": {}})).tribunals[0]
    assert tribunal.package_data == {"rhine": {}}
