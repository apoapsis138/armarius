"""The corrected magi offer: the shipped content packs now build the magi
a book prints no stat block for by the creation rules, so a saga that
imported one before holds a copy the packs no longer make. Opening such
a saga offers, once, to swap each for the corrected magus.

A saga's copy is one of those when its Biography still says the pack
generated it (packs.NO_STAT_BLOCK, after the book's title) and it has no
creation records, which every corrected magus has; it is found in the
shipped pack of that book by name. A renamed copy isn't found, and is
left as it is.

Replacing updates the saga's copy from the pack's as updating a record
from a file does (record_update), so it keeps its id, covenant,
laboratory and players, and everything that names it still does. The
old copy is kept beside it as an ordinary character, out of the
covenant, with no players and no sigils.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import packs, record_update, sourcebooks, storage, transfer
from .models import Character, Saga

#: This offer's number: the saga keeps the one it answered
#: (Saga.corrected_magi_answered), so a later correction asks again.
OFFER = 1
#: Added to the name of the old copy a Replace keeps.
BEFORE = " (before correction)"


@dataclass(frozen=True)
class Corrected:
    """A saga's copy of a generated magus and the pack that corrects it."""

    character: Character
    #: The title of the book the pack comes from.
    book: str
    #: The shipped pack's data (transfer.read).
    pack: dict[str, Any]


def _book(character: Character) -> str | None:
    """The book a pack generated `character` from before the correction,
    or None if it isn't such a copy."""
    title, found, _ = character.description.biography.partition(packs.NO_STAT_BLOCK)
    if not found or character.creation_xp or "\n" in title:
        return None
    return title


def offered(saga: Saga, folder: Path = packs.SHIPPED_DIR) -> list[Corrected]:
    """The saga's copies of magi the shipped packs in `folder` now build
    corrected, in the order the packs and the saga list them; none once
    the saga has answered this offer."""
    if saga.corrected_magi_answered >= OFFER:
        return []
    wanted = {id(c): (c, book) for c in saga.characters if (book := _book(c))}
    if not wanted:
        return []
    books = {book for _, book in wanted.values()}
    found: list[Corrected] = []
    for path in sorted(folder.glob(f"*{transfer.SUFFIX}")):
        data = transfer.read(path)
        book = sourcebooks.title_of(str(data.get("book") or ""))
        if book not in books:
            continue
        names = _generated_names(data)
        found += [
            Corrected(character, book, data)
            for character, of in wanted.values()
            if of == book and character.name in names
        ]
    return found


def _generated_names(data: dict[str, Any]) -> set[str]:
    generated = data.get(packs.GENERATED) or {}
    return {c["name"] for c in data["saga"]["characters"] if c["id"] in generated}


def decline(saga: Saga) -> None:
    """Don't ask again: the saga has answered the offer."""
    saga.corrected_magi_answered = OFFER


def replace(saga: Saga, chosen: Sequence[Corrected]) -> list[Character]:
    """Swap each chosen copy for the corrected magus, keeping the old copy
    aside, and mark the offer answered (the caller saves the saga). The
    old copies kept."""
    old = [_replace(saga, corrected) for corrected in chosen]
    decline(saga)
    return old


def drop(saga: Saga, old: Sequence[Character]) -> None:
    """Delete the `old` copies a replace kept: nothing names them."""
    gone = {c.id for c in old}
    saga.characters = [c for c in saga.characters if c.id not in gone]


def _replace(saga: Saga, corrected: Corrected) -> Character:
    record = corrected.character
    old = copy.deepcopy(record)
    pack_saga = Saga.from_dict(corrected.pack["saga"])
    fresh = next(
        c
        for c in pack_saga.characters
        if c.name == record.name and c.id in corrected.pack[packs.GENERATED]
    )
    plan = record_update.plan_update(
        saga, record, transfer.export_data(pack_saga, fresh)
    )
    record_update.apply(saga, plan)
    old.id = storage.generate_unique_id(old.name, {c.id for c in saga.characters})
    old.name += BEFORE
    old.covenant_id = None
    old.assigned_lab_id = None
    old.background.player_ids = []
    old.background.everyone_plays = False
    old.hermetic.held_sigils = []
    saga.characters.append(old)
    return old
