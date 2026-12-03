"""The season's source of chance, for the rules played as a season is
applied that are handed none (a lab botch's Warping and its Twilight),
and the marks its entered dice leave.

finish_season plays the season with one source (`playing`); a rule deep
in it takes that source (`source`), or a fresh one outside a season. A
source whose dice a person entered (season_dice) counts them (`entered`),
so the line they reach ends with who entered them (`marked_since`).
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from .. import entered_dice
from ..rules import dice as dice_rules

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


def entered(rng: random.Random) -> int:
    """How many faces a person entered `rng` has given out so far (0 for a
    source that only rolls)."""
    return int(getattr(rng, "entered", 0))


def marked_since(said: str, rng: random.Random, before: int) -> str:
    """A dice line, ending with who entered its dice when `rng` gave out
    entered faces since it counted `before`."""
    return entered_dice.marked(said, entered(rng) > before)


@contextmanager
def rolling(rng: random.Random, label: str) -> Iterator[None]:
    """The dice a season's source (one that keeps its roll's `label`, as
    season_dice's does) gives out meanwhile are for `label` ("Tiberius's
    aging roll"); then whatever they were for before again. Any other
    source is left alone: a form's entered dice keep the form's name."""
    before = getattr(rng, "label", None)
    if before is None:
        yield
        return
    dice_rules.rolling(rng, label)
    try:
        yield
    finally:
        dice_rules.rolling(rng, before)
