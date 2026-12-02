"""What the Stories chapter's list is narrowed to: the filters of its page
list (page_lists.REGION_STORIES: a story's kind and how it stands) and
the words typed in its search.

Pattern: Specification, as neighbour_filter's is: each story is an entry
with its facets, and one test (page_lists.matching) says whether it
passes, whichever bar chose the filters. What is chosen is kept for each
saga while the app runs, in the core (page_lists.chosen), so the list,
its title and the rows Edit and Delete act on always agree."""

from __future__ import annotations

from typing import Any

from . import page_lists as pls
from . import stories, viewing
from .commands import Choice
from .models import Neighbour, Saga
from .story_kinds import TOLD_STATE

#: The Stories chapter's page list.
PAGE = pls.REGION_STORIES


def every(saga: Saga) -> list[Neighbour]:
    """The saga's stories whoever is looking may read, as entered."""
    return [n for n in viewing.shown(saga.neighbours) if stories.is_story(n)]


def entries(saga: Saga) -> list[Choice]:
    """The stories as the page list's entries: each its name, its id as
    its value, its lead for the search (the storyguide's search only),
    and its kind and state as facets."""
    return [
        Choice(
            story.name,
            story.id,
            # Its lead is the storyguide's, as on its page.
            search=stories.lead(saga, story) if viewing.storyguide_reads(story) else "",
            facets=(
                (pls.KIND, stories.kind(story).name),
                (pls.STATE, stories.state(story)),
            ),
        )
        for story in every(saga)
    ]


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
