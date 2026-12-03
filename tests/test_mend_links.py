"""A saga opened from its file drops every Link to a record that is gone,
so old saves and any path still missed are mended; the next save writes
it. A Link to a real record, of no or an unknown kind, or to the record
itself is kept. A seat's copy (saga_from_data) is left as sent: the host's
arrives mended."""

from __future__ import annotations

import json
from dataclasses import asdict

from support import everything_saga

from ars_magica_manager import record_links, storage, undo_season, world
from ars_magica_manager.models import (
    Book,
    Familiar,
    Link,
    Neighbour,
    Possession,
    Saga,
)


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
    assert "long_gone" in _targets(copy)
    assert "spent_store" in _targets(copy)


def test_links_on_every_kind_of_record_are_mended() -> None:
    saga = everything_saga()
    holders = [saga.characters[0], saga.covenants[0], saga.creatures[0]]
    for holder in holders:
        holder.links = [Link("places", "burnt_village"), Link("neighbours", "soest")]
    storage.save_saga(saga)
    opened = storage.load_saga(saga.id)
    for record in (opened.characters[0], opened.covenants[0], opened.creatures[0]):
        assert [link.target_id for link in record.links] == ["soest"]


def test_a_file_a_newer_app_saved_keeps_its_links() -> None:
    """A newer app may keep a kind of record where this one doesn't look:
    its Links aren't to nothing, so they stay."""
    saga = everything_saga()
    _with_links(saga)
    storage.save_saga(saga)
    path = storage.saga_path(saga.id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["app_version"] = "999.0.0"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert "long_gone" in _targets(storage.load_saga(saga.id))


def test_a_link_of_every_kind_to_a_record_there_is_kept() -> None:
    """Each kind a Link may name resolves (world.link_target), so mending
    never drops a Link to a record that is there."""
    saga = everything_saga()
    saga.books.append(Book("kept_book", "De Igne", "Tractatus"))
    saga.covenants[0].possessions.append(
        Possession(id="cart", kind="item", name="Cart")
    )
    saga.familiars.append(Familiar("corax", saga.characters[0].id, name="Corax"))
    there = {
        kind: (
            "cart"
            if kind == "possessions"
            else getattr(saga, record_links.LINK_KIND[kind])[0].id
        )
        for kind in record_links.LINK_KIND
    }
    links = [Link(kind, target) for kind, target in there.items()]
    _soest(saga).links = list(links)
    world.mend_links(saga)
    assert _soest(saga).links == links


def test_undo_doesnt_count_a_mended_link_as_a_change() -> None:
    saga = everything_saga()
    _soest(saga).links = [Link("characters", "long_gone")]
    storage.save_saga(saga)
    storage.backup_saga(saga)
    saga.current_season = "Summer"
    storage.remember_after(saga)
    storage.save_saga(saga)
    found = undo_season.offer(storage.load_saga(saga.id))
    assert found is not None
    assert found.lost == ()
