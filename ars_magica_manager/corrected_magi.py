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
    #: The shipped pack's file.
    path: Path


@dataclass(frozen=True)
class _Pack:
    book: str
    names: frozenset[str]
    data: dict[str, Any]


#: Each shipped pack read so far, by file and the time it last changed:
#: a pack is tens of megabytes, and the offer looks each time a saga opens.
_read: dict[tuple[Path, float], _Pack] = {}


def _pack(path: Path) -> _Pack:
    key = (path, path.stat().st_mtime)
    if key not in _read:
        data = transfer.read(path)
        book = sourcebooks.title_of(str(data.get("book") or ""))
        _read[key] = _Pack(book, frozenset(_generated_names(data)), data)
    return _read[key]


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
        pack = _pack(path)
        if pack.book not in books:
            continue
        found += [
            Corrected(character, pack.book, path)
            for character, of in wanted.values()
            if of == pack.book and character.name in pack.names
        ]
    return found


def _generated_names(data: dict[str, Any]) -> set[str]:
    generated = data.get(packs.GENERATED) or {}
    characters = data["saga"].get("characters", [])
    return {c["name"] for c in characters if c["id"] in generated}


def decline(saga: Saga) -> None:
    """Don't ask again: the saga has answered the offer."""
    saga.corrected_magi_answered = OFFER


def replace(saga: Saga, chosen: Sequence[Corrected]) -> list[Character]:
    """Swap each chosen copy for the corrected magus, keeping the old copy
    aside (the caller saves the saga), and return the old copies kept.
    Every swap is planned before any is made, so one that can't be made
    changes nothing. Once none is left to offer, the offer is answered."""
    sagas: dict[Path, Saga] = {}
    plans = [(corrected, _plan(saga, corrected, sagas)) for corrected in chosen]
    old = [_apply(saga, corrected.character, plan) for corrected, plan in plans]
    if not offered(saga):
        decline(saga)
    return old


def drop(saga: Saga, old: Sequence[Character]) -> None:
    """Delete the `old` copies a replace kept: nothing names them."""
    gone = {c.id for c in old}
    saga.characters = [c for c in saga.characters if c.id not in gone]


def _plan(
    saga: Saga, corrected: Corrected, sagas: dict[Path, Saga]
) -> record_update.UpdatePlan:
    pack = _pack(corrected.path)
    if corrected.path not in sagas:
        sagas[corrected.path] = Saga.from_dict(pack.data["saga"])
    pack_saga = sagas[corrected.path]
    record = corrected.character
    generated = pack.data[packs.GENERATED]
    fresh = [
        c for c in pack_saga.characters if c.name == record.name and c.id in generated
    ]
    if not fresh:
        raise ValueError(f"{corrected.book} has no corrected {record.name}")
    return record_update.plan_update(
        saga, record, transfer.export_data(pack_saga, fresh[0])
    )


def _apply(saga: Saga, record: Character, plan: record_update.UpdatePlan) -> Character:
    old = copy.deepcopy(record)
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
