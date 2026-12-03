"""A saga opened from its file drops every Link to a record that is gone,
so old saves and any path still missed are mended; the next save writes
it. A Link to a real record, of no or an unknown kind, or to the record
itself is kept. A seat's copy (saga_from_data) is left as sent: the host's
arrives mended."""

from __future__ import annotations

import json
from dataclasses import asdict

from support import everything_saga

from ars_magica_manager import storage
from ars_magica_manager.models import Book, Link, Neighbour, Possession, Saga


def _soest(saga: Saga) -> Neighbour:
    soest = saga.neighbour("soest")
    assert soest is not None
    return soest


def _with_links(saga: Saga) -> None:
    """Soest, with a Link to nothing among the kinds that are kept."""
    saga.books.append(Book("kept_book", "De Igne", "Tractatus"))
    saga.covenants[0].possessions.append(
        Possession(id="cart", kind="item", name="Cart")
    )
    _soest(saga).links = [
        Link("neighbours", "cologne"),
        Link("books", "kept_book"),
        Link("possessions", "cart"),
        Link("characters", "long_gone", "an old friend"),
        Link("possessions", "spent_store"),
        Link("rumours", "nowhere"),
        Link("", "untyped"),
        Link("neighbours", "soest"),
    ]


_KEPT = ["cologne", "kept_book", "cart", "nowhere", "untyped", "soest"]


def _targets(saga: Saga) -> list[str]:
    return [link.target_id for link in _soest(saga).links]


def test_opening_a_saga_drops_its_links_to_nothing() -> None:
    saga = everything_saga()
    _with_links(saga)
    storage.save_saga(saga)
    assert _targets(storage.load_saga(saga.id)) == _KEPT


def test_the_next_save_writes_the_mended_links() -> None:
    saga = everything_saga()
    _with_links(saga)
    storage.save_saga(saga)
    storage.save_saga(storage.load_saga(saga.id))
    data = json.loads(storage.saga_path(saga.id).read_text(encoding="utf-8"))
    [soest] = [n for n in data["neighbours"] if n["id"] == "soest"]
    assert [link["target_id"] for link in soest["links"]] == _KEPT


def test_a_seats_copy_is_left_as_sent() -> None:
    saga = everything_saga()
    _with_links(saga)
    copy = storage.saga_from_data(json.loads(json.dumps(asdict(saga))))
    assert "long_gone" in _targets(copy) and "spent_store" in _targets(copy)
