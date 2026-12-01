"""The page lists on the filter bar (Saga Content's Spells and Handouts, a
character's Spells, The Region's neighbours), each declared as a picker
is: what it lists and the filters it offers, a catalog's
(catalog_filters.CATALOGS) or its own. Both front-ends build
the page's bar from the declaration, and narrow its entries (Choices with
their facets) with commands.passes.

The filters chosen on a page list (never its typed search) are kept in
the app settings file, under "page_filters" and the page list's key, on
the computer running the front-end: never in the saga, so a Remote seat
keeps its own and sends nothing to the host. Read back, a value no longer
offered or of the wrong shape is any, so an old or damaged file still
opens.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from . import catalog, hosting, neighbours, settings
from . import spells as spl
from .catalog_filters import CATALOGS, KIND, Facet, Filter
from .commands import Choice, blank, filter_values, passes
from .models import Character, Saga, Spell

#: The settings file's key for every page list's chosen filters.
SETTING = "page_filters"

#: What a page list with no Show everything says when its search and
#: filters leave nothing.
NOTHING_MATCHES = "Nothing matches: clear the search or the filters."


@dataclass(frozen=True)
class PageList:
    """A list on a page with the filter bar over it: its key in the
    settings file, what it holds in the plural (its search prompt), and
    the catalog whose filters it offers, or its `own` filters when it
    lists no catalog (the Region's neighbours)."""

    key: str
    things: str
    catalog: str = ""
    own: tuple[Filter, ...] = ()

    @property
    def filters(self) -> tuple[Filter, ...]:
        """Its filters, in bar order: its own, else its catalog's."""
        return self.own or CATALOGS[self.catalog].filters


SAGA_CONTENT_SPELLS = PageList("saga_content_spells", "spells", "spells")
CHARACTER_SPELLS = PageList("character_spells", "spells", "spells")

#: The Region's and the Handouts' filters (the names their entries'
#: facets use; Kind as a record picker's).
TRIBUNAL, REGION, STORY = "Tribunal", "Region", "Story"

#: The Region's neighbours: whose lands, which region (a place inside no
#: other) and which kind, in New Neighbour's order.
REGION_NEIGHBOURS = PageList(
    "region_neighbours",
    "neighbours",
    own=(
        Facet(TRIBUNAL, alphabetical=True),
        Facet(REGION, alphabetical=True),
        Facet(KIND, tuple(k.name for k in neighbours.KINDS.values())),
    ),
)

#: The written Handouts, by the Story each belongs to.
HANDOUTS = PageList("handouts", "Handouts", own=(Facet(STORY, alphabetical=True),))

#: Every page list on the filter bar, by its key (Registry).
PAGE_LISTS: dict[str, PageList] = {
    page.key: page
    for page in (SAGA_CONTENT_SPELLS, CHARACTER_SPELLS, REGION_NEIGHBOURS, HANDOUTS)
}


def spell_entries(saga: Saga, spells: Sequence[Spell]) -> list[Choice]:
    """`spells` as a page list's entries, in their order: each its name,
    its position in `spells` as its value, its description for the search
    and the spells catalog's facets, as Add a spell gives them."""
    origins = {id(spell): origin for spell, origin in spl.pickable_spells(saga)}
    return [
        Choice(
            spell.name,
            index,
            search=spell.description,
            facets=spl.facets(spell, origins.get(id(spell), spell.source)),
        )
        for index, spell in enumerate(spells)
    ]


def left_out(saga: Saga, spells: Sequence[Spell]) -> list[str]:
    """Why the saga leaves each of `spells` out ("" for one in play):
    Show everything lists these too, each saying why."""
    return [spl.out_of_play(saga, spell) for spell in spells]


def listed(
    entries: Sequence[Choice], why: Sequence[str], everything: bool
) -> list[Choice]:
    """The `entries` a page list lists: those in play (no reason in `why`
    to leave them out), and with Show everything (`everything`) the rest
    too."""
    return [
        entry
        for entry, reason in zip(entries, why, strict=True)
        if everything or not reason
    ]


def known_spell_entries(saga: Saga, character: Character) -> list[Choice]:
    """`character`'s Known Spells as a page list's entries: each its
    position in spells_known as its value; a spell no longer found has
    its id and no facets, so it shows only while nothing is chosen."""
    spells = [catalog.find_spell(saga, k.spell_id) for k in character.spells_known]
    found = [s for s in spells if s is not None]
    entries = iter(spell_entries(saga, found))
    return [
        replace(next(entries), value=index)
        if spell is not None
        else Choice(known.spell_id, index)
        for index, (known, spell) in enumerate(
            zip(character.spells_known, spells, strict=True)
        )
    ]


def matching(
    page: PageList, entries: Sequence[Choice], words: str, chosen: dict[str, Any]
) -> list[Choice]:
    """The `entries` whose name or search words have every word of
    `words` (any case, any order) and that pass every filter `chosen`."""
    wanted = words.lower().split()
    return [
        entry
        for entry in entries
        if all(w in f"{entry.label} {entry.search}".lower() for w in wanted)
        and passes(entry, chosen, page.filters)
    ]


def _saved() -> dict[str, Any]:
    """Every page list's saved filters, by key ({} for none or a damaged
    entry, and in a copy hosted for a player, whose settings file is the
    storyguide's)."""
    if hosting.is_hosted_copy():
        return {}
    every = settings.load_settings().get(SETTING)
    return every if isinstance(every, dict) else {}


def kept(page: PageList, entries: Sequence[Choice]) -> dict[str, Any]:
    """The filters last chosen on `page`, read back from the settings file
    over its `entries`: each filter's blank where nothing was saved, or
    what was saved is no longer offered (a facet's value no entry has) or
    has the wrong shape."""
    saved = _saved().get(page.key)
    chosen = blank(page.filters)
    if not isinstance(saved, dict):
        return chosen
    for each in page.filters:
        if each.name not in saved:
            continue
        offered = (
            each.values(filter_values(entries, each.name))
            if isinstance(each, Facet)
            else []
        )
        chosen[each.name] = each.restore(saved[each.name], offered)
    return chosen


def keep(page: PageList, chosen: dict[str, Any]) -> None:
    """Save the filters chosen on `page` (those set: a blank is left out)
    in the settings file, keeping every other setting; nothing is written
    when they are as saved, so opening a page writes nothing. A copy
    hosted for a player keeps nothing, and a file that can't be written
    (held by another program) leaves them unkept: they are conveniences."""
    if hosting.is_hosted_copy():
        return
    every = _saved()
    wanted = {
        each.name: list(value) if isinstance(value, tuple) else value
        for each in page.filters
        if (value := chosen.get(each.name, each.blank)) != each.blank
    }
    if every.get(page.key, {}) == wanted:
        return
    try:
        settings.update_settings(**{SETTING: every | {page.key: wanted}})
    except OSError:
        pass
