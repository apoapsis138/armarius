"""The Stories chapter's Region and Involves filters: a story is offered
under each record it Involves and each region those records lie in."""

from __future__ import annotations

from ars_magica_manager import page_lists as pls
from ars_magica_manager import settings, stories, story_filter, viewing
from ars_magica_manager.filter_state import facet_values, facet_words
from ars_magica_manager.models import (
    Character,
    Covenant,
    Familiar,
    Laboratory,
    Link,
    Neighbour,
    Saga,
)
from ars_magica_manager.page_lists import INVOLVES, REGION


def _saga() -> Saga:
    saga = Saga(id="s", name="S")
    saga.neighbours += [
        Neighbour(id="forest", name="The Black Forest", kind="place"),
        Neighbour(id="glade", name="A Glade", kind="place", place_id="forest"),
        Neighbour(id="coast", name="The Coast", kind="place"),
        Neighbour(id="lord", name="Lord Ulrich", kind="lord", place_id="glade"),
    ]
    saga.covenants.append(
        Covenant(id="fengheld", saga_id="s", name="Fengheld", place_id="glade")
    )
    saga.characters.append(
        Character(id="grog", name="Gerd", type="grog", covenant_id="fengheld")
    )
    saga.laboratories += [
        Laboratory(
            id="placed", name="Sea Lab", covenant_id="fengheld", place_id="coast"
        ),
        Laboratory(id="home-lab", name="Home Lab", covenant_id="fengheld"),
    ]
    return saga


def _story(saga: Saga, story_id: str, *records: object) -> Neighbour:
    story = Neighbour(
        id=story_id, name=story_id.title(), kind="story", details={"story_kind": "Tale"}
    )
    for record in records:
        stories.involve_record(story, record)
    saga.neighbours.append(story)
    return story


def _shown(saga: Saga, wanted: dict[str, str]) -> list[str]:
    story_filter.choose(saga, wanted)
    return [n.id for n in story_filter.shown(saga)]


def test_a_story_is_offered_under_each_record_it_involves() -> None:
    saga = _saga()
    _story(saga, "feud", saga.neighbour("lord"), saga.covenant("fengheld"))
    _story(saga, "visit", saga.covenant("fengheld"))
    words = facet_words(story_filter.entries(saga), INVOLVES)
    assert words == {"lord": "Lord Ulrich", "fengheld": "Fengheld"}
    assert _shown(saga, {INVOLVES: "lord"}) == ["feud"]
    assert _shown(saga, {INVOLVES: "fengheld"}) == ["feud", "visit"]


def test_a_story_lies_in_the_regions_of_what_it_involves() -> None:
    # A place where it is, a neighbour at its place, a covenant where it
    # is, a character where their covenant is, a laboratory where it is
    # placed (else its covenant), and a region it Involves itself.
    saga = _saga()
    _story(saga, "glade", saga.neighbour("glade"))
    _story(saga, "lord", saga.neighbour("lord"))
    _story(saga, "covenant", saga.covenant("fengheld"))
    _story(saga, "grog", saga.character("grog"))
    _story(saga, "sea", saga.laboratory("placed"))
    _story(saga, "home", saga.laboratory("home-lab"))
    _story(saga, "coast", saga.neighbour("coast"))
    words = facet_words(story_filter.entries(saga), REGION)
    assert words == {"forest": "The Black Forest", "coast": "The Coast"}
    assert _shown(saga, {REGION: "forest"}) == [
        "glade",
        "lord",
        "covenant",
        "grog",
        "home",
    ]
    assert _shown(saga, {REGION: "coast"}) == ["sea", "coast"]


def test_a_story_of_books_and_familiars_lies_in_no_region() -> None:
    saga = _saga()
    saga.familiars.append(Familiar(id="corax", character_id="grog", name="Corax"))
    story = _story(saga, "lore", saga.familiars[0])
    story.links.append(Link("books", "summa"))
    (entry,) = story_filter.entries(saga)
    assert facet_values(entry, REGION) == []
    assert facet_values(entry, INVOLVES) == ["corax"]


def test_two_records_of_one_name_are_told_apart() -> None:
    saga = _saga()
    saga.neighbours += [
        Neighbour(id="forest-2", name="The Black Forest", kind="place"),
        Neighbour(id="hut", name="A Hut", kind="place", place_id="forest-2"),
    ]
    _story(saga, "old", saga.neighbour("forest"), saga.neighbour("glade"))
    _story(saga, "new", saga.neighbour("forest-2"), saga.neighbour("hut"))
    found = story_filter.entries(saga)
    assert facet_words(found, REGION) == {
        "forest": "The Black Forest (1)",
        "forest-2": "The Black Forest (2)",
    }
    assert facet_words(found, INVOLVES)["forest-2"] == "The Black Forest (2)"
    assert _shown(saga, {REGION: "forest-2"}) == ["new"]


def test_regions_of_one_name_are_numbered_in_the_order_entered() -> None:
    # As the Neighbours bar numbers them, whichever story names one first.
    saga = _saga()
    saga.neighbours += [
        Neighbour(id="forest-2", name="The Black Forest", kind="place"),
        Neighbour(id="hut", name="A Hut", kind="place", place_id="forest-2"),
    ]
    _story(saga, "new", saga.neighbour("hut"))
    _story(saga, "old", saga.neighbour("glade"))
    assert facet_words(story_filter.entries(saga), REGION) == {
        "forest": "The Black Forest (1)",
        "forest-2": "The Black Forest (2)",
    }


def test_a_player_learns_no_region_through_what_they_dont_know() -> None:
    # The lord is known, but the glade he is at is not, nor is the sketch
    # covenant the grog lives at: where either lies is not the player's.
    saga = _saga()
    glade, covenant = saga.neighbour("glade"), saga.covenant("fengheld")
    assert glade is not None and covenant is not None
    glade.known = False
    covenant.sketch = True
    covenant.known = False
    grog = Character(id="npc", name="Hans", type="grog", covenant_id="fengheld")
    grog.known = True
    saga.characters.append(grog)
    for story in (
        _story(saga, "feud", saga.neighbour("lord")),
        _story(saga, "hans", grog),
        _story(saga, "lab", saga.laboratory("home-lab")),
    ):
        story.known = True
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        found = story_filter.entries(saga)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert facet_words(found, REGION) == {}
    assert "lord" in facet_words(found, INVOLVES)


def test_a_kept_region_and_record_come_back_next_launch() -> None:
    saga = _saga()
    _story(saga, "feud", saga.neighbour("lord"))
    _story(saga, "wreck", saga.neighbour("coast"))
    settings.update_settings(
        page_filters={pls.REGION_STORIES.key: {REGION: "forest", INVOLVES: "lord"}}
    )
    kept = pls.kept(pls.REGION_STORIES, story_filter.entries(saga))
    assert (kept[REGION], kept[INVOLVES]) == ("forest", "lord")
    assert [n.id for n in story_filter.shown(saga)] == ["feud"]


def test_a_player_is_offered_only_what_they_may_read() -> None:
    # The lord is unknown, and so is the region he alone puts the story
    # in; the coast's laboratory is the troupe's, so always known.
    saga = _saga()
    for hidden in ("lord", "forest", "glade"):
        record = saga.neighbour(hidden)
        assert record is not None
        record.known = False
    story = _story(saga, "feud", saga.neighbour("lord"), saga.laboratory("placed"))
    story.known = True
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        found = story_filter.entries(saga)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert facet_words(found, INVOLVES) == {"placed": "Sea Lab"}
    assert facet_words(found, REGION) == {"coast": "The Coast"}
