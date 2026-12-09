"""What the Bestiary's cards are narrowed to: the filters of its page list
(page_lists.BESTIARY: a creature's realm, the Form of its Might and the
region it is found in) and the words typed in its search, and how its
cards are grouped (by realm, under the book's headings, or not at all).

Pattern: Specification, as every page list's (page_lists.matching): each
creature is an entry with its facets, and one test says whether it
passes. The desktop's bar narrows the entries itself, as Saga Content's
Spells do: the Bestiary has no Edit or Delete acting on the cards shown.
The one rule between two filters, Form gone while Realm is Mundane, is a
plain function (rule), not a general feature of the bar."""

from __future__ import annotations

from typing import Any, Protocol

from . import bestiary_book, creatures, places
from . import page_lists as pls
from .catalog_filters import FORM
from .commands import Choice
from .creatures import MUNDANE
from .models import Creature, Saga

#: The Bestiary's page list and the names of its filters.
PAGE = pls.BESTIARY
REALM, REGION = pls.REALM, pls.REGION

#: Group by, kept beside the filters: the cards under the book's realm
#: headings, or one grid.
GROUP_BY, BY_REALM, BY_NONE = pls.GROUP_BY, "realm", "none"


def entries(saga: Saga) -> list[Choice]:
    """The creatures whoever is looking may read (creatures.listed) as
    the page list's entries, A-Z: each its name, its id as its value, its
    "many" words and source for the search, and as facets its realm
    (Mundane for none), its Might's Form where it has one, and the region
    it is found in as the viewer may learn it (places.lies_in_shown),
    chosen by id and shown by name, told apart from another of that name
    as the Region's are."""
    listed = creatures.listed(saga)
    found_regions = places.regions(saga, listed)
    named = pls.told_apart((r.id, r.name, "") for r in found_regions)
    found: list[Choice] = []
    for creature in listed:
        facets = [(REALM, creature.realm or MUNDANE)]
        if creature.might_form:
            facets.append((FORM, creature.might_form))
        labels = []
        for place in places.lies_in_shown(saga, creature):
            if place.id in named:
                facets.append((REGION, place.id))
                labels.append((REGION, place.id, named[place.id]))
        found.append(
            Choice(
                creature.name,
                creature.id,
                search=f"{creature.how_many} {creature.source}",
                facets=tuple(facets),
                facet_labels=tuple(labels),
            )
        )
    return found


def heading(creature: Creature) -> str:
    """The book's Bestiary heading a creature's card goes under
    (bestiary_book.GROUPS, the DE's order, pp. 428-488): its realm's, or
    Mundane Beasts for one with none."""
    return creature.realm or bestiary_book.MUNDANE_BEASTS


def group_by() -> str:
    """How the cards are grouped, as last kept: BY_REALM unless BY_NONE
    was."""
    return pls.view(PAGE, GROUP_BY, (BY_REALM, BY_NONE))


def choose_group_by(chosen: str) -> None:
    """Keep `chosen` (BY_REALM or BY_NONE) for next time, the filters as
    they are."""
    pls.keep_view(PAGE, GROUP_BY, chosen)


class _Bar(Protocol):
    def wanted(self) -> dict[str, Any]: ...

    def withhold(self, name: str, held: bool) -> None: ...


def form_withheld(wanted: dict[str, Any]) -> bool:
    """Whether the Form filter is off the bar for what is `wanted`: while
    Realm is Mundane, since a mundane beast has no Might and so no Form
    (ArM5 DE p. 426)."""
    return wanted.get(REALM) == MUNDANE


def rule(bar: _Bar) -> None:
    """The Bestiary bar's own rule, run whenever a filter changes: Form
    hidden, and back to any, while Realm is Mundane; shown again at any
    once it isn't."""
    bar.withhold(FORM, form_withheld(bar.wanted()))
