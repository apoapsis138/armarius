"""The Region's Neighbours bar offers a region only where whoever is
looking may read the whole way there, and never one that holds only a
story."""

from __future__ import annotations

from ars_magica_manager import neighbour_filter, places, viewing
from ars_magica_manager.commands import Choice
from ars_magica_manager.filter_state import facet_values, facet_words
from ars_magica_manager.models import Neighbour, Saga, Tribunal
from ars_magica_manager.page_lists import REGION, TRIBUNAL


def _saga() -> Saga:
    # The forest is known, the glade in it isn't; the lord at the glade is.
    # The hermit's hut in the forest is known, as is the moor's shepherd.
    # The coast is unknown, its fisher known.
    saga = Saga(id="s", name="S")
    saga.neighbours += [
        Neighbour(id="forest", name="The Black Forest", kind="place"),
        Neighbour(id="glade", name="A Glade", kind="place", place_id="forest"),
        Neighbour(id="lord", name="Lord Ulrich", kind="lord", place_id="glade"),
        Neighbour(id="hut", name="A Hut", kind="place", place_id="forest"),
        Neighbour(id="hermit", name="The Hermit", kind="faction", place_id="hut"),
        Neighbour(id="moor", name="The Moor", kind="place"),
        Neighbour(id="shepherd", name="A Shepherd", kind="faction", place_id="moor"),
        Neighbour(id="coast", name="The Coast", kind="place"),
        Neighbour(id="fisher", name="A Fisher", kind="faction", place_id="coast"),
    ]
    for hidden in ("glade", "coast"):
        record = saga.neighbour(hidden)
        assert record is not None
        record.known = False
    return saga


def _players_entries(saga: Saga) -> list[Choice]:
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        return neighbour_filter.entries(saga)


def test_a_player_is_offered_no_region_through_a_place_they_dont_know() -> None:
    saga = _saga()
    found = _players_entries(saga)
    assert facet_words(found, REGION) == {
        "forest": "The Black Forest",
        "moor": "The Moor",
    }
    # The lord is known, and so is the forest, but the glade between them
    # isn't: the lord isn't put in the forest for a player.
    lord = next(e for e in found if e.value == "lord")
    assert facet_values(lord, REGION) == []
    # The storyguide's are as they were.
    assert facet_words(neighbour_filter.entries(saga), REGION) == {
        "forest": "The Black Forest",
        "moor": "The Moor",
        "coast": "The Coast",
    }


def test_a_player_learns_no_tribunals_lands_from_a_place_they_dont_know() -> None:
    # The hidden glade names the Rhine's lands; the forest names none.
    saga = _saga()
    saga.tribunals.append(Tribunal(id="rhine", name="Rhine"))
    glade = saga.neighbour("glade")
    assert glade is not None
    glade.details[places.LANDS] = "rhine"
    found = _players_entries(saga)
    assert facet_words(found, TRIBUNAL) == {}
    lord = next(e for e in found if e.value == "lord")
    assert facet_values(lord, TRIBUNAL) == []
    # The storyguide's are as they were.
    assert facet_words(neighbour_filter.entries(saga), TRIBUNAL) == {"rhine": "Rhine"}


def test_a_region_that_holds_only_a_story_is_not_offered() -> None:
    # No neighbour card would match it: the story is the Stories chapter's.
    saga = _saga()
    saga.neighbours += [
        Neighbour(id="fen", name="The Fen", kind="place"),
        Neighbour(id="tale", name="A Tale", kind="story", place_id="fen"),
    ]
    assert facet_words(neighbour_filter.entries(saga), REGION) == {
        "forest": "The Black Forest",
        "moor": "The Moor",
        "coast": "The Coast",
    }
