"""What the Stories chapter's list is narrowed to: the filters of its page
list (page_lists.REGION_STORIES: a story's kind, how it stands, the
regions where what it Involves lies, and each record it Involves) and
the words typed in its search.

Pattern: Specification, as neighbour_filter's is: each story is an entry
with its facets, and one test (page_lists.matching) says whether it
passes, whichever bar chose the filters. What is chosen is kept for each
saga while the app runs, in the core (page_lists.chosen), so the list,
its title and its cards always agree."""

from __future__ import annotations

from typing import Any

from . import page_lists as pls
from . import places, stories, viewing
from .commands import Choice
from .models import Character, Laboratory, Neighbour, Saga
from .story_kinds import TOLD_STATE

#: The Stories chapter's page list.
PAGE = pls.REGION_STORIES


def every(saga: Saga) -> list[Neighbour]:
    """The saga's stories whoever is looking may read, as entered."""
    return [n for n in viewing.shown(saga.neighbours) if stories.is_story(n)]


def _through(saga: Saga, record: Any) -> list[object]:
    """What `record` lies in, as places.lies_in walks it: those places,
    and the covenant a character, or a laboratory placed nowhere, lies
    in through (none when it has no covenant, as then it lies nowhere)."""
    found: list[object] = list(places.lies_in(saga, record))
    if isinstance(record, Character) or (
        isinstance(record, Laboratory) and places.place(saga, record.place_id) is None
    ):
        covenant = saga.covenant(record.covenant_id)
        if covenant is not None:
            found.append(covenant)
    return found


def _regions(saga: Saga, records: list[Any]) -> list[Neighbour]:
    """The regions `records` lie in, each once: the place inside no other
    that each lies in (places.lies_in), a region given being its own.
    Only where whoever is looking may read the whole way there, so a
    player never learns where a record lies from a place or covenant they
    don't know of."""
    found: dict[str, Neighbour] = {}
    for record in records:
        through = _through(saga, record)
        if len(viewing.shown(through)) < len(through):
            continue
        found |= {p.id: p for p in places.lies_in(saga, record) if not p.place_id}
    return list(found.values())


def entries(saga: Saga) -> list[Choice]:
    """The stories as the page list's entries: each its name, its id as
    its value, its lead for the search (the storyguide's search only),
    and as facets its kind, its state, each record it Involves that
    whoever is looking may read, and each region those records lie in.
    A record or region is chosen by id and shown by name, told apart by
    a number from another of that name the filter offers too: regions in
    the order entered, as on the Neighbours bar."""
    held = []
    for story in every(saga):
        records = viewing.shown(stories.involved(saga, story))
        held.append((story, records, _regions(saga, records)))
    involved = pls.told_apart(
        (r.id, r.name, "") for _s, records, _p in held for r in records
    )
    offered = {p.id for _s, _r, lies in held for p in lies}
    regions = pls.told_apart(
        (p.id, p.name, "") for p in places.all_places(saga) if p.id in offered
    )
    found: list[Choice] = []
    for story, records, lies in held:
        facets = [
            (pls.KIND, stories.kind(story).name),
            (pls.STATE, stories.state(story)),
        ]
        labels = []
        for region in lies:
            facets.append((pls.REGION, region.id))
            labels.append((pls.REGION, region.id, regions[region.id]))
        for record in records:
            facets.append((pls.INVOLVES, record.id))
            labels.append((pls.INVOLVES, record.id, involved[record.id]))
        found.append(
            Choice(
                story.name,
                story.id,
                # Its lead is the storyguide's, as on its page.
                search=stories.lead(saga, story)
                if viewing.storyguide_reads(story)
                else "",
                facets=tuple(facets),
                facet_labels=tuple(labels),
            )
        )
    return found


def choose(saga: Saga, chosen: dict[str, Any], typed: str = "") -> None:
    """Narrow the saga's Stories to the filters `chosen` and the words
    `typed`, as the bar does whenever either changes."""
    pls.choose(PAGE, saga.id, chosen, typed)


def active(saga: Saga) -> bool:
    """Whether a filter is set or a search typed."""
    return pls.let_through(PAGE, saga.id, lambda: entries(saga)) is not None


def asks_for_told(saga: Saga) -> bool:
    """Whether the State filter asks for the told stories, which the list
    leaves out otherwise."""
    wanted, _typed = pls.chosen(PAGE, saga.id, lambda: entries(saga))
    return wanted.get(pls.STATE) == TOLD_STATE


def pool(saga: Saga) -> list[Neighbour]:
    """The stories the list chooses among, as entered: every one read,
    less the told ones unless the State filter asks for them."""
    held = every(saga)
    if asks_for_told(saga):
        return held
    return [n for n in held if not stories.is_told(n)]


def shown(saga: Saga) -> list[Neighbour]:
    """The stories the saga's filters and search let through, as
    entered: the told ones only when the State filter asks for them."""
    found = pls.let_through(PAGE, saga.id, lambda: entries(saga))
    held = pool(saga)
    if found is None:
        return held
    let_through = {e.value for e in found}
    return [n for n in held if n.id in let_through]
