"""The saga's two stores: the Armarium, every book in the saga, and the
Custodia Mirabilium, every enchanted device, each held by a covenant, a
laboratory or a character, or by nobody (Unassigned).

An armarius is a locked book closet (Covenants p. 92): the Armarium is
the saga's, holding every Book record (lab texts, casting tablets and a
codex's volumes, each a row of its own). The Custodia Mirabilium is "the
keeping of wonders".

Each store is a `Store` (Strategy, as a pair of values): what differs
between books and devices is held there, so a front-end draws either
store with one view and never asks which it is. Its list is searched and
filtered by holder and type as a page list (page_lists.STORE_LISTS). The
storyguide alone reads either store (viewing.STORYGUIDE_ONLY).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from . import books as bk
from . import enchanted_devices as ed
from . import vis
from .grids import Grid
from .markup import escape
from .models import (
    BOOK_TYPES,
    DEVICE_TYPES,
    Book,
    Character,
    Covenant,
    EnchantedDevice,
    Laboratory,
    Saga,
)
from .references import Fact, ref
from .rules import enchantment, library
from .sections import ARMARIUM_SECTION, CUSTODIA_SECTION

Holder = Character | Laboratory | Covenant

ARMARIUM, CUSTODIA = "armarium", "custodia"

#: What a row and the holder filter call an item nobody holds.
UNASSIGNED_WORDS = "Unassigned"


@dataclass(frozen=True)
class Store:
    """One of the two stores, as both front-ends draw it."""

    key: str
    title: str
    #: The line under its title on its page and card.
    subtitle: str
    #: Its list section's id (sections, help topic, actions).
    section: str
    #: What Give gives from its list (a giving.GIVERS key).
    gives: str
    #: What it holds, one and many: "book", "books".
    noun: str
    nouns: str
    #: Its list's heading: "Books", "Enchanted Devices".
    heading: str
    #: The artwork concept for its card and page.
    icon: str
    #: Every item it holds, in list order.
    items: Callable[[Saga], list[Any]]
    #: The record that holds an item, None for none.
    holder: Callable[[Saga, Any], Holder | None]
    #: An item's type as its Type column shows it, which the Type filter
    #: offers too: a book's Type; a device's "Invested" or "Talisman".
    kind: Callable[[Any], str]
    #: Every type an item can have, in those words.
    kinds: tuple[str, ...]
    #: Its list's column titles and an item's cells (plain words).
    columns: tuple[str, ...]
    cells: Callable[[Saga, Any], list[str]]
    #: The details of an item (markup), for its details panel.
    details: Callable[[Saga, Any], str]
    #: How wide each column may be on a padded line (the terminal).
    caps: tuple[int, ...]
    empty: str


# -- what each store holds --


def _book_holder(saga: Saga, book: Book) -> Holder | None:
    return library.owner_record(saga, book)


def _device_holder(saga: Saga, device: EnchantedDevice) -> Holder | None:
    if not device.holder_kind:
        return None
    return vis.find_holder(saga, device.holder_kind, device.holder_id)


def holder_name(holder: Holder | None) -> str:
    """The holder's name, or Unassigned."""
    return holder.name if holder is not None else UNASSIGNED_WORDS


def _book_name(saga: Saga, book: Book) -> str:
    """A book's name, and the codex it is bound in."""
    name = book.name or "(untitled)"
    codex = library.codex_of(saga, book)
    return f"{name} (in {codex.name})" if codex is not None else name


def _book_type(book: Book) -> str:
    return book.type


def _book_cells(saga: Saga, book: Book) -> list[str]:
    return [
        _book_name(saga, book),
        _book_type(book),
        library.subject(book, saga) or "-",
        holder_name(_book_holder(saga, book)),
    ]


def effects_text(device: EnchantedDevice) -> str:
    """A device's first effect and how many more: "Pilum of Fire +2 more";
    "-" for none."""
    if not device.effects:
        return "-"
    first = enchantment.effect_name(device.effects[0])
    more = len(device.effects) - 1
    return f"{first} +{more} more" if more else first


#: Every device type in its row's words, in the Type filter's order:
#: Invested, Lesser, Charged, Talisman.
DEVICE_TYPE_WORDS: tuple[str, ...] = (
    *(ed.TYPE_WORDS[kind] for kind in DEVICE_TYPES),
    ed.TALISMAN_WORDS,
)


def device_type(device: EnchantedDevice) -> str:
    """A device's type as its row, its inspector and the Type filter show
    it, one of DEVICE_TYPE_WORDS: Invested, Lesser or Charged, or Talisman
    for a talisman."""
    if enchantment.is_talisman(device):
        return ed.TALISMAN_WORDS
    return ed.TYPE_WORDS.get(device.type, device.type)


