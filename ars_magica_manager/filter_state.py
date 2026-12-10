"""What a list's filters want and which entries pass them, for every
picker (commands.Choose) and page list (page_lists) alike.

An entry (commands.Choice) has a value for each filter it can be narrowed
by, its facets; a filter (catalog_filters.Facet, LevelRange or Tick)
offers the values the entries have, and wants one, or its blank (any).
Here are the values each filter offers and their words, what a list's
filters want as it opens (blank, read back with restored, the values only
Show everything offers kept Waiting), what a picker remembers while the
app is open (PickerMemory, remembered) and which entries pass (passes).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .catalog_filters import Facet, Filter, Option

if TYPE_CHECKING:
    from .commands import Choice


def facet(choice: Choice, name: str) -> str:
    """`choice`'s value for the filter `name` ("" for none)."""
    return next(iter(facet_values(choice, name)), "")


def facet_values(choice: Choice, name: str) -> list[str]:
    """Every value `choice` has for the filter `name`, `facet`'s first: an
    entry printed under two categories, or in two books, has both."""
    return [value for key, value in choice.facets if key == name and value]


def filter_values(choices: Sequence[Choice], name: str) -> list[str]:
    """The values the filter `name` offers: each one some entry has, in
    the order the entries first have them."""
    return list(dict.fromkeys(v for c in choices for v in facet_values(c, name)))


def facet_words(choices: Sequence[Choice], name: str) -> dict[str, str]:
    """The words the filter `name` shows for each of its values that is an
    id (Choice.facet_labels), by value; a value missing is its own words."""
    return {
        value: words
        for choice in choices
        for key, value, words in choice.facet_labels
        if key == name
    }


def facet_options(each: Facet, choices: Sequence[Choice]) -> list[Option]:
    """What the facet `each` offers over `choices`, in its order: what a
    filter bar draws, the words shown and the value chosen."""
    words = facet_words(choices, each.name)
    return [
        Option(words.get(value, value), value)
        for value in each.values(filter_values(choices, each.name), words)
    ]


def blank(filters: Sequence[Filter]) -> dict[str, Any]:
    """Each of `filters` with nothing chosen, by name."""
    return {f.name: f.blank for f in filters}


def restored(
    filters: Sequence[Filter],
    saved: object,
    entries: Sequence[Choice],
    others: Sequence[Choice] = (),
) -> dict[str, Any]:
    """What each of `filters` wants, read back from `saved` (what was
    chosen, by filter name) over `entries` and Show everything's `others`
    together: its blank where nothing was kept, or what was kept is no
    longer offered (a facet's value no entry has) or has the wrong shape.
    A record's name, as saved before facets kept ids, still finds the one
    record of that name (Facet.restore)."""
    chosen = blank(filters)
    if not isinstance(saved, dict):
        return chosen
    every = [*entries, *others]
    for each in filters:
        if each.name not in saved:
            continue
        was = saved[each.name]
        chosen[each.name] = (
            each.restore(was, facet_options(each, every))
            if isinstance(each, Facet)
            else each.restore(was)
        )
    return chosen


def waiting(
    filters: Sequence[Filter], chosen: dict[str, Any], entries: Sequence[Choice]
) -> dict[str, Any]:
    """The facets' values in `chosen` (restored) that none of `entries`
    (those listed) has, by filter name: only Show everything's entries
    offer them. A picker opens with each at any, keeps it remembered, and
    chooses it once Show everything is ticked, unless something else was
    chosen for it first."""
    return {
        each.name: chosen[each.name]
        for each in filters
        if isinstance(each, Facet)
        and chosen.get(each.name) is not None
        and chosen[each.name] not in filter_values(entries, each.name)
    }


@dataclass
class Waiting:
    """The values a list's filters keep for Show everything, by filter
    name: values only Show everything's entries offer (waiting), which the
    list opens without and goes on remembering. Ticking Show everything
    chooses them; clearing it puts each value chosen that only its entries
    offer back to waiting. Choosing another value for a filter, or Clear
    filters, lets its waiting value go. Every picker and page list keeps
    this one account."""

    filters: Sequence[Filter]
    values: dict[str, Any] = field(default_factory=dict)

    def open(self, chosen: dict[str, Any], listed: Sequence[Choice]) -> dict[str, Any]:
        """`chosen` (read back over every entry) as the list opens on
        `listed`: each value only Show everything offers at any, and
        waiting."""
        self.values = waiting(self.filters, chosen, listed)
        return chosen | dict.fromkeys(self.values)

    def kept(self, chosen: dict[str, Any], shown: Collection[str]) -> set[str]:
        """The filters now want `chosen`: each waiting value whose filter
        has something else chosen is forgotten. The filters of those
        `shown` (by name) whose value is kept as chosen now: not one still
        waiting, which keeps what it had."""
        self.values = {n: v for n, v in self.values.items() if chosen.get(n) is None}
        return set(shown) - set(self.values)

    def show_everything(
        self, on: bool, chosen: dict[str, Any], listed: Sequence[Choice]
    ) -> dict[str, Any]:
        """Show everything ticked (`on`) or cleared, the filters wanting
        `chosen` just before and `listed` the entries listed now. Ticked:
        the waiting values, to choose, none left waiting. Cleared: each
        value chosen that `listed` doesn't offer waits again; nothing to
        choose."""
        if on:
            wanted, self.values = self.values, {}
            return wanted
        self.values = {**self.values, **waiting(self.filters, chosen, listed)}
        return {}

    def let_go(self) -> set[str]:
        """Forget every waiting value (Clear filters): the filters that
        had one, by name."""
        names, self.values = set(self.values), {}
        return names


#: The filters each picker had last, while the app is open: what was
#: chosen, by filter name, under the picker's declared id
#: (Choose.picker). The desktop's app object holds it (a seat its own,
#: never sent to the host), and nothing of it is saved; the typed
#: search is never kept.
PickerMemory = dict[str, dict[str, Any]]


def remembered(
    kept: object, chosen: dict[str, Any], shown: Collection[str]
) -> dict[str, Any]:
    """What a picker remembers of its filters once they change: each
    filter on show (`shown`, by name) what it wants now (`chosen`), and
    one left off the row (one value or none) what was `kept` for it, so
    a narrower picker of the same id forgets nothing it couldn't show."""
    before = kept if isinstance(kept, dict) else {}
    return {**before, **{n: v for n, v in chosen.items() if n in shown}}


def passes(
    choice: Choice, chosen: dict[str, Any], filters: Sequence[Filter] = ()
) -> bool:
    """Whether `choice` passes every filter's wanted value in `chosen`
    (filter name -> what is wanted; a filter's blank: any). Each filter is
    a test an entry passes or not, its kind (`filters`, by name; a facet
    by default) saying how, and the list shows those passing them all
    (Specification). An entry with two values for a filter passes it by
    either; an action entry (Choice.action) passes every one."""
    if choice.action:
        return True
    kinds = {f.name: f for f in filters}
    return all(
        any(
            kinds.get(name, Facet(name)).passes(value, wanted)
            for value in facet_values(choice, name) or [""]
        )
        for name, wanted in chosen.items()
    )
