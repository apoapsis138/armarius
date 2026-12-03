"""A story Involves records (its Links), and each of them lists the story
under In stories; any Links section can link a neighbour, a place or a
laboratory."""

from __future__ import annotations

from support import everything_saga

from ars_magica_manager import connections, record_links, viewing
from ars_magica_manager.commands import Choose, Form
from ars_magica_manager.forms import go_to
from ars_magica_manager.forms import world as world_forms
from ars_magica_manager.models import Link, Neighbour, Saga
from ars_magica_manager.references import Ref
from ars_magica_manager.sheets import creature as creature_sheet
from ars_magica_manager.story_kinds import STORY


def _saga() -> Saga:
    return everything_saga()


def test_add_link_offers_neighbours_places_and_laboratories():
    saga = _saga()
    keep = saga.covenant("cov1")
    assert keep is not None
    choose = world_forms.link_ops(saga, keep).add()
    assert isinstance(choose, Choose)
    offered = [c.value for c in choose.choices()]
    assert {"neighbours", "places", "laboratories"} <= set(offered)
    form = choose.apply("places")
    assert isinstance(form, Form)
    places = dict(form.fields()[0].options)
    assert places.get("The Drachenfels") == "drachenfels"
    assert "The Black Pool Coven" not in places
    form = choose.apply("neighbours")
    assert isinstance(form, Form)
    others = dict(form.fields()[0].options)
    assert others.get("The Black Pool Coven") == "coven"
    assert "The Drachenfels" not in others


def test_a_neighbour_and_a_laboratory_list_what_links_to_them():
    saga = _saga()
    keep, coven = saga.covenant("cov1"), saga.neighbour("coven")
    tower = saga.laboratory("lab1")
    assert keep is not None and coven is not None and tower is not None
    keep.links.append(Link("neighbours", "coven", "watches us"))
    keep.links.append(Link("laboratories", "lab1"))
    # A neighbour's are cards on its Overview, from the same facts.
    found = {f.label: f for f in connections.linked_from(saga, coven)}
    assert found["Linked from"].value == "Keep (watches us)"
    lab = {f.label: f for f in connections.facts(saga, tower)}
    assert lab["Linked from"].refs == (Ref("covenants", "cov1", "Keep"),)


def test_a_link_row_names_what_it_points_at_whatever_its_kind_says():
    """Older packs linked any neighbour as a place: a row says what the
    record is."""
    saga = _saga()
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.links += [Link("places", "coven"), Link("neighbours", "drachenfels")]
    assert [r for _, r in world_forms.link_rows(saga, keep)][-2:] == [
        "Neighbour: The Black Pool Coven",
        "Place: The Drachenfels",
    ]
    edit = world_forms.link_ops(saga, keep).edit(len(keep.links) - 2)
    assert isinstance(edit, Form)
    assert edit.fields()[0].label == "Neighbour"
    edit.apply({"target_id": "coven", "note": "rivals"})
    assert (keep.links[-2].kind, keep.links[-2].note) == ("places", "rivals")


def test_editing_a_link_to_a_story_keeps_the_story_to_choose():
    saga = _saga()
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.links.append(Link("places", "crown"))
    edit = world_forms.link_ops(saga, keep).edit(len(keep.links) - 1)
    assert isinstance(edit, Form)
    assert ("The Hollow Crown", "crown") in edit.fields()[0].options
    edit.apply({"target_id": "crown", "note": "their doom"})
    assert (keep.links[-1].kind, keep.links[-1].target_id) == ("places", "crown")


def _story(saga: Saga, *links: Link, known: bool = True) -> Neighbour:
    story = Neighbour(
        "tale", "The Drowned Bell", kind=STORY, links=list(links), known=known
    )
    saga.neighbours.append(story)
    return story


def test_a_story_s_links_are_headed_involves():
    saga = _saga()
    story = _story(saga)
    assert world_forms.links_title(story) == "Involves"
    story.links.append(Link("places", "drachenfels"))
    assert [label for label, _ in go_to.targets(saga, story)] == ["Involves"]
    assert world_forms.links_title(saga.neighbour("coven")) == "Links"


def test_a_record_lists_the_stories_it_is_in_not_as_linked_from():
    saga = _saga()
    _story(saga, Link("characters", "mag1", "the villain"))
    found = {f.label: f for f in connections.facts(saga, saga.character("mag1"))}
    assert found["In stories"].value == "The Drowned Bell (the villain)"
    assert found["In stories"].refs == (Ref("neighbours", "tale", "The Drowned Bell"),)
    # Aeolus's link to him is the sample's own; the story's is not there.
    assert found["Linked from"].refs == (Ref("creatures", "aeolus", "Aeolus"),)


def test_in_stories_shows_on_a_neighbour_creature_and_laboratory():
    saga = _saga()
    _story(
        saga,
        Link("places", "drachenfels"),
        Link("creatures", "aeolus"),
        Link("laboratories", "lab1"),
    )
    place = saga.neighbour("drachenfels")
    aeolus, tower = saga.creature("aeolus"), saga.laboratory("lab1")
    assert place is not None and aeolus is not None and tower is not None
    for facts in (
        connections.linked_from(saga, place) + connections.in_stories(saga, place),
        creature_sheet.facts(saga, aeolus),
        connections.facts(saga, tower),
    ):
        found = {f.label: f.value for f in facts}
        # The Hollow Crown, the sample's own story, involves Aeolus too.
        assert found["In stories"].endswith("The Drowned Bell")
        assert "The Drowned Bell" not in found.get("Linked from", "")


def test_a_story_the_players_do_not_know_is_in_no_one_s_in_stories():
    saga = _saga()
    _story(saga, Link("characters", "mag1"), known=False)
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        found = {f.label for f in connections.facts(saga, saga.character("mag1"))}
    assert "In stories" not in found


def test_an_older_threat_s_place_becomes_a_link_it_involves():
    old = {
        "id": "raid",
        "name": "The Raiders",
        "kind": "threat",
        "place_id": "drachenfels",
        "place_level": 1,
        "links": [{"kind": "creatures", "target_id": "aeolus", "note": "x"}],
    }
    story = Neighbour.from_dict(old)
    assert (story.place_id, story.place_level) == (None, 0)
    assert [(k.kind, k.target_id) for k in story.links] == [
        ("creatures", "aeolus"),
        ("places", "drachenfels"),
    ]
    again = Neighbour.from_dict(
        {
            **old,
            "kind": STORY,
            "links": [{"kind": "places", "target_id": "drachenfels"}],
        }
    )
    assert [(k.kind, k.target_id) for k in again.links] == [("places", "drachenfels")]
    assert again.place_id is None


def test_a_neighbour_that_is_no_story_keeps_its_place():
    found = Neighbour.from_dict(
        {"id": "inn", "name": "Inn", "kind": "town", "place_id": "drachenfels"}
    )
    assert (found.place_id, found.links) == ("drachenfels", [])


def test_deleting_a_neighbour_or_laboratory_drops_the_links_to_it():
    saga = _saga()
    keep = saga.covenant("cov1")
    coven, tower = saga.neighbour("coven"), saga.laboratory("lab1")
    assert keep is not None and coven is not None and tower is not None
    keep.links += [Link("neighbours", "coven"), Link("laboratories", "lab1")]
    lines = record_links.warning(
        saga, coven, lambda s, n: record_links.forget(s, "neighbours", n)
    )
    assert any("1 link" in line for line in lines)
    record_links.forget(saga, "laboratories", tower)
    assert [link.kind for link in keep.links] == ["neighbours"]
