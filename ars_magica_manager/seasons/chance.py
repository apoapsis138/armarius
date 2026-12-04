"""The season's source of chance, for the rules played as a season is
applied that are handed none (a lab botch's Warping and its Twilight),
and the marks its entered dice leave.

finish_season plays the season with one source (`playing`); a rule deep
in it takes that source (`source`), or a fresh one outside a season. A
source whose dice a person entered (season_dice) counts them, and under
Every die entered the app's too (`counted`), so the line they reach ends
with who entered them, or that the app rolled them (`marked_since`).
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Protocol, runtime_checkable

from .. import entered_dice

_SEASON: ContextVar[random.Random | None] = ContextVar("season_chance", default=None)


@contextmanager
def playing(rng: random.Random) -> Iterator[None]:
    """While the season is applied, `source()` is `rng`."""
    token = _SEASON.set(rng)
    try:
        yield
    finally:
        _SEASON.reset(token)


def source() -> random.Random:
    """The season's source of chance, or a fresh one outside a season."""
    found = _SEASON.get()
    return found if found is not None else random.Random()


@runtime_checkable
class Counting(Protocol):
    """A season's source whose dice a person may enter (season_dice): the
    roll its next dice are for, and how many faces it has given out that
    a person entered, and that the app rolled under Every die entered."""

    label: str
    entered_count: int
    app_rolled: int

    def rolling(self, label: str) -> None: ...


#: How many faces a source has given out that a person entered, and that
#: the app rolled under Every die entered.
Counts = tuple[int, int]


def counted(rng: random.Random) -> Counts:
    """The faces `rng` has given out so far, entered and rolled by the app
    under Every die entered ((0, 0) for a source that only rolls)."""
    if isinstance(rng, Counting):
        return rng.entered_count, rng.app_rolled
    return 0, 0


def marked_since(said: str, rng: random.Random, before: Counts) -> str:
    """A dice line, ending with who entered its dice when `rng` gave out
    entered faces since it counted `before`, and with the app's mark when,
    under Every die entered, it rolled some."""
    entered, app = counted(rng)
    return entered_dice.marked(said, entered > before[0], by_app=app > before[1])


@runtime_checkable
class Passing(Protocol):
    """A season's source that can set aside dice a copy threw but the real
    play doesn't (season_dice)."""

    def passing_over(self, dice: int) -> bool: ...


def pass_over(rng: random.Random, dice: int) -> bool:
    """Set aside the next `dice` dice of the roll under way, whose faces
    were asked for but which no roll now throws; whether any were typed
    (False for a source that only rolls)."""
    return isinstance(rng, Passing) and rng.passing_over(dice)


@contextmanager
def rolling(rng: random.Random, label: str) -> Iterator[None]:
    """The dice a season's source (one that keeps its roll's `label`, as
    season_dice's does) gives out meanwhile are for `label` ("Tiberius's
    aging roll"); then whatever they were for before again. Any other
    source is left alone: a form's entered dice keep the form's name."""
    if not isinstance(rng, Counting):
        yield
        return
    before = rng.label
    rng.rolling(label)
    try:
        yield
    finally:
        rng.rolling(before)
