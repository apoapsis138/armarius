"""The load seam, swept: a value of the wrong kind in any saved record field
(text where a number goes, a number where text goes, a bool for a number)
is refused by the saga load, strict or not, with a ValueError naming the
field: never a traceback, never taken in quietly.

Every plain field of every record the full test saga holds is tried, at
each place it is saved (a Reputation's score and a Personality Trait's are
tried apart, as each loads its own way). A ratchet: the fields that still
fail are listed in `load_sweep_ratchet.txt` (one a line, sorted, so stories
mending different records merge cleanly). The list only shrinks: a mended
field comes off it, and a field not on it that fails, fails here.
"""

from __future__ import annotations

import dataclasses
import json
import re
import types
import typing
from collections.abc import Callable, Iterator
from dataclasses import asdict
from functools import cache
from pathlib import Path
from typing import Any, Literal, Union, get_args, get_origin

import pytest
from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.models import Saga
from ars_magica_manager.models.definitions import AbilityDef
from ars_magica_manager.models.mystery_cults import MysteryCult

RATCHET_FILE = Path(__file__).with_name("load_sweep_ratchet.txt")

_PLAIN = (str, int, float, bool)


def _bare(hint: Any) -> Any:
    """`hint` without its `| None`."""
    if get_origin(hint) in (Union, types.UnionType):
        args = tuple(a for a in get_args(hint) if a is not type(None))
        if len(args) == 1:
            return args[0]
    return hint


def _wrong(hint: Any) -> list[object]:
    """Values of the wrong kind for a field of type `hint`: for a plain
    value, and for a list or dict of plain values, an entry of the wrong
    kind. None for a field holding records (they are walked) or anything
    looser."""
    hint = _bare(hint)
    if hint is bool:
        return ["yes"]
    if hint is int:
        return ["three", True]
    if hint is float:
        return ["three"]
    if hint is str or get_origin(hint) is Literal:
        return [7]
    args = get_args(hint)
    if (
        get_origin(hint) in (list, tuple, set, frozenset)
        and args
        and (_bare(args[0]) in _PLAIN or get_origin(_bare(args[0])) is Literal)
    ):
        return [[value] for value in _wrong(args[0])]
    if get_origin(hint) is dict and len(args) == 2 and _bare(args[1]) in _PLAIN:
        return [{"Key": value} for value in _wrong(args[1])]
    return []


def _held(hint: Any) -> tuple[type | None, str]:
    """The record a field of type `hint` holds, and how: one, a list of
    them, or a dict of them."""
    hint = _bare(hint)
    if dataclasses.is_dataclass(hint) and isinstance(hint, type):
        return hint, "one"
    args = get_args(hint)
    if get_origin(hint) in (list, tuple) and args:
        inner = _bare(args[0])
        if dataclasses.is_dataclass(inner) and isinstance(inner, type):
            return inner, "list"
    if get_origin(hint) is dict and len(args) == 2:
        inner = _bare(args[1])
        if dataclasses.is_dataclass(inner) and isinstance(inner, type):
            return inner, "dict"
    return None, ""


@dataclasses.dataclass(frozen=True)
class _Case:
    #: Where the field is saved, records and list places alike as "[*]".
    name: str
    #: The keys and places to reach it in the saved data.
    path: tuple[str | int, ...]
    wrong: object


def _cases(data: dict[str, Any], cls: type, path: tuple, name: str) -> Iterator[_Case]:
    hints = typing.get_type_hints(cls)
    for field in dataclasses.fields(cls):
        if field.name not in data:
            continue
        here, value = f"{name}.{field.name}" if name else field.name, data[field.name]
        held, how = _held(hints[field.name])
        if held is None:
            for wrong in _wrong(hints[field.name]):
                yield _Case(here, (*path, field.name), wrong)
        elif how == "one" and isinstance(value, dict):
            yield from _cases(value, held, (*path, field.name), here)
        elif how in ("list", "dict") and isinstance(value, list | dict):
            places = enumerate(value) if isinstance(value, list) else value.items()
            for place, item in places:
                if isinstance(item, dict):
                    yield from _cases(
                        item, held, (*path, field.name, place), here + "[*]"
                    )


def _least(hint: Any) -> object:
    """The least value of the right kind for a field of type `hint`."""
    if get_origin(hint) in (Union, types.UnionType) and type(None) in get_args(hint):
        return None
    if get_origin(hint) is Literal:
        return get_args(hint)[0]
    if dataclasses.is_dataclass(hint) and isinstance(hint, type):
        return _least_record(hint)
    if get_origin(hint) in (Union, types.UnionType):
        return _least(get_args(hint)[0])
    origin: Any = get_origin(hint) or hint
    least: dict[Any, object] = {str: "a", int: 0, float: 0.0, bool: False}
    return least[origin] if origin in least else origin()


def _least_record(cls: type) -> object:
    """A record of `cls` with only the fields it must have, each the least."""
    hints = typing.get_type_hints(cls)
    return cls(
        **{
            f.name: _least(hints[f.name])
            for f in dataclasses.fields(cls)
            if f.init
            and f.default is dataclasses.MISSING
            and f.default_factory is dataclasses.MISSING
        }
    )


def _absent(data: dict[str, Any], cls: type) -> Iterator[tuple[dict, str, object]]:
    """Each place in `data` (a saved `cls`) where a record could be saved
    but none is: the holder, the key and a least record to save there."""
    hints = typing.get_type_hints(cls)
    for field in dataclasses.fields(cls):
        held, how = _held(hints[field.name])
        value = data.get(field.name)
        if held is None or field.name not in data:
            continue
        if how == "one" and isinstance(value, dict):
            yield from _absent(value, held)
        elif how in ("list", "dict") and value:
            items = value if isinstance(value, list) else value.values()
            yield from (
                place
                for item in items
                if isinstance(item, dict)
                for place in _absent(item, held)
            )
        elif (least := _least_saved(held)) is not None:
            filled = {"one": least, "list": [least], "dict": {"a": least}}[how]
            yield data, field.name, filled


