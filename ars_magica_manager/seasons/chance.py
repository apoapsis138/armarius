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


#: How many faces a source has given out that a person entered, and that
#: the app rolled under Every die entered.
Counts = tuple[int, int]


def counted(rng: random.Random) -> Counts:
    """The faces `rng` has given out so far, entered and rolled by the app
    under Every die entered ((0, 0) for a source that only rolls)."""
    return int(getattr(rng, "entered", 0)), int(getattr(rng, "app_rolled", 0))


def marked_since(said: str, rng: random.Random, before: Counts) -> str:
    """A dice line, ending with who entered its dice when `rng` gave out
    entered faces since it counted `before`, and with the app's mark when,
    under Every die entered, it rolled some."""
    entered, app = counted(rng)
    return entered_dice.marked(said, entered > before[0], by_app=app > before[1])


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
