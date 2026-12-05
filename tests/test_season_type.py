"""A season is a `Season` (a `Literal`), not any word: the type checker
rules a typo out, and a saga file holding a stray season word opens with
it reset and noted (test_value_repair has the repair itself)."""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import pkgutil
import types
import typing
from dataclasses import asdict
from typing import Any

import pytest
from support import everything_saga

from ars_magica_manager import models, place_events, storage, stories, town_charter
from ars_magica_manager.models import SEASONS, Neighbour, Season


def test_the_seasons_are_the_types_words_in_the_years_order():
    assert SEASONS == ("Spring", "Summer", "Autumn", "Winter")
    assert SEASONS == typing.get_args(Season)


_SEASON_TYPES = (Season, Season | typing.Literal[""])


#: Modules beside the models whose saved dicts (in a record's details)
#: hold a season.
_DETAILS = (stories, place_events, town_charter)


def _fields() -> list[tuple[str, str, object]]:
    """Each saved field of the models and of the saved dicts: (class,
    field, its type)."""
    modules = [
        importlib.import_module(f"{models.__name__}.{info.name}")
        for info in pkgutil.iter_modules(models.__path__)
    ]
    found = []
    for module in (*modules, *_DETAILS):
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ != module.__name__:
                continue
            if dataclasses.is_dataclass(cls):
                names = [f.name for f in dataclasses.fields(cls)]
            elif typing.is_typeddict(cls):
                names = list(cls.__annotations__)
            else:
                continue
            hints = typing.get_type_hints(cls)
            found += [(f"{module.__name__}.{name}", n, hints[n]) for n in names]
    return found


def _any_word(hint: object) -> bool:
    """`str`, or a union holding it (`str | None`)."""
    union = isinstance(hint, types.UnionType) or typing.get_origin(hint) is typing.Union
    return hint is str or (union and str in typing.get_args(hint))


def test_no_saved_season_is_left_any_word():
    """A field named for a season and typed as any word slipped the typing."""
    loose = [(c, f) for c, f, t in _fields() if "season" in f and _any_word(t)]
    assert loose == []


def test_the_season_fields_are_all_typed():
    typed = [(c, f) for c, f, t in _fields() if t in _SEASON_TYPES]
    # 58 records' fields, and 6 saved dicts' (Meeting, Told, Stage, ...).
    assert len(typed) == 64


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


@pytest.mark.parametrize(
    ("where", "field"),
    [
        (("covenants", 0, "charter_of_covenant"), "season"),
        (("covenants", 0, "hermetic_projects", 0), "season"),
        (("covenants", 0, "hermetic_projects", 0, "works", 0), "season"),
    ],
)
def test_a_season_a_record_checked_itself_is_reset_too(
    where: tuple[str | int, ...], field: str
):
    """Records that once refused a stray season themselves leave it to
    the repair, so the saga still opens."""
    data = _data()
    record: Any = data
    for step in where:
        record = record[step]
    record[field] = "Fall"
    _saga, resets = storage.opened_from_data(data)
    assert [(r.field.rsplit(".")[-1], r.old) for r in resets] == [(field, "Fall")]


def test_a_covenant_stop_with_a_stray_season_is_reset():
    data = _data()
    stop = {"year": 1220, "season": "Fall", "place_id": data["neighbours"][0]["id"]}
    data["covenants"][0]["stops"] = [stop]
    saga, resets = storage.opened_from_data(data)
    assert saga.covenants[0].stops[0].season == "Spring"
    assert [(r.field, r.old) for r in resets] == [("stops[0].season", "Fall")]


def test_a_story_told_in_a_stray_season_stays_told():
    """A story's told date is kept in its details, which load doesn't
    repair: a stray season there doesn't make the story move again."""
    story = Neighbour(id="s", name="The Tale", kind=stories.STORY)
    story.details[stories.TOLD] = {"year": 1221, "season": "spring"}
    assert stories.is_told(story)
    assert stories.told(story) == {"year": 1221, "season": ""}


def test_strict_refuses_a_stray_season():
    data = _data()
    data["current_season"] = "Midsummer"
    with pytest.raises(ValueError, match=r"current_season: not one of"):
        storage.saga_from_data(data, strict=True)
