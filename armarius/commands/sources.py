"""The saga's own sources, as Commands: a Content pack is brought in, and what
it brought is put in or out of play."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import ClassVar, Final

from ..catalog import BOOK_CODES, Catalog, replacement, titled, used_by, users_of
from ..markup import BULLET
from ..records import UNNAMED, Character, SagaSource, SourceEntry
from ..seats import Viewer, can_read
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal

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


def held_by(character: Character, source: SagaSource) -> tuple[SourceEntry, ...]:
    """The entries of `source` that `character` has, wherever on them it is. What
    someone wrote about them is no entry of theirs, whatever it says."""
    having = (
        character.house,
        character.mythic_kind,
        character.abilities,
        character.creation_ledger,
        character.spells,
        character.virtues_and_flaws,
        character.reputations,
    )
    ids = frozenset(_words_of(having))
    return tuple(entry for entry in source.entries if entry.id in ids)


def _words_of(kept: object) -> Iterator[str]:
    if isinstance(kept, str):
        yield kept
    elif isinstance(kept, tuple):
        for each in kept:  # pyright: ignore[reportUnknownVariableType]
            yield from _words_of(each)  # pyright: ignore[reportUnknownArgumentType]
    elif is_dataclass(kept):
        for each in fields(kept):
            yield from _words_of(getattr(kept, each.name))


Holding = tuple[Character, tuple[SourceEntry, ...]]


def holders(characters: Iterable[Character], source: SagaSource) -> list[Holding]:
    """Those of `characters` with an entry of `source`, and which."""
    having = [(character, held_by(character, source)) for character in characters]
    return [each for each in having if each[1]]


def has_what(holding: Holding) -> str:
    """As "Alys: Marsh-Born"."""
    character, entries = holding
    names = ", ".join(titled(entry)[1] for entry in entries)
    return f"{character.name or UNNAMED}: {names}"


def who_has_what(held: Collection[Holding], viewer: Viewer) -> tuple[str, ...]:
    """A line for each of `held`, as `viewer` may be told: a character they may
    not know of is not named."""
    known = [each for each in held if can_read(viewer, each[0])]
    hidden = [HIDDEN_HOLDER] if len(known) < len(held) else []
    return (*map(has_what, known), *hidden)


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
    """Have a Content pack's entries in place of those it brought before. One a
    character has stays, whatever the pack has now."""

    source_id: str
    #: The source's entries as whoever asked saw them, for them to be asked
    #: again if they have changed.
    instead_of: tuple[SourceEntry, ...]
    entries: tuple[SourceEntry, ...]

    def apply(self, change: Change) -> str:
        source = source_called(change.saga, self.source_id)
        if source.entries != self.instead_of:
            raise Refusal(f"{source.title} has changed since. Look it over again.")
        held = _held(source, change)
        ids = {entry.id for _, entries in held for entry in entries}
        now = replacement(source, self.entries, ids)
        if now.unfit:
            raise Refusal(
                "The pack's copy is another kind of entry now, or asks for other "
                "choices, than one a character has.\n\n"
                + _named(_held(replace(source, entries=now.unfit), change), change)
                + "\n\nTake the entry off them first."
            )
        source = replace(source, entries=now.entries)
        if source.in_play:
            refuse_without_what_it_uses(source, change)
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
            raise Refusal(
                f"{source.title} can't be removed while a character has an entry "
                f"from it.\n\n{_named(held, change)}\n\nTake the entry off them "
                "first, or disable the source instead."
            )
        refuse_if_used(source, change, "removed")
        change.write.remove_source(source.id)
        return f"{source.title} was removed from the saga's sources."


def _held(source: SagaSource, change: Change) -> list[Holding]:
    everyone = (stored.record for stored in change.saga.find(Character))
    return holders(everyone, source)


def _named(held: list[Holding], change: Change) -> str:
    return bulleted(who_has_what(held, change.viewer))


def unfit(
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
    return next(
        (
            out.problem
            for out in now.out_of_play
            if out.problem and out.source_id in (meant - already) | (meant & {*changed})
        ),
        "",
    )


def problem_of(source: SagaSource, catalog: Catalog) -> str:
    """Why `source` doesn't pass this version's checks, or nothing if it does."""
    return next(
        (out.problem for out in catalog.out_of_play if out.source_id == source.id), ""
    )


def lacking(source: SagaSource, sources: Iterable[SagaSource]) -> str:
    """Why `source` can't be in play if its entries need those of one of
    `sources` that is disabled, or nothing if they don't."""
    for used in used_by(source, sources):
        if not used.in_play:
            return (
                f"{source.title} can't be put in play while {used.title} is "
                f"disabled, because it uses entries from it.\n\nPut {used.title} in "
                "play first."
            )
    return ""


def refuse_without_what_it_uses(source: SagaSource, change: Change) -> None:
    if why := lacking(source, change.saga.saga_sources()):
        raise Refusal(why)


def refuse_if_used(source: SagaSource, change: Change, done: str) -> None:
    """Refusal if another source in play has entries that need `source`'s."""
    for user in users_of(source, change.saga.saga_sources()):
        raise Refusal(
            f"{source.title} can't be {done} while {user.title} is in play, because "
            f"{user.title} uses entries from it.\n\nDisable {user.title} first."
        )
