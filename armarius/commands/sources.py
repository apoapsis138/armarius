"""The saga's own sources, as Commands: a Content pack is brought in, and what
it brought is put in or out of play."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import ClassVar, Final

from ..catalog import (
    BOOK_CODES,
    Catalog,
    Copies,
    Replacement,
    problem_if_played,
    replacement,
    saga_catalog,
    titled,
    used_by,
    users_of,
)
from ..markup import BULLET
from ..records import UNNAMED, Character, CreationSpend, SagaSource, SourceEntry
from ..seats import Viewer, can_read
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal
from .edits import catalog_ids

#: What stands for a character whoever asked may not know of.
HIDDEN_HOLDER: Final = "A character another storyguide runs"
#: The most lines of a list a notice or a box has room for.
MOST_LINES: Final = 12


def abbreviation_problem(abbreviation: str, sources: tuple[SagaSource, ...]) -> str:
    """Why a new source can't be cited by `abbreviation`, or nothing if it can."""
    asked = abbreviation.strip()
    if not asked:
        return "Give the source an abbreviation."
    if ";" in asked:
        return "An abbreviation can't contain ';'."
    if asked.casefold() in {code.casefold() for code in BOOK_CODES.values()}:
        return f"{asked} is already a book's abbreviation."
    if asked.casefold() in {source.abbreviation.casefold() for source in sources}:
        return f"The saga already has a source called {asked}."
    return ""


def held_by(
    character: Character, source: SagaSource, catalog: Catalog
) -> tuple[SourceEntry, ...]:
    """The entries of `source` that `character` has, wherever on them it is. What
    someone wrote about them is no entry of theirs, whatever it says."""
    ids = frozenset(_ids_on(character, catalog))
    return tuple(entry for entry in source.entries if entry.id in ids)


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


Holding = tuple[Character, tuple[SourceEntry, ...]]


def holders(
    characters: Iterable[Character], source: SagaSource, catalog: Catalog
) -> list[Holding]:
    """Those of `characters` with an entry of `source`, and which."""
    having = [(each, held_by(each, source, catalog)) for each in characters]
    return [each for each in having if each[1]]


def copies_held(held: Iterable[Holding]) -> Mapping[str, Collection[Copies]]:
    """Each entry in `held`, with the copies of it every character there has."""
    copies: dict[str, list[Copies]] = {}
    for character, entries in held:
        for entry in entries:
            taken = (t for t in character.virtues_and_flaws if t.id == entry.id)
            copies.setdefault(entry.id, []).append(tuple(taken))
    return copies


def holder(holding: Holding) -> str:
    return holding[0].name or UNNAMED


def has_what(holding: Holding) -> str:
    """As "Alys: Marsh-Born"."""
    names = ", ".join(titled(entry)[1] for entry in holding[1])
    return f"{holder(holding)}: {names}"


def told_of(
    held: Collection[Holding],
    viewer: Viewer,
    says: Callable[[Holding], str] = has_what,
) -> tuple[str, ...]:
    """What `says` has of each of `held`, as `viewer` may be told: a character
    they may not know of is not named."""
    known = [each for each in held if can_read(viewer, each[0])]
    hidden = [HIDDEN_HOLDER] if len(known) < len(held) else []
    return (*map(says, known), *hidden)


def bulleted(lines: Sequence[str], most: int = MOST_LINES) -> str:
    """`lines` as a list, the first `most` of a long one and how many more."""
    left = len(lines) - most
    shown = lines if left <= 0 else (*lines[:most], f"and {left} more")
    return "\n".join(f"{BULLET} {line}" for line in shown)


def source_called(saga: SagaReads, source_id: str) -> SagaSource:
    """Refusal if the saga has no such source."""
    for source in saga.saga_sources():
        if source.id == source_id:
            return source
    raise Refusal("The saga no longer has that source.")


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceCommand(Command):
    """Any change to the saga's own sources. It says how the source is to be
    rather than flipping it, so it needs no version."""

    discloses: ClassVar[bool] = True
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))


