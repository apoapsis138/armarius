"""Checks for values read from a saved record: a whole number, one of a
few words, a piece of text. Each raises ValueError naming the record, so a
bad save is reported when it is loaded rather than when a sheet shows it.

The models' `from_dict`s share them for the bounds and kinds the shape
check (shapes.py) can't see, such as a count's least value, so no record
keeps a private copy. They refuse; shapes.whole, for a loose number with
a fallback, does not."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any


def whole(value: Any, what: str, least: int | None = 0) -> int:
    """`value` as a whole number of at least `least` (None: any)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} should be a whole number, not {value!r}.")
    if least is not None and value < least:
        raise ValueError(f"{what} should be at least {least}, not {value}.")
    return value


def one_of[T: str](value: Any, allowed: Collection[T], what: str) -> T:
    """`value` as one of the words `allowed` (a closed set's tuple)."""
    found = next((word for word in allowed if word == str(value)), None)
    if found is None:
        raise ValueError(f"{what}: {value!r} is not one of {', '.join(allowed)}.")
    return found


def text(value: Any, what: str) -> str:
    """`value` as text ("" for none)."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{what} should be text, not {value!r}.")
    return value
