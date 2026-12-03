"""Every way a record leaves the saga takes the Links to it off, so no
Overview keeps a Link it shows no card for: a possession or book deleted,
a familiar gone with its magus, a book or familiar given up or destroyed
in the lab, a lent book handed back to the Great Library."""

from __future__ import annotations

from support import everything_saga

from ars_magica_manager import deletion, stores
from ars_magica_manager.commands import Confirm
from ars_magica_manager.forms import possession as possession_forms
from ars_magica_manager.forms import stores as store_forms
from ars_magica_manager.models import (
    Book,
    Familiar,
    Link,
    Neighbour,
    Possession,
    Saga,
    SeasonPlan,
)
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
