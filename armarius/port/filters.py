"""What narrows a long list: words typed, a choice for each facet its entries
share, and a run of levels.

Pattern: Specification. A `Narrowing` says whether it lets an entry through,
and the facets are read off the entries themselves, so any section whose
entries have `facets` can be narrowed.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import cast

from ..records import ARTS
from .sheet import Entry

#: The facet chosen by a run of figures, not one value.
LEVEL = "Level"
#: The levels the run may start and end at, and the step between them.
LOWEST_LEVEL, HIGHEST_LEVEL, LEVEL_STEP = 0, 100, 5
REVERSED = "The lowest level is above the highest."

#: The lowest and highest level wanted, either end open.
type Levels = tuple[int | None, int | None]
ANY_LEVEL: Levels = (None, None)


@dataclass(frozen=True, slots=True, kw_only=True)
class Narrowing:
    """What a reader has asked a list for."""

    words: str = ""
    #: The value wanted of each facet, by its name; one left out may be any.
    chosen: Mapping[str, str] = field(default_factory=dict[str, str])
    levels: Levels = ANY_LEVEL
    #: Whether the entries a list leaves out at first are wanted too.
    show_all: bool = False

    def filtered(self) -> bool:
        """Whether anything but the words narrows the list."""
        return bool(self.chosen) or self.levels != ANY_LEVEL

    def problem(self) -> str:
        """What is wrong with what is asked for, if anything."""
        low, high = self.levels
        backwards = low is not None and high is not None and low > high
        return REVERSED if backwards else ""

    def lets_through(self, entry: Entry) -> bool:
        """Whether `entry` has every word typed, in any order, and all that is
        chosen. What says nothing of a facet passes only while it may be any."""
        said = " ".join(entry.cells).lower()
        facets = {(fact.label, fact.value) for fact in entry.facets}
        level = next((value for name, value in facets if name == LEVEL), "")
        return (
            (self.show_all or not entry.is_beyond)
            and all(word in said for word in self.words.lower().split())
            and facets.issuperset(self.chosen.items())
            and self._in_levels(level)
        )

    def _in_levels(self, level: str) -> bool:
        if self.levels == ANY_LEVEL:
            return True
        if self.problem() or not level.isdigit():
            return False
        low, high = self.levels
        return (low is None or low <= int(level)) and (
            high is None or int(level) <= high
        )


def offered(entries: Iterable[Entry]) -> dict[str, tuple[str, ...]]:
    """Each facet the `entries` have, with its values: Arts and tiers in the
    book's order, anything else by name. A facet of one value would narrow nothing."""
    found: dict[str, set[str]] = {}
    for entry in entries:
        for fact in entry.facets:
            found.setdefault(fact.label, set()).add(fact.value)
    ordered = [
        *(art.capitalize() for art in ARTS),
        "Minor",
        "Major",
        "Free",
        "Ritual",
        "Formulaic",
    ]

    def place(value: str) -> tuple[int, str]:
        return (ordered.index(value) if value in ordered else len(ordered), value)

    return {
        name: tuple(sorted(values, key=place))
        for name, values in found.items()
        if len(values) > 1
    }


def count(shown: int, total: int) -> str:
    return f"{shown:,} of {total:,}"


def nothing_matches(asked: Narrowing) -> str:
    """What a list says once `asked` leaves nothing in it."""
    return f"Nothing matches{': clear the filters' if asked.filtered() else ''}."


def as_saved(asked: Narrowing, hidden: Mapping[str, object]) -> dict[str, object]:
    """The filters of `asked` to keep for the next time: never the words, and
    with what was kept for a facet `hidden` since."""
    levels = {} if asked.levels == ANY_LEVEL else {LEVEL: list(asked.levels)}
    return {**hidden, **asked.chosen, **levels}


def from_saved(saved: object, facets: Mapping[str, Sequence[str]]) -> Narrowing:
    """The filters kept, over the `facets` offered now: a value offered no
    longer, or one that was never a filter, may be any."""
    if not isinstance(saved, dict):
        return Narrowing()
    kept = cast(Mapping[object, object], saved)
    chosen = {
        name: value
        for name, values in facets.items()
        for value in values
        if name != LEVEL and kept.get(name) == value
    }
    return Narrowing(chosen=chosen, levels=_levels(kept.get(LEVEL)))


def _levels(saved: object) -> Levels:
    match saved:
        case [None | int() as low, None | int() as high] if not (
            isinstance(low, bool) or isinstance(high, bool)
        ):
            return _within(low), _within(high)
        case _:
            return ANY_LEVEL


def _within(level: int | None) -> int | None:
    return None if level is None else max(LOWEST_LEVEL, min(HIGHEST_LEVEL, level))
