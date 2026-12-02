"""Where a record lies: the places it lies in, nearest first, outward,
which a record's Tribunal lands and the region filters both read."""

from __future__ import annotations

from ars_magica_manager import places
from ars_magica_manager.models import (
    Book,
    Character,
    Covenant,
    CovenantStop,
    Creature,
    Familiar,
    Laboratory,
    Neighbour,
    Possession,
    Saga,
)


def _saga() -> Saga:
    saga = Saga(id="s", name="S")
    saga.neighbours += [
        Neighbour(id="forest", name="The Black Forest", kind="place"),
        Neighbour(id="glade", name="A Glade", kind="place", place_id="forest"),
        Neighbour(id="coast", name="The Coast", kind="place"),
        Neighbour(id="lord", name="A Lord", kind="lord", place_id="glade"),
        Neighbour(id="drifter", name="A Drifter", kind="faction"),
    ]
    saga.covenants.append(
        Covenant(id="fengheld", saga_id="s", name="Fengheld", place_id="glade")
    )
    saga.characters.append(
        Character(id="c", name="C", type="grog", covenant_id="fengheld")
    )
    saga.creatures.append(Creature(id="sprite", name="A Sprite", place_id="glade"))
    return saga


def _lies_in(saga: Saga, record: object) -> list[str]:
    return [p.id for p in places.lies_in(saga, record)]


def test_a_place_lies_in_itself_and_every_place_around_it():
    saga = _saga()
    assert _lies_in(saga, saga.neighbour("glade")) == ["glade", "forest"]
    assert _lies_in(saga, saga.neighbour("forest")) == ["forest"]


def test_a_neighbour_a_creature_and_a_covenant_lie_where_they_are_placed():
    saga = _saga()
    assert _lies_in(saga, saga.neighbour("lord")) == ["glade", "forest"]
    assert _lies_in(saga, saga.creature("sprite")) == ["glade", "forest"]
    assert _lies_in(saga, saga.covenant("fengheld")) == ["glade", "forest"]
    assert _lies_in(saga, saga.neighbour("drifter")) == []


def test_a_mobile_covenant_lies_at_its_stop_in_force():
    saga = _saga()
    fengheld = saga.covenant("fengheld")
    assert fengheld is not None
    fengheld.stops.append(
        CovenantStop(
            year=saga.current_year, season=saga.current_season, place_id="coast"
        )
    )
    assert _lies_in(saga, fengheld) == ["coast"]


def test_a_laboratory_lies_where_it_is_placed_else_where_its_covenant_is():
    saga = _saga()
    saga.laboratories += [
        Laboratory(
            id="placed", name="Placed", covenant_id="fengheld", place_id="coast"
        ),
        Laboratory(id="at-home", name="At Home", covenant_id="fengheld"),
        Laboratory(id="homeless", name="Homeless", covenant_id="gone"),
    ]
    assert _lies_in(saga, saga.laboratory("placed")) == ["coast"]
    assert _lies_in(saga, saga.laboratory("at-home")) == ["glade", "forest"]
    assert _lies_in(saga, saga.laboratory("homeless")) == []


def test_a_character_lies_where_their_covenant_is():
    saga = _saga()
    assert _lies_in(saga, saga.character("c")) == ["glade", "forest"]
    saga.characters.append(Character(id="lone", name="Lone", type="grog"))
    assert _lies_in(saga, saga.character("lone")) == []


def test_a_book_a_possession_and_a_familiar_lie_nowhere():
    # Even a vis source gathered at a place: the filter never guesses.
    saga = _saga()
    book = Book(id="b", name="A Summa", type="Art Summa")
    source = Possession(id="v", kind="vis_source", name="A Spring", place_id="glade")
    familiar = Familiar(id="f", character_id="c", name="Corax")
    assert _lies_in(saga, book) == []
    assert _lies_in(saga, source) == []
    assert _lies_in(saga, familiar) == []


def test_a_region_is_a_place_inside_no_other_that_holds_one_of_the_records():
    saga = _saga()
    saga.neighbours.append(
        Neighbour(id="heath", name="The Heath", kind="place", place_id="forest")
    )
    found = places.regions(saga, [saga.character("c")])
    assert [p.id for p in found] == ["forest"]
    # A place holding nothing it was given is no region, even itself.
    assert places.regions(saga, [saga.neighbour("coast")]) == []
    assert places.regions(saga, [saga.neighbour("drifter")]) == []
