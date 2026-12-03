"""Every way a record leaves the saga takes the Links to it off, so no
Overview keeps a Link it shows no card for: a possession or book deleted,
a familiar gone with its magus, a book or familiar given up or destroyed
in the lab, a lent book handed back to the Great Library, a vis store
spent or moved to nothing, a base covenant's placeholders replaced, a book
an update replaces under another id or leaves out."""

from __future__ import annotations

import json

from support import everything_saga

from ars_magica_manager import covenant_templates as templates
from ars_magica_manager import (
    deletion,
    record_update,
    stores,
    transfer,
    vis,
)
from ars_magica_manager.commands import Confirm
from ars_magica_manager.forms import possession as possession_forms
from ars_magica_manager.forms import stores as store_forms
from ars_magica_manager.models import (
    Book,
    Character,
    Familiar,
    Link,
    Neighbour,
    Possession,
    Saga,
    SeasonPlan,
)
from ars_magica_manager.rules import base_covenants
from ars_magica_manager.seasons import lab_apply


def _linked(saga: Saga, kind: str, target_id: str) -> Neighbour:
    """Soest, given a Link to `target_id` beside its own."""
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.links = [Link(kind, target_id, "kept here"), Link("neighbours", "cologne")]
    return soest


def _left(soest: Neighbour) -> list[str]:
    return [link.target_id for link in soest.links]


def test_deleting_a_possession_takes_its_links_off() -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    covenant.possessions.append(Possession(id="cart", kind="item", name="Cart"))
    soest = _linked(saga, "possessions", "cart")
    ops = possession_forms.possession_ops(saga, covenant, "item")
    assert ops.remove is not None
    asked = ops.remove(ops.rows().index("Cart"))
    assert isinstance(asked, Confirm)
    asked.apply()
    assert _left(soest) == ["cologne"]


def test_deleting_a_book_from_the_armarium_takes_its_links_off() -> None:
    saga = everything_saga()
    book = Book("lost_book", "De Igne", "Tractatus")
    saga.books.append(book)
    soest = _linked(saga, "books", "lost_book")
    ops = store_forms.store_ops(saga, stores.STORES[stores.ARMARIUM], lambda: [book])
    assert ops.remove is not None
    asked = ops.remove(0)
    assert isinstance(asked, Confirm)
    asked.apply()
    assert book not in saga.books
    assert _left(soest) == ["cologne"]


def test_a_familiar_deleted_with_its_magus_takes_its_links_off() -> None:
    saga = everything_saga()
    magus = saga.characters[0]
    saga.familiars.append(Familiar("corax", magus.id, name="Corax"))
    soest = _linked(saga, "familiars", "corax")
    deletion.delete_character(saga, magus)
    assert _left(soest) == ["cologne"]


def test_a_book_or_familiar_given_up_in_a_script_takes_its_links_off() -> None:
    saga = everything_saga()
    magus = saga.characters[0]
    saga.books.append(Book("given_book", "De Igne", "Tractatus"))
    saga.familiars.append(Familiar("corax", magus.id, name="Corax"))
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.links = [Link("books", "given_book"), Link("familiars", "corax")]
    plan = SeasonPlan(magus.id, 1220, "Spring", "undergo_initiation")
    lab_apply._make_sacrifice(saga, magus, "book:given_book", plan)
    lab_apply._make_sacrifice(saga, magus, "familiar:corax", plan)
    assert soest.links == []


def _store(saga: Saga) -> Possession:
    """The only Auram store on the first covenant: three pawns, newly kept."""
    covenant = saga.covenants[0]
    covenant.possessions = [
        p
        for p in covenant.possessions
        if not (p.kind == vis.STORE and p.art.lower() == "auram")
    ]
    store = Possession(id="auram_store", kind=vis.STORE, name="Feathers", art="Auram")
    store.pawns = 3
    covenant.possessions.append(store)
    return store


def test_a_vis_store_spent_to_nothing_takes_its_links_off() -> None:
    saga = everything_saga()
    _store(saga)
    soest = _linked(saga, "possessions", "auram_store")
    pool = vis.covenant_pool(saga, saga.covenants[0].id, "Leandro")
    vis.pay(pool, {"Auram": 3})
    assert _left(soest) == ["cologne"]


def test_a_vis_store_moved_to_nothing_takes_its_links_off() -> None:
    saga = everything_saga()
    store = _store(saga)
    soest = _linked(saga, "possessions", "auram_store")
    covenant, magus = saga.covenants[0], saga.characters[0]
    vis.move(saga, covenant, vis.Held("Auram", 3, store), 3, magus)
    assert _left(soest) == ["cologne"]


