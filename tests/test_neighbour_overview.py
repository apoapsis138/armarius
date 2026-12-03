"""Every neighbour but a story opens on the default Overview: its Summary
and Arms, what its kind works out, its Links as cards, then rows of cards
for the records Linked from it and the stories it is In, each left out
when empty, as whoever is looking may read them. Its page header keeps
short facts only, and Standing holds its Attitude and Favours."""

from __future__ import annotations

import copy

from support import everything_saga

from ars_magica_manager import connections, lords, neighbours, overviews, viewing
from ars_magica_manager.commands import Act, Go, Refuse
from ars_magica_manager.forms import go_to
from ars_magica_manager.models import Book, Familiar, Link, Neighbour, Saga, Tribunal
from ars_magica_manager.overviews import Overview
from ars_magica_manager.references import Ref
from ars_magica_manager.sheets import region as region_sheet
from ars_magica_manager.story_kinds import STORY


def _neighbour(saga: Saga, neighbour_id: str) -> Neighbour:
    found = saga.neighbour(neighbour_id)
    assert found is not None
    return found


def _overview(saga: Saga, record: Neighbour) -> Overview:
    return neighbours.kind_of(record).overview(saga, record)


def _rows(shown: Overview) -> dict[str, overviews.CardRow]:
    return {row.title: row for row in shown.rows}


def _story(saga: Saga, *links: Link, known: bool = True) -> Neighbour:
    story = Neighbour("tale", "The Drowned Bell", kind=STORY, links=list(links))
    story.known = known
    saga.neighbours.append(story)
    return story


def test_every_kind_but_the_story_shares_the_default_overview() -> None:
    for kind in neighbours.KINDS.values():
        if kind.key == STORY:
            assert kind.overview is not neighbours.default_overview
        else:
            assert kind.overview is neighbours.default_overview, kind.key


def test_a_lord_s_overview_has_its_summary_arms_and_what_its_kind_works_out() -> None:
    saga = everything_saga()
    gottfried = _neighbour(saga, "gottfried")
    shown = _overview(saga, gottfried)
    assert shown.summary == "Count of Arnsberg. Wants the mill rent."
    assert shown.arms
    assert shown.facts_title == "Fief"
    assert shown.facts == lords.facts(saga, gottfried)
    assert shown.latest is None and shown.hints == [] and not shown.favours


def test_a_place_bears_no_arms_and_says_what_to_write_while_unwritten() -> None:
    saga = everything_saga()
    place = _neighbour(saga, "siebengebirge")
    shown = _overview(saga, place)
    assert not shown.arms
    assert shown.facts_title == "Regio"
    assert shown.unwritten == "Not written yet: edit the neighbour to say."


def test_a_neighbour_linked_to_nothing_shows_only_its_links_row_saying_so() -> None:
    saga = everything_saga()
    shown = _overview(saga, _neighbour(saga, "coven"))
    [links] = shown.rows
    assert links.title == "Links"
    assert links.cards == ()
    assert links.empty == (
        "Linked to nothing yet: Add Link ties it to a person, place or story."
    )


def test_its_links_are_cards_in_link_order_a_book_among_them() -> None:
    saga = everything_saga()
    coven = _neighbour(saga, "coven")
    coven.links = [
        Link("neighbours", "soest", "Its market"),
        Link("neighbours", "coven"),
        Link("books", "b-cov"),
        Link("places", "drachenfels"),
    ]
    links = _rows(_overview(saga, coven))["Links"]
    # Its own link is passed over; a book has a card, with no page to open.
    assert [(c.name, c.kind, c.note, c.link) for c in links.cards] == [
        ("Soest", "Town", "Its market", 0),
        ("Summa", "Book", "", 2),
        ("The Drachenfels", "Place", "", 3),
    ]
    assert [c.target for c in links.cards] == [
        Ref("neighbours", "soest", "Soest"),
        None,
        Ref("neighbours", "drachenfels", "The Drachenfels"),
    ]


