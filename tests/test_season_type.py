"""A season is a `Season` (a `Literal`), not any word: the type checker
rules a typo out, and a saga file holding a stray season word opens with
it reset and noted (test_value_repair has the repair itself)."""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import pkgutil
import typing
from dataclasses import asdict

import pytest
from support import everything_saga

from ars_magica_manager import models, storage
from ars_magica_manager.models import SEASONS, Season


def test_the_seasons_are_the_types_words_in_the_years_order():
    assert SEASONS == ("Spring", "Summer", "Autumn", "Winter")
    assert SEASONS == typing.get_args(Season)


_SEASON_TYPES = (Season, Season | typing.Literal[""])


def _fields() -> list[tuple[str, str, object]]:
    """Each saved field of the models: (class, field, its type)."""
    found = []
    for info in pkgutil.iter_modules(models.__path__):
        module = importlib.import_module(f"{models.__name__}.{info.name}")
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if dataclasses.is_dataclass(cls) and cls.__module__ == module.__name__:
                hints = typing.get_type_hints(cls)
                found += [
                    (f"{info.name}.{name}", f.name, hints[f.name])
                    for f in dataclasses.fields(cls)
                ]
    return found


def test_no_saved_season_is_left_any_word():
    """A field named for a season and typed as any word slipped the typing."""
    loose = [(c, f) for c, f, t in _fields() if "season" in f and t is str]
    assert loose == []


def test_the_season_fields_are_all_typed():
    # 58 records' fields, besides the Meeting dict's season.
    typed = [(c, f) for c, f, t in _fields() if t in _SEASON_TYPES]
    assert len(typed) >= 58


def _data() -> dict:
    return json.loads(json.dumps(asdict(everything_saga())))


def test_a_saga_with_a_stray_season_opens_with_it_reset_and_noted():
    data = _data()
    data["current_season"] = "Midsummer"
    saga, resets = storage.opened_from_data(data)
    assert saga.current_season == "Spring"
    assert [(r.field, r.old, r.new) for r in resets] == [
        ("current_season", "Midsummer", "Spring")
    ]


def test_a_season_that_may_be_unset_is_cleared_not_guessed():
    data = _data()
    data["covenants"][0]["aegis_cast_season"] = "Fall"
    saga, resets = storage.opened_from_data(data)
    assert saga.covenants[0].aegis_cast_season == ""
    assert [(r.field, r.old, r.new) for r in resets] == [
        ("aegis_cast_season", "Fall", "")
    ]


def test_a_covenant_the_book_gives_no_season_keeps_none():
    """The Clan of Hibernia, a nomadic line, has no covenant season."""
    data = _data()
    data["covenants"][0]["covenant_season"] = ""
    saga, resets = storage.opened_from_data(data)
    assert saga.covenants[0].covenant_season == ""
    assert resets == []


def test_strict_refuses_a_stray_season():
    data = _data()
    data["current_season"] = "Midsummer"
    with pytest.raises(ValueError, match=r"current_season: not one of"):
        storage.saga_from_data(data, strict=True)