def _device_cells(saga: Saga, device: EnchantedDevice) -> list[str]:
    return [
        device.name or "(unnamed)",
        device_type(device),
        effects_text(device),
        holder_name(_device_holder(saga, device)),
    ]


def _device_details(saga: Saga, device: EnchantedDevice) -> str:
    """The device, then every effect it holds."""
    parts = [ed.device_info_text(saga, device)]
    parts += [ed.effect_info_text(device, effect, saga) for effect in device.effects]
    return "\n\n".join(parts)


def _books(saga: Saga) -> list[Book]:
    return bk.grouped(saga, list(saga.books))


def _devices(saga: Saga) -> list[EnchantedDevice]:
    return list(saga.enchanted_devices)


STORES: dict[str, Store] = {
    ARMARIUM: Store(
        key=ARMARIUM,
        title="The Armarium",
        subtitle="Every book in the saga, held or unassigned",
        section=ARMARIUM_SECTION,
        gives="book",
        noun="book",
        nouns="books",
        heading="Books",
        icon="library",
        items=_books,
        holder=_book_holder,
        kind=_book_type,
        kinds=BOOK_TYPES,
        columns=("Name", "Type", "Subject", "Holder"),
        cells=_book_cells,
        details=bk.detail_text,
        caps=(30, 14, 18, 0),
        empty="No books yet: Add makes one with no holder.",
    ),
    CUSTODIA: Store(
        key=CUSTODIA,
        title="The Custodia Mirabilium",
        subtitle="The keeping of wonders: every enchanted device, held or unassigned",
        section=CUSTODIA_SECTION,
        gives="device",
        noun="enchanted device",
        nouns="enchanted devices",
        heading="Enchanted Devices",
        icon="enchanted_item",
        items=_devices,
        holder=_device_holder,
        kind=device_type,
        kinds=DEVICE_TYPE_WORDS,
        columns=("Name", "Type", "Effect", "Holder"),
        cells=_device_cells,
        details=_device_details,
        caps=(28, 9, 28, 0),
        empty="No enchanted devices yet: Add makes one with no holder.",
    ),
}

#: Each store by its list section's id.
BY_SECTION: dict[str, Store] = {store.section: store for store in STORES.values()}


# -- holders --


def holder_value(holder: Holder | None) -> str:
    """A holder as the forms' "kind:id" ("" for none)."""
    if holder is None:
        return ""
    return bk.owner_value(vis.kind_of(holder), holder.id)


def holder_label(holder: Holder) -> str:
    """ "Covenant: Fengheld", "Laboratory: Tower", "Leandro (magus)"."""
    if isinstance(holder, Covenant):
        return f"Covenant: {holder.name}"
    if isinstance(holder, Laboratory):
        return f"Laboratory: {holder.name}"
    return f"{holder.name} ({holder.type})"


def unassigned(saga: Saga, store: Store) -> list[Any]:
    """The store's items nobody holds, in list order."""
    return [item for item in store.items(saga) if store.holder(saga, item) is None]


# -- what a front-end shows --


def title(saga: Saga, store: Store) -> str:
    """The list's title, counting all the store holds: "Books (12)" (the
    filter bar counts those listed: page_lists)."""
    return f"{store.heading} ({len(store.items(saga))})"


def grid(saga: Saga, store: Store, listed: Sequence[Any]) -> Grid:
    """The items `listed` as a list's columns; each row's key is its
    index in `listed`."""
    return Grid(
        list(store.columns),
        [store.cells(saga, item) for item in listed],
        list(range(len(listed))),
        store.empty,
        caps=list(store.caps),
        stretch=0,
    )


def card_facts(saga: Saga, store: Store) -> list[Fact]:
    """A store's card on the saga page: how many it holds, how many of
    them are held and how many are unassigned."""
    every = len(store.items(saga))
    loose = len(unassigned(saga, store))
    return [
        Fact(store.heading, str(every)),
        Fact("Held", str(every - loose)),
        Fact(UNASSIGNED_WORDS, str(loose)),
    ]


def holder_fact(saga: Saga, store: Store, item: Any) -> Fact:
    """Who holds the item, as a fact whose name opens the holder."""
    holder = store.holder(saga, item)
    found = ref(holder) if holder is not None else None
    return Fact(
        "Holder", holder_name(holder), refs=(found,) if found is not None else ()
    )


def details(saga: Saga, store: Store, item: Any | None) -> str:
    """The details panel for `item` (markup); a hint with none chosen."""
    if item is None:
        article = "an" if store.noun[:1] in "aeiou" else "a"
        return f"[$label]Choose {article} {escape(store.noun)} to see its details.[/]"
    return store.details(saga, item)


def subtitle(saga: Saga, store: Store, item: Any) -> str:
    """The inspector's line under the item's name: its type and holder."""
    return f"{store.kind(item)}  ·  {holder_name(store.holder(saga, item))}"
