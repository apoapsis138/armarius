"""What the Region's lists of neighbours are narrowed to: the filters of
its page list (page_lists.REGION_NEIGHBOURS: a Tribunal's lands, a region,
a place that sits inside no other such as the Black Forest, and a kind)
and the words typed in its search.

Pattern: Specification, as the page lists' are (page_lists.matching):
each neighbour is an entry with its facets, and one test says whether it
passes, however the bar chose the filters. What is chosen is
kept for each saga while the app runs, in the core (page_lists.chosen),
so the lists, their titles and the rows Edit and Delete act on always
agree; it starts on the filters kept from the last launch."""

from __future__ import annotations

from typing import Any

from . import neighbours, places, viewing
from . import page_lists as pls
from .commands import Choice
from .filter_state import facet_words
from .models import Neighbour, Saga

#: The Region's page list.
PAGE = pls.REGION_NEIGHBOURS


def regions(saga: Saga) -> list[Neighbour]:
    """The places a neighbour can be found in, at any depth: each place
    that sits inside no other and holds a neighbour (not a story, which
    no card here shows), as whoever is looking may learn it
    (places.regions)."""
    return places.regions(saga, viewing.shown(neighbours.listed(saga.neighbours)))


def entries(saga: Saga) -> list[Choice]:
    """The neighbours shown as the page list's entries, as entered: each
    its name, its id as its value, its kind's name for the search, and as
    facets the Tribunal whose lands it lies in, the region it is in (or
    is) and its kind. A Tribunal and a region are chosen by id and shown
    by name, told apart by a number from another of that name the filter
    offers too."""
    found_regions = regions(saga)
    ids = {r.id for r in found_regions}
    # Where each lies, and whose lands, as whoever is looking may learn it.
    shown = [
        (n, lies, places.lands_in(saga, lies))
        for n in viewing.shown(neighbours.listed(saga.neighbours))
        for lies in [places.lies_in_shown(saga, n)]
    ]
    offered = {lands.id for _n, _l, lands in shown if lands is not None}
    tribunals = pls.told_apart(
        (t.id, t.name, "") for t in saga.tribunals if t.id in offered
    )
    named = pls.told_apart((r.id, r.name, "") for r in found_regions)
    found: list[Choice] = []
    for neighbour, lies, lands in shown:
        kind = neighbours.kind_of(neighbour).name
        facets = [(pls.KIND, kind)]
        labels = []
        if lands is not None:
            facets.append((pls.TRIBUNAL, lands.id))
            labels.append((pls.TRIBUNAL, lands.id, tribunals.get(lands.id, lands.name)))
        for place in lies:
            if place.id in ids:
                facets.append((pls.REGION, place.id))
                labels.append((pls.REGION, place.id, named[place.id]))
        found.append(
            Choice(
                neighbour.name,
                neighbour.id,
                search=kind,
                facets=tuple(facets),
                facet_labels=tuple(labels),
            )
        )
    return found


def _chosen(saga: Saga) -> tuple[dict[str, Any], str]:
    return pls.chosen(PAGE, saga.id, lambda: entries(saga))


def current(saga: Saga) -> dict[str, Any]:
    """The filters the saga's lists are narrowed by, by name; a value no
    neighbour has now (a region since deleted) narrows nothing."""
    return pls.offered(PAGE, entries(saga), _chosen(saga)[0])


def words(saga: Saga) -> str:
    """The words typed in the Region's search."""
    return _chosen(saga)[1]


def choose(saga: Saga, chosen: dict[str, Any], typed: str = "") -> None:
    """Narrow the saga's lists to the filters `chosen` and the words
    `typed`, as the Region's bar does whenever either changes."""
    pls.choose(PAGE, saga.id, chosen, typed)


def nothing_matches(saga: Saga) -> str:
    """What a list of the Region's says when the search and filters let
    none of it through, naming the filters only where one is chosen."""
    return pls.nothing_matches_in(PAGE, saga.id, lambda: entries(saga))


def active(saga: Saga) -> bool:
    """Whether a filter is set or a search typed."""
    if not pls.narrows(PAGE, *_chosen(saga)):
        # Nothing chosen: the entries (a walk of every place) aren't built.
        return False
    return pls.narrows(PAGE, current(saga), words(saga))


def describe(saga: Saga) -> str:
    """ "Lord, in The Black Forest, in the lands of Rhine, matching "mill""
    ("" when nothing narrows the lists). The entries (a walk of every
    place) are built once, and only once something is chosen."""
    chosen, typed = _chosen(saga)
    if not pls.narrows(PAGE, chosen, typed):
        return ""
    found = entries(saga)
    wanted = pls.offered(PAGE, found, chosen)
    if not pls.narrows(PAGE, wanted, typed):
        return ""

    def named(name: str) -> str:
        value = str(wanted[name])
        return facet_words(found, name).get(value, value)

    parts = []
    if wanted.get(pls.KIND):
        parts.append(wanted[pls.KIND])
    if wanted.get(pls.REGION):
        parts.append(f"in {named(pls.REGION)}")
    if wanted.get(pls.TRIBUNAL):
        parts.append(f"in the lands of {named(pls.TRIBUNAL)}")
    if words(saga).strip():
        parts.append(f'matching "{words(saga).strip()}"')
    return ", ".join(parts)


def shown(saga: Saga, group_key: str) -> list[Neighbour]:
    """The group's neighbours the saga's filters and search let through,
    as entered."""
    members = neighbours.members(saga, group_key)
    found = pls.let_through(PAGE, saga.id, lambda: entries(saga))
    if found is None:
        return members
    let_through = {e.value for e in found}
    return [n for n in members if n.id in let_through]