def test_a_vis_store_with_pawns_left_keeps_its_links() -> None:
    saga = everything_saga()
    store = _store(saga)
    soest = _linked(saga, "possessions", "auram_store")
    covenant, magus = saga.covenants[0], saga.characters[0]
    vis.move(saga, covenant, vis.Held("Auram", 3, store), 1, magus)
    vis.pay(vis.covenant_pool(saga, covenant.id, "Leandro"), {"Auram": 1})
    assert _left(soest) == ["auram_store", "cologne"]


def test_a_store_already_empty_that_nothing_was_taken_from_keeps_its_links() -> None:
    saga = everything_saga()
    _store(saga)
    empty = Possession(id="empty_store", kind=vis.STORE, name="Ash", art="Auram")
    empty.pawns = 0
    saga.covenants[0].possessions.insert(0, empty)
    soest = _linked(saga, "possessions", "empty_store")
    vis.pay(vis.covenant_pool(saga, saga.covenants[0].id, "Leandro"), {"Auram": 1})
    assert _left(soest) == ["empty_store", "cologne"]


def test_another_base_covenant_takes_the_links_to_its_placeholders_off() -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    templates.apply(saga, covenant, base_covenants.BASE_BY_KEY["weak"])
    placeholder_books, placeholder_vis = base_covenants.placeholders(saga, covenant)
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.links = [
        Link("books", placeholder_books[0].id),
        Link("possessions", placeholder_vis[0].id),
        Link("neighbours", "cologne"),
    ]
    templates.apply(saga, covenant, base_covenants.BASE_BY_KEY["medium"])
    assert _left(soest) == ["cologne"]


def _held_book(saga: Saga) -> tuple[Character, Book]:
    magus = next(c for c in saga.characters if c.type == "magus" and c.assigned_lab_id)
    book = next(b for b in saga.books if b.owner_id == magus.id)
    return magus, book


def _export(saga: Saga, record: transfer.Record) -> dict:
    return json.loads(json.dumps(transfer.export_data(saga, record)))


def test_an_update_that_keeps_a_books_id_keeps_its_links() -> None:
    saga = everything_saga()
    magus, book = _held_book(saga)
    data = _export(saga, magus)
    soest = _linked(saga, "books", book.id)
    record_update.apply(saga, record_update.plan_update(saga, magus, data))
    assert _left(soest) == [book.id, "cologne"]


def test_an_update_that_drops_or_replaces_a_book_takes_its_links_off() -> None:
    saga = everything_saga()
    magus, book = _held_book(saga)
    data = _export(saga, magus)
    # The file's copy of the book comes under another id, and the saga
    # has a book of the magus's the file doesn't.
    [held] = [b for b in data["saga"]["books"] if b["id"] == book.id]
    held["id"] = "elsewhere_book"
    saga.books.append(Book("stray", "Stray Notes", "Tractatus", owner_kind="character"))
    saga.books[-1].owner_id = magus.id
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.links = [
        Link("books", book.id),
        Link("books", "stray"),
        Link("neighbours", "cologne"),
    ]
    record_update.apply(saga, record_update.plan_update(saga, magus, data))
    assert _left(soest) == ["cologne"]


def test_an_update_that_drops_or_replaces_a_familiar_takes_its_links_off() -> None:
    saga = everything_saga()
    magus, _ = _held_book(saga)
    saga.familiars.append(Familiar("corax", magus.id, name="Corax"))
    data = _export(saga, magus)
    [held] = [f for f in data["saga"]["familiars"] if f["id"] == "corax"]
    held["id"] = "elsewhere_corax"
    saga.familiars.append(Familiar("stray_cat", magus.id, name="Stray"))
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.links = [
        Link("familiars", "corax"),
        Link("familiars", "stray_cat"),
        Link("neighbours", "cologne"),
    ]
    record_update.apply(saga, record_update.plan_update(saga, magus, data))
    assert _left(soest) == ["cologne"]


def test_a_covenant_update_takes_the_links_to_possessions_it_drops_off() -> None:
    saga = everything_saga()
    covenant = saga.covenants[0]
    covenant.possessions.append(Possession(id="kept_cart", kind="item", name="Cart"))
    data = _export(saga, covenant)
    covenant.possessions.append(Possession(id="stray_cart", kind="item", name="Old"))
    soest = saga.neighbour("soest")
    assert soest is not None
    soest.links = [
        Link("possessions", "kept_cart"),
        Link("possessions", "stray_cart"),
        Link("neighbours", "cologne"),
    ]
    record_update.apply(saga, record_update.plan_update(saga, covenant, data))
    assert _left(soest) == ["kept_cart", "cologne"]
