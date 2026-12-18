"""A book's content lists, switched on or off on its sheet.

Each list is one of Saga Content's catalogs, or the Bestiary. A list
switched off stops that book's entries in it from being offered to pick
(catalog.hidden, bestiary_book.options) and its creatures from being
listed in the Bestiary (creatures.listed). Nothing is deleted: a
character or covenant keeps what it already has, and switching the list
back on offers everything again, less the entries hidden one by one.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from . import catalog, sourcebooks
from .models import Saga

CHARACTERS = "Characters"
MAGIC = "Magic"
WORLD = "The world"
HEADINGS = (CHARACTERS, MAGIC, WORLD)

BESTIARY = "bestiary"


@dataclass(frozen=True)
class ContentList:
    key: str
    label: str
    heading: str


LISTS: dict[str, ContentList] = {
    c.key: c
    for c in (
        ContentList("virtues_flaws", "Virtues & Flaws", CHARACTERS),
        ContentList("boons_hooks", "Boons & Hooks", CHARACTERS),
        ContentList("abilities", "Abilities", CHARACTERS),
        ContentList("spells", "Spells", MAGIC),
        ContentList("lab_virtues_flaws", "Laboratory Virtues & Flaws", MAGIC),
        ContentList("shapes_materials", "Shapes & Materials", MAGIC),
        ContentList("goods", "Goods", WORLD),
        ContentList(BESTIARY, "Bestiary", WORLD),
    )
}
assert LISTS.keys() == {*catalog.SAGA_CATALOG_KINDS, BESTIARY}


def off(saga: Saga, book: str) -> list[str]:
    return list(saga.book_content_off.get(book, []))


def is_on(saga: Saga, book: str, key: str) -> bool:
    return key not in saga.book_content_off.get(book, [])


def set_on(saga: Saga, book: str, keys: Iterable[str], on: bool) -> None:
    keys = set(keys)
    now = set(off(saga, book))
    now = now - keys if on else now | keys
    if now:
        saga.book_content_off[book] = [k for k in LISTS if k in now]
    else:
        saga.book_content_off.pop(book, None)
    catalog.use_saga(saga)


def books_off(saga: Saga, key: str) -> frozenset[str]:
    return frozenset(b for b, keys in saga.book_content_off.items() if key in keys)


_PAGE = re.compile(r"\s*(?:p{1,2}\.\s*)?[\d\-–, ]+$")


def creature_book(saga: Saga | None, source: str) -> str:
    """The book a creature's `source` names ("Covenants p. 12", or a pack's
    "The Rhine Tribunal 45"), as its abbreviation; "" when it names none
    the app knows."""
    name = _PAGE.sub("", source).strip()
    if not name:
        return ""
    known = (*sourcebooks.SOURCEBOOKS, *sourcebooks.saga_sources(saga))
    for cited in (name, name.split()[0]):
        book = sourcebooks.first_book(cited)
        if book in known:
            return book
    folded = name.casefold()
    return next(
        (b for b in known if sourcebooks.title_of(b, saga).casefold() == folded), ""
    )


def creature_offered(saga: Saga | None, source: str) -> bool:
    """Whether a creature citing `source` is listed: its book's Bestiary
    isn't switched off."""
    if saga is None or not saga.book_content_off:
        return True
    book = creature_book(saga, source)
    return not book or is_on(saga, book, BESTIARY)
