"""A book's content lists switched off on its sheet: what the pickers then
leave out, and what they keep."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from ars_magica_manager import (
    bestiary_book,
    book_content,
    catalog,
    creatures,
    sourcebooks,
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


def test_a_list_off_is_kept_in_list_order() -> None:
    saga = Saga(id="s", name="S")
    book_content.set_on(saga, "Covenants", ["goods", "virtues_flaws"], False)
    assert saga.book_content_off["Covenants"] == ["virtues_flaws", "goods"]
    assert not book_content.is_on(saga, "Covenants", "goods")
    assert book_content.is_on(saga, "Covenants", "spells")
