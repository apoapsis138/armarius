"""Who has which entries of the saga's own sources, and how that is told to
someone who may not know of them all."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import Final

from ..markup import BULLET
from ..records import (
    UNNAMED,
    Character,
    CreationSpend,
    Grant,
    SagaSource,
    SourceEntry,
)
from .contents import Catalog
from .pack_merge import Copies, Replacement, titled

#: One character paired with the entries they hold from a source.
Holding = tuple[Character, tuple[SourceEntry, ...]]
#: What stands for a character whoever asked may not know of.
HIDDEN_HOLDER: Final = "A character another storyguide runs"
#: The most lines of a bulleted list a notice or box has room for.
MOST_LINES: Final = 12


def bulleted(lines: Sequence[str], most: int = MOST_LINES) -> str:
    """`lines` as a bulleted list, capped at `most` with how many remain."""
    left = len(lines) - most
    shown = lines if left <= 0 else (*lines[:most], f"and {left} more")
    return "\n".join(f"{BULLET} {line}" for line in shown)


def catalog_ids(character: Character) -> Iterator[tuple[str, str]]:
    """Each catalog id on a character, after what it is there as. The creation
    ledger is left out, since no edit changes it."""

    def given(what: str, grant: Grant) -> Iterator[tuple[str, str]]:
        if grant.by:
            yield f"giver for this {what}", grant.by

    if character.house is not None:
        yield "House", character.house
    if character.tradition_id is not None:
        yield "Magical tradition", character.tradition_id
    if character.mythic_kind is not None:
        yield "Mythic Companion kind", character.mythic_kind
    for what, held in (
        ("Virtue or Flaw", character.virtues_and_flaws),
        ("Spell", character.spells),
    ):
        for taken in held:
            yield what, taken.id
            if taken.grant:
                yield from given(what, taken.grant)
    for ability in character.abilities:
        yield "Ability", ability.id
        for grant in ability.grants:
            yield from given("Ability", grant)
    for piece in character.gear:
        if piece.entry is not None:
            yield "Weapon or armor", piece.entry
    for reputation in character.reputations:
        yield "Reputation type", reputation.type


def _ids_on(character: Character, catalog: Catalog) -> Iterator[str]:
    for _, held in catalog_ids(character):
        yield held
    for taken in character.virtues_and_flaws:
        yield from catalog.chosen_ids(taken)
    for reputation in character.reputations:
        yield reputation.replaces_type
    for line in character.creation_ledger:
        yield line.budget
        if isinstance(line, CreationSpend):
            yield line.target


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


def told_of(
    held: Collection[Holding],
    can_see: Callable[[Character], bool],
    says: Callable[[Holding], str] = has_what,
) -> tuple[str, ...]:
    """What `says` has of each of `held`, naming only characters `can_see`
    permits and collapsing any others into one anonymous entry."""
    known = [each for each in held if can_see(each[0])]
    hidden = [HIDDEN_HOLDER] if len(known) < len(held) else []
    return (*map(says, known), *hidden)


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