@dataclass(frozen=True, slots=True, kw_only=True)
class AddSource(SourceCommand):
    """Copy a Content pack's entries into the saga as a source, in play."""

    #: The pack's own name.
    prefix: str
    abbreviation: str
    #: Empty for one known by its abbreviation alone.
    title: str
    entries: tuple[SourceEntry, ...]

    def apply(self, change: Change) -> str:
        sources = change.saga.saga_sources()
        if any(source.prefix == self.prefix for source in sources):
            raise Refusal(f"The saga already has the pack {self.prefix}.")
        if said := abbreviation_problem(self.abbreviation, sources):
            raise Refusal(said)
        added = SagaSource(
            id="",
            prefix=self.prefix,
            title=self.title.strip() or self.abbreviation.strip(),
            abbreviation=self.abbreviation.strip(),
            in_play=True,
            entries=self.entries,
        )
        refuse_without_what_it_uses(added, change)
        change.write.keep_source(added)
        return f"{added.title} was added to the saga's sources, in play."


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchSource(SourceCommand):
    """Have the source `in_play` or not from now on."""

    source_id: str
    in_play: bool

    def apply(self, change: Change) -> str:
        source = source_called(change.saga, self.source_id)
        if source.in_play != self.in_play:
            if self.in_play:
                refuse_without_what_it_uses(source, change)
            else:
                refuse_if_used(source, change, "disabled")
            change.write.keep_source(replace(source, in_play=self.in_play))
        elif self.in_play and (why := problem_of(source, change.catalog)):
            raise Refusal(why)
        return f"{source.title} was {'put in play' if self.in_play else 'disabled'}."


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaceSource(SourceCommand):
    """Have a Content pack's entries in place of those it brought before. One the
    pack has no more stays as it was while a character has it, or something they
    have needs it."""

    source_id: str
    #: The source's entries as whoever asked saw them, for them to be asked
    #: again if they have changed.
    instead_of: tuple[SourceEntry, ...]
    entries: tuple[SourceEntry, ...]
    #: The ids of those that stay though the pack has them no more, as whoever
    #: asked was told, for the same reason.
    keeping: tuple[str, ...]

    def apply(self, change: Change) -> str:
        source = source_called(change.saga, self.source_id)
        held = _held(source, change)
        now = replacement(source, self.entries, copies_held(held), change.catalog)
        if why := no_longer_fits(now, held, change.viewer):
            raise Refusal(why)
        if (source.entries, tuple(entry.id for entry in now.kept)) != (
            self.instead_of,
            self.keeping,
        ):
            raise Refusal(f"{source.title} has changed since. Look it over again.")
        others = [s for s in change.saga.saga_sources() if s.id != source.id]
        source = replace(source, entries=now.entries)
        if why := problem_beside(source, others, change.catalog):
            raise Refusal(why)
        change.write.keep_source(source)
        return f"{source.title} was replaced by a newer copy of its pack."


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveSource(SourceCommand):
    """Take the source and its entries out of the saga."""

    source_id: str

    def apply(self, change: Change) -> str:
        source = source_called(change.saga, self.source_id)
        held = _held(source, change)
        if held:
            who = bulleted(told_of(held, change.viewer))
            raise Refusal(
                f"{source.title} can't be removed while a character has an entry "
                f"from it.\n\n{who}\n\nTake the entry off them first, or disable the "
                "source instead."
            )
        refuse_if_used(source, change, "removed")
        change.write.remove_source(source.id)
        return f"{source.title} was removed from the saga's sources."


def _held(source: SagaSource, change: Change) -> list[Holding]:
    everyone = (stored.record for stored in change.saga.find(Character))
    return holders(everyone, source, change.catalog)


def no_longer_fits(now: Replacement, held: Iterable[Holding], viewer: Viewer) -> str:
    """Why `now` can't be made of a source while `held` is, or nothing if it can."""
    ids = {entry.id for entry in now.unfit}
    having = [(who, tuple(e for e in entries if e.id in ids)) for who, entries in held]
    lines = told_of([each for each in having if each[1]], viewer)
    return (
        "The pack's copy is another kind of entry now, asks for other choices or "
        f"may be had fewer times, than one a character has.\n\n{bulleted(lines)}"
        "\n\nTake the entry off them first."
        if lines
        else ""
    )


def problem_beside(
    source: SagaSource, others: Sequence[SagaSource], catalog: Catalog
) -> str:
    """Why the saga, now played by `catalog`, can't have `source` as it is given
    beside `others`, or nothing if it can. One that is disabled must be fit to
    be put in play too."""
    if source.in_play and (why := lacking(source, others, catalog)):
        return why
    every = (*others, source)
    books = catalog.without({each.prefix for each in every})
    if not source.in_play:
        return problem_if_played(source, others, books)
    return catalog_problem(saga_catalog(books, every), catalog, every, {source.id})


def catalog_problem(
    now: Catalog,
    before: Catalog,
    sources: Iterable[SagaSource],
    changed: Collection[str],
) -> str:
    """Why `now` can't take the place of `before`, or nothing if it can: a
    source of those `changed`, or one that passed the checks `before`, is meant
    to be in play and doesn't pass. One that already didn't is no reason to
    refuse another."""
    already = {out.source_id for out in before.out_of_play if out.problem}
    meant = {source.id for source in sources if source.in_play}
    for out in now.out_of_play:
        if out.problem and out.source_id in changed and out.source_id in meant:
            return out.problem
    for out in now.out_of_play:
        if out.problem and out.source_id in meant - already:
            return f"{out.title} couldn't stay in play.\n\n{out.problem}"
    return ""


def problem_of(source: SagaSource, catalog: Catalog) -> str:
    """Why `source` doesn't pass this version's checks, or nothing if it does."""
    return next(
        (out.problem for out in catalog.out_of_play if out.source_id == source.id), ""
    )


def lacking(source: SagaSource, sources: Iterable[SagaSource], catalog: Catalog) -> str:
    """Why `source` can't be in play if its entries need those of one of
    `sources` that is disabled, or nothing if they don't."""
    for used in used_by(source, sources, catalog):
        if not used.in_play:
            return (
                f"{source.title} can't be put in play while {used.title} is "
                f"disabled, because it uses entries from it.\n\nPut {used.title} in "
                "play first."
            )
    return ""


def refuse_without_what_it_uses(source: SagaSource, change: Change) -> None:
    if why := lacking(source, change.saga.saga_sources(), change.catalog):
        raise Refusal(why)


def refuse_if_used(source: SagaSource, change: Change, done: str) -> None:
    """Refusal if another source in play has entries that need `source`'s."""
    for user in users_of(source, change.saga.saga_sources(), change.catalog):
        raise Refusal(
            f"{source.title} can't be {done} while {user.title} is in play, because "
            f"{user.title} uses entries from it.\n\nDisable {user.title} first."
        )
