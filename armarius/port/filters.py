"""What narrows a long list: words typed, and a choice for each facet its
entries share.

Pattern: Specification. A `Narrowing` says whether it lets an entry through,
and the facets are read off the entries themselves, so any section whose
entries have `facets` can be narrowed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import cast

from ..records import ARTS
from .sheet import Entry, SectionView


@dataclass(frozen=True, slots=True, kw_only=True)
class Narrowing:
    """What a reader has asked a list for."""

    words: str = ""
    #: The value wanted of each facet, by its name; one left out may be any.
    chosen: Mapping[str, str] = field(default_factory=dict[str, str])
    #: Whether the entries a list leaves out at first are wanted too.
    show_all: bool = False

    def filtered(self) -> bool:
        """Whether anything but the words narrows the list."""
        return bool(self.chosen)

    def lets_through(self, entry: Entry) -> bool:
        """Whether `entry` has every word typed (in its columns or search
        text), in any order, and all that is chosen. What says nothing of a
        facet passes only while it may be any."""
        said = " ".join((*entry.cells, entry.search_text)).lower()
        facets = {(fact.label, fact.value) for fact in entry.facets}
        return (
            (self.show_all or not entry.is_beyond)
            and all(word in said for word in self.words.lower().split())
            and facets.issuperset(self.chosen.items())
        )


def offered(section: SectionView) -> dict[str, tuple[str, ...]]:
    """Each facet the entries have, with its values: Arts and tiers in the
    book's order, anything else by name. A facet of one value would narrow
    nothing, so it is offered only where the section asks for it."""
    if not section.entries:
        return {}
    always = {each.facet: each.values for each in section.filters}
    found = {facet: set(values) for facet, values in always.items()}
    for entry in section.entries:
        for fact in entry.facets:
            found.setdefault(fact.label, set()).add(fact.value)
    ordered = [*(art.capitalize() for art in ARTS), "Minor", "Major", "Free"]
    ordered += ["Ritual", "Formulaic"]

    def place(value: str) -> tuple[int, str]:
        return (ordered.index(value) if value in ordered else len(ordered), value)

    return {
        name: tuple(sorted(values, key=place))
        for name, values in found.items()
        if len(values) > 1 or name in always
    }


def count(shown: int, total: int) -> str:
    return f"{shown:,} of {total:,}"


def nothing_matches(asked: Narrowing) -> str:
    """What a list says once `asked` leaves nothing in it."""
    return f"Nothing matches{': clear the filters' if asked.filtered() else ''}."


def as_saved(asked: Narrowing, hidden: Mapping[str, object]) -> dict[str, object]:
    """The filters of `asked` to keep for the next time: never the words, and
    with what was kept for a facet `hidden` since."""
    return {**hidden, **asked.chosen}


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
        if kept.get(name) == value
    }
    return Narrowing(chosen=chosen)