#: Records whose own checks refuse the least values, made by hand.
_MADE: dict[type, Callable[[], object]] = {
    AbilityDef: lambda: AbilityDef("custom_ability_a", "A", "General"),
    MysteryCult: lambda: MysteryCult("custom_cult_a", "A", "A Lore"),
}


def _least_saved(cls: type) -> dict[str, Any] | None:
    """A least record of `cls` as saved, or None for one the sweep can't
    make (its own checks refuse the least values)."""
    try:
        made = _MADE[cls]() if cls in _MADE else _least_record(cls)
        return asdict(made)  # pyright: ignore[reportArgumentType]
    except Exception:  # noqa: BLE001  (any refusal: that record is skipped)
        return None


@cache
def _saved() -> str:
    """The full test saga, with a least record wherever it holds none, so
    every record's fields are tried: each one kept only if the saga still
    loads with it."""
    data = asdict(everything_saga())
    for holder, key, filled in list(_absent(data, Saga)):
        before = holder[key]
        holder[key] = filled
        try:
            storage.saga_from_data(json.loads(json.dumps(data)))
        except Exception:  # noqa: BLE001  (a record that can't stand alone)
            holder[key] = before
    return json.dumps(data)


def _groups() -> list[str]:
    """The saga's own fields (as "saga") and each field holding records."""
    hints = typing.get_type_hints(Saga)
    held = [f.name for f in dataclasses.fields(Saga) if _held(hints[f.name])[0]]
    return ["saga", *held]


def _group_cases(group: str) -> Iterator[_Case]:
    """Each place, once, in group `group`: the first record saved there."""
    data = json.loads(_saved())
    seen: set[tuple[str, str]] = set()
    if group == "saga":
        hints = typing.get_type_hints(Saga)
        found = (
            _Case(f.name, (f.name,), wrong)
            for f in dataclasses.fields(Saga)
            if f.name in data and _held(hints[f.name])[0] is None
            for wrong in _wrong(hints[f.name])
        )
    else:
        found = _cases({group: data[group]}, Saga, (), "")
    for case in found:
        key = (case.name, repr(case.wrong))
        if key not in seen:
            seen.add(key)
            yield case


def _named(message: str, case: _Case) -> bool:
    """Whether a refusal names the field: "characters[a1].aging.decrepitude:
    expected int, not str" for `characters[*].aging.decrepitude`."""
    where, colon, _ = message.partition(": ")
    if not colon:
        return False
    found = re.sub(r"\[[^\]]*\]", "[*]", where)
    # A list or dict of plain values names the entry ("raw_vis[Key]").
    return found in (case.name, f"{case.name}[*]")


def _failure(case: _Case, strict: bool) -> str | None:
    """Why the load didn't refuse `case` by its field, or None."""
    data = json.loads(_saved())
    holder: Any = data
    for key in case.path[:-1]:
        holder = holder[key]
    holder[case.path[-1]] = case.wrong
    try:
        storage.saga_from_data(data, strict=strict)
    except ValueError as refused:
        if _named(str(refused), case):
            return None
        return f"ValueError not naming the field: {refused}"
    except Exception as crash:  # noqa: BLE001  (the crash is what's tested)
        return f"{type(crash).__name__}: {crash}"
    return "taken in"


def _listed() -> list[str]:
    return RATCHET_FILE.read_text(encoding="utf-8-sig").split()


def test_the_ratchet_is_sorted_one_a_line():
    listed = _listed()
    assert listed == sorted(set(listed)), f"keep {RATCHET_FILE.name} sorted"


@pytest.mark.parametrize("group", _groups())
def test_a_wrong_kind_of_value_is_refused_by_its_field(group: str):
    failing: dict[str, str] = {}
    for case in _group_cases(group):
        for strict in (False, True):
            why = _failure(case, strict)
            if why is not None and case.name not in failing:
                failing[case.name] = f"{case.wrong!r} (strict={strict}): {why}"
    prefix = "" if group == "saga" else group
    listed = {
        name
        for name in _listed()
        if (name.split(".")[0].split("[")[0] == prefix)
        or (not prefix and "." not in name and "[" not in name)
    }
    new = sorted(set(failing) - listed)
    assert not new, "refused without naming the field, or not at all:\n" + "\n".join(
        f"{name}: {failing[name]}" for name in new
    )
    done = sorted(listed - set(failing))
    assert not done, f"refused by name now, take off {RATCHET_FILE.name}:\n" + (
        "\n".join(done)
    )


def test_the_sweep_catches_what_it_looks_for():
    case = _Case("characters[*].aging.decrepitude", ("x",), "three")
    assert _named("characters[a1].aging.decrepitude: expected int, not str", case)
    assert not _named("Leandro's Decrepitude isn't a whole number", case)
    assert not _named("characters[a1].aging: expected a record", case)
    entries = _Case("characters[*].raw_vis", ("x",), {"Key": "three"})
    assert _named("characters[a1].raw_vis[Key]: expected int, not str", entries)
    assert _wrong(int) == ["three", True]
    assert _wrong(dict[str, int]) == [{"Key": "three"}, {"Key": True}]
    assert _wrong(list[Literal["a"]]) == [[7]]
    assert "saga" in _groups() and "characters" in _groups()
    # Every group finds fields to try, so a group left empty would show.
    assert [group for group in _groups() if not any(_group_cases(group))] == []