def test_the_records_linking_to_it_and_its_stories_are_rows_of_their_own() -> None:
    saga = everything_saga()
    coven = _neighbour(saga, "coven")
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.links.append(Link("neighbours", "coven", "watches us"))
    _story(saga, Link("neighbours", "coven", "the culprits"))
    rows = _rows(_overview(saga, coven))
    assert list(rows) == ["Links", "Linked from", "In stories"]
    assert [(c.name, c.kind, c.note) for c in rows["Linked from"].cards] == [
        ("Keep", "Covenant", "watches us")
    ]
    assert [(c.name, c.note, c.target) for c in rows["In stories"].cards] == [
        (
            "The Drowned Bell",
            "the culprits",
            Ref("neighbours", "tale", "The Drowned Bell"),
        )
    ]
    # Neither has verbs of its own.
    assert rows["Linked from"].section == rows["In stories"].section == ""


def test_two_records_alike_in_every_field_are_two_cards() -> None:
    saga = everything_saga()
    coven = _neighbour(saga, "coven")
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.links.append(Link("neighbours", "coven"))
    # A record is told from another by being itself, not by its fields
    # (as the Links verbs tell a card's twins).
    saga.covenants.append(copy.deepcopy(keep))
    rows = _rows(_overview(saga, coven))
    assert [c.name for c in rows["Linked from"].cards] == ["Keep", "Keep"]


def test_a_card_says_what_each_kind_of_record_is_and_nothing_made_up() -> None:
    saga = everything_saga()
    familiar = Familiar("corax", "m", name="Corax")
    book = Book("b", "De Igne", "Tractatus")
    assert neighbours.describe(familiar) == ("Familiar", "familiar")
    assert neighbours.describe(book) == ("Book", "library")
    assert neighbours.describe(saga.covenants[0]) == ("Covenant", "covenant")
    # Anything else is a record, not a familiar.
    assert neighbours.describe(Tribunal(id="rhine", name="Rhine")) == ("Record", "key")
    # A Link to a familiar has the kind the same table names; a book has
    # no page to show the links back to it.
    assert connections.link_kind(familiar) == "familiars"
    assert connections.link_kind(book) is None


def test_a_player_sees_cards_only_for_records_they_may_read() -> None:
    saga = everything_saga()
    coven = _neighbour(saga, "coven")
    coven.known = True
    soest = _neighbour(saga, "soest")
    soest.known = False
    coven.links = [Link("neighbours", "soest")]
    _story(saga, Link("neighbours", "coven"), known=False)
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        shown = _overview(saga, coven)
    assert [row.title for row in shown.rows] == ["Links"]
    assert shown.rows[0].cards == ()
    assert shown.rows[0].empty == "Linked to nothing you know of."


def test_a_story_lists_the_records_linking_to_it_too() -> None:
    saga = everything_saga()
    crown = _neighbour(saga, "crown")
    _neighbour(saga, "gottfried").links.append(Link("neighbours", "crown", "his doom"))
    rows = _rows(_overview(saga, crown))
    assert list(rows) == ["Involves", "Linked from"]
    assert [c.name for c in rows["Linked from"].cards] == ["Gottfried of Arnsberg"]


def test_the_header_keeps_short_facts_not_linked_from_nor_in_stories() -> None:
    saga = everything_saga()
    coven = _neighbour(saga, "coven")
    keep = saga.covenant("cov1")
    assert keep is not None
    keep.links.append(Link("neighbours", "coven"))
    _story(saga, Link("neighbours", "coven"))
    labels = [f.label for f in region_sheet.neighbour_facts(saga, coven)]
    assert "Linked from" not in labels and "In stories" not in labels
    # Go To still names them: the page does, on its Overview.
    named = {label for label, _ in go_to.targets(saga, coven)}
    assert {"Linked from", "In stories"} <= named


def test_a_card_s_open_goes_to_its_record_and_refuses_a_book() -> None:
    soest = Ref("neighbours", "soest", "Soest")
    opened = go_to.open_ref(soest)
    assert isinstance(opened, Act)
    assert opened.apply() == Go(soest)
    assert isinstance(go_to.open_ref(None), Refuse)


def test_what_a_lord_s_kind_works_out_is_its_fief() -> None:
    saga = everything_saga()
    gottfried = _neighbour(saga, "gottfried")
    assert neighbours.worked_out(saga, gottfried) == lords.facts(saga, gottfried)


def test_every_neighbour_but_a_story_has_standing() -> None:
    for kind in neighbours.KINDS.values():
        expected = None if kind.key == STORY else "Standing"
        assert neighbours.standing_title(kind) == expected
