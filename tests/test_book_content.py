"""A book's content lists switched off on its sheet: what the pickers then
leave out, and what they keep."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from ars_magica_manager import (
    bestiary_book,
    book_content,
    book_packs,
    catalog,
    creatures,
    goods,
    packs,
    sourcebooks,
    transfer,
)
from ars_magica_manager import saga_content as sc
from ars_magica_manager.models import Saga


@pytest.fixture(autouse=True)
def _no_saga() -> Iterator[None]:
    yield
    catalog.use_saga(None)


def _of(book: str, entries: list) -> list:
    return [e for e in entries if book in sourcebooks.books_of(e.source)]


def _boons() -> list:
    return list(catalog.load_covenant_boon_hook_catalog())


def test_an_older_save_has_every_list_on() -> None:
    saga = Saga.from_dict({"id": "s", "name": "S"})
    assert saga.book_content_off == {}
    catalog.use_saga(saga)
    assert not any(catalog.hidden(e) for e in _boons())


def test_a_list_off_hides_only_that_books_entries() -> None:
    saga = Saga(id="s", name="S")
    book_content.set_on(saga, "Covenants", ["boons_hooks"], False)
    covenants = [e for e in _boons() if sourcebooks.books_of(e.source) == {"Covenants"}]
    others = [e for e in _boons() if e not in covenants]
    assert covenants and _of("Covenants", others)
    assert all(catalog.hidden(e) for e in covenants)
    assert not any(catalog.hidden(e) for e in others)
    assert saga.book_content_off == {"Covenants": ["boons_hooks"]}


def test_single_hidden_entries_survive_a_list_going_off_and_on() -> None:
    saga = Saga(id="s", name="S")
    entry = _of("Covenants", _boons())[0]
    sc.hide_entry(saga, "boons_hooks", entry.id)
    book_content.set_on(saga, "Covenants", ["boons_hooks"], False)
    book_content.set_on(saga, "Covenants", ["boons_hooks"], True)
    assert saga.book_content_off == {}
    assert catalog.hidden(entry)
    assert not any(
        catalog.hidden(e) for e in _of("Covenants", _boons()) if e is not entry
    )


def test_an_entry_of_a_list_off_and_a_book_out_of_play_is_not_offered() -> None:
    saga = Saga(id="s", name="S")
    sc.set_book_states(saga, {"HoH:S": sc.OUT_OF_PLAY})
    book_content.set_on(saga, "Covenants", ["boons_hooks"], False)
    entry = next(e for e in _boons() if "Covenants" in sourcebooks.books_of(e.source))
    two_books = type(entry)(**{**vars(entry), "source": "Covenants; HoH:S"})
    assert catalog.hidden(two_books)


def test_a_creature_s_book_is_read_from_its_source() -> None:
    saga = Saga(id="s", name="S")
    assert book_content.creature_book(saga, "Covenants p. 12") == "Covenants"
    title = sourcebooks.title_of("RoP:F")
    assert book_content.creature_book(saga, f"{title} 45") == "RoP:F"
    assert book_content.creature_book(saga, "ArM5 DE p. 430") == sourcebooks.CORE
    assert book_content.creature_book(saga, "my own notes") == ""
    book_content.set_on(saga, "RoP:F", [book_content.BESTIARY], False)
    assert not book_content.creature_offered(saga, f"{title} 45")
    assert book_content.creature_offered(saga, "Covenants p. 12")


def test_a_bestiary_off_leaves_that_books_creatures_out() -> None:
    saga = Saga(id="s", name="S")
    keep = creatures.add(saga, "Wolf")
    keep.source = "ArM5 DE p. 430"
    gone = creatures.add(saga, "Hob")
    gone.source = "LoM p. 45"
    book_content.set_on(saga, "LoM", [book_content.BESTIARY], False)
    assert creatures.listed(saga) == [keep]
    assert gone in saga.creatures
    offered = {key for _, key in bestiary_book.options(saga=saga)}
    books = {c.key: c.book for c in bestiary_book.catalog()}
    assert offered and all(books[k] != "LoM" for k in offered)
    assert len(offered) < len(bestiary_book.options())


def test_the_saga_s_own_entry_citing_a_book_follows_its_list() -> None:
    saga = Saga(id="s", name="S")
    entry = _of("Covenants", _boons())[0]
    own = type(entry)(**{**vars(entry), "id": "custom_bh_own", "source": "Covenants"})
    saga.custom_boons_hooks.append(own)
    book_content.set_on(saga, "Covenants", ["boons_hooks"], False)
    assert catalog.hidden(own)


def test_a_goods_list_off_leaves_that_books_goods_off_the_goods_tab() -> None:
    saga = Saga(id="s", name="S")
    before = goods.listed(saga)
    book = next(iter(sourcebooks.books_of(before[0].source)))
    book_content.set_on(saga, book, ["goods"], False)
    after = goods.listed(saga)
    assert not any(sourcebooks.books_of(g.source) <= {book} for g in after if g.source)
    assert len(after) < len(before)


def test_a_renamed_source_keeps_its_lists_off_and_a_removed_one_drops_them() -> None:
    saga = Saga(id="s", name="S")
    source = sc.add_source(saga, {"abbreviation": "HR", "title": "Ours"})
    book_content.set_on(saga, "HR", ["spells"], False)
    sc.update_source(saga, source, {"abbreviation": "OR", "title": "Ours"})
    assert saga.book_content_off == {"OR": ["spells"]}
    sc.remove_source(saga, source)
    assert saga.book_content_off == {}


def test_the_rhine_packs_bestiary_off_hides_its_creatures_and_keeps_them() -> None:
    data = book_packs.data(book_packs.PACKS["rhine"])
    saga = Saga(id="s", name="S", books_in_play=["Covenants"])
    transfer.apply(saga, transfer.plan_import(saga, data))
    packs.after_import(saga, data)
    imported = [
        c
        for c in saga.creatures
        if book_content.creature_book(saga, c.source) == "GotF"
    ]
    assert imported and all(c in creatures.listed(saga) for c in imported)
    book_content.set_on(saga, "GotF", [book_content.BESTIARY], False)
    assert not any(c in creatures.listed(saga) for c in imported)
    assert all(c in saga.creatures for c in imported)
    book_content.set_on(saga, "GotF", [book_content.BESTIARY], True)
    assert all(c in creatures.listed(saga) for c in imported)


def test_a_list_off_is_kept_in_list_order() -> None:
    saga = Saga(id="s", name="S")
    book_content.set_on(saga, "Covenants", ["goods", "virtues_flaws"], False)
    assert saga.book_content_off["Covenants"] == ["virtues_flaws", "goods"]
    assert not book_content.is_on(saga, "Covenants", "goods")
    assert book_content.is_on(saga, "Covenants", "spells")
