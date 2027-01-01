"""Who has which entries of the saga's own sources, and how that is told to
someone who may not know of them all."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from types import MappingProxyType
from typing import Final, cast

from ..markup import BULLET
from ..records import (
    UNNAMED,
    Character,
    Chosen,
    Grant,
    Kept,
    Reputation,
    SagaSource,
    SourceEntry,
)
from .contents import Catalog
from .field_roles import FIELD_ROLES
from .pack_merge import Copies, Replacement, titled

#: One character paired with the entries they hold from a source.
Holding = tuple[Character, tuple[SourceEntry, ...]]
#: What stands for a character whoever asked may not know of.
HIDDEN_HOLDER: Final = "A character another storyguide runs"
#: The most lines of a bulleted list a notice or box has room for.
MOST_LINES: Final = 12
#: What the ids under each field of a character are there as, in a refusal's
#: words.
_WHAT: Final = MappingProxyType(
    {
        "house": "House",
        "tradition_id": "Magical tradition",
        "mythic_kind": "Mythic Companion kind",
        "virtues_and_flaws": "Virtue or Flaw",
        "spells": "Spell",
        "abilities": "Ability",
        "gear": "Weapon or armor",
        "reputations": "Reputation type",
        "raw_vis": "Taint",
    }
)


def bulleted(lines: Sequence[str], most: int = MOST_LINES) -> str:
    """`lines` as a bulleted list, capped at `most` with how many remain."""
    left = len(lines) - most
    shown = lines if left <= 0 else (*lines[:most], f"and {left} more")
    return "\n".join(f"{BULLET} {line}" for line in shown)


def _record_ids(record: Kept, under: str = "") -> Iterator[tuple[str, Kept, str, str]]:
    """Each id that `FIELD_ROLES` says `record` or anything on it holds: the
    field of the outermost record it is under, the record and field that hold
    it, and the id."""
    for name, role in FIELD_ROLES[type(record)].items():
        if role == "plain":
            continue
        value: object = getattr(record, name)
        held = (
            cast("tuple[object, ...]", value) if isinstance(value, tuple) else (value,)
        )
        for each in held:
            if role == "nested" and isinstance(each, Kept):
                yield from _record_ids(each, under or name)
            elif role == "entry_id" and isinstance(each, str) and each:
                yield under or name, record, name, each


def catalog_ids(character: Character) -> Iterator[tuple[str, str]]:
    """Each catalog id on a character, after what it is there as. The creation
    ledger is left out, since no edit changes it. What is chosen may be words,
    and a replaced Reputation's type may be from a pack since gone, so neither
    is here."""
    for under, record, name, entry_id in _record_ids(character):
        if under == "creation_ledger" or isinstance(record, Chosen):
            continue
        if isinstance(record, Reputation) and name == "replaces_type":
            continue
        what = _WHAT.get(under, "entry")
        yield f"giver for this {what}" if isinstance(record, Grant) else what, entry_id


def _ids_on(character: Character, catalog: Catalog) -> Iterator[str]:
    for _, record, _, entry_id in _record_ids(character):
        if not isinstance(record, Chosen):
            yield entry_id
    for taken in character.virtues_and_flaws:
        yield from catalog.chosen_ids(taken)


def held_by(
    character: Character, source: SagaSource, catalog: Catalog
) -> tuple[SourceEntry, ...]:
    """The entries of `source` that `character` has, wherever on them it is. What
    someone wrote about them is no entry of theirs, whatever it says."""
    ids = frozenset(_ids_on(character, catalog))
    return tuple(entry for entry in source.entries if entry.id in ids)


def holders(
    characters: Iterable[Character], source: SagaSource, catalog: Catalog
) -> list[Holding]:
    """Those of `characters` with an entry of `source`, and which."""
    having = [(each, held_by(each, source, catalog)) for each in characters]
    return [each for each in having if each[1]]


def copies_held(held: Iterable[Holding]) -> Mapping[str, Collection[Copies]]:
    """Each entry in `held`, with the copies or pieces of it every character
    there has."""
    copies: dict[str, list[Copies]] = {}
    for character, entries in held:
        for entry in entries:
            taken = (t for t in character.virtues_and_flaws if t.id == entry.id)
            pieces = (p for p in character.gear if p.entry == entry.id)
            copies.setdefault(entry.id, []).append((*taken, *pieces))
    return copies


def holder(holding: Holding) -> str:
    return holding[0].name or UNNAMED


def has_what(holding: Holding) -> str:
    """As "Alys: Marsh-Born"."""
    names = ", ".join(titled(entry)[1] for entry in holding[1])
    return f"{holder(holding)}: {names}"


def _withheld(whole: Character, seen: Character) -> frozenset[str]:
    """The ids `whole` holds that are nowhere on `seen`, the same character as
    someone may read them."""
    told = {entry_id for *_, entry_id in _record_ids(seen)}
    return frozenset(i for *_, i in _record_ids(whole) if i not in told)


def told_of(
    held: Collection[Holding],
    seen: Callable[[Character], Character | None],
    says: Callable[[Holding], str] = has_what,
) -> tuple[str, ...]:
    """What `says` has of each of `held`, going only by what is told of each
    character: what `seen` makes of them, or None for one not to be known of.
    Whatever else is held, by whoever, is one anonymous entry."""
    known: list[Holding] = []
    hidden = False
    for who, entries in held:
        told = seen(who)
        withheld = frozenset[str]() if told is None else _withheld(who, told)
        left = tuple(each for each in entries if each.id not in withheld)
        hidden |= told is None or len(left) < len(entries)
        if told is not None and left:
            known.append((told, left))
    return (*map(says, known), *([HIDDEN_HOLDER] if hidden else ()))


def unfit_holdings(now: Replacement, held: Iterable[Holding]) -> list[Holding]:
    """Those of `held` that have an entry in `now.unfit`, paired with only
    those unfit entries."""
    ids = {entry.id for entry in now.unfit}
    having = [(who, tuple(e for e in entries if e.id in ids)) for who, entries in held]
    return [each for each in having if each[1]]


def unfit_message(lines: Sequence[str]) -> str:
    """Why a pack replacement can't land while characters hold unfit entries,
    or nothing when `lines` is empty."""
    return (
        "The pack's copy is another kind of entry now, asks for other choices or "
        f"may be had fewer times, than one a character has.\n\n{bulleted(lines)}"
        "\n\nTake the entry off them first."
        if lines
        else ""
    )
