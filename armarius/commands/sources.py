"""The saga's own sources, as Commands: a Content pack is brought in, and what
it brought is put in or out of play."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import ClassVar

from ..catalog import BOOK_CODES, Catalog, replacement, titled, used_by, users_of
from ..records import Character, SagaSource, SourceEntry
from ..seats import can_read
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal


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
    title: str
    entries: tuple[SourceEntry, ...]

    def apply(self, change: Change) -> str:
        sources = change.saga.saga_sources()
        if any(source.prefix == self.prefix for source in sources):
            raise Refusal(f"The saga already has the pack {self.prefix}.")
        if said := abbreviation_problem(self.abbreviation, sources):
            raise Refusal(said)
        if not self.title.strip():
            raise Refusal("Give the source a title.")
        added = SagaSource(
            id="",
            prefix=self.prefix,
            title=self.title.strip(),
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


Held = tuple[Character, tuple[SourceEntry, ...]]


def _held(source: SagaSource, change: Change) -> list[Held]:
    """Each character with an entry of `source`, and which."""
    characters = [stored.record for stored in change.saga.find(Character)]
    having = [(character, held_by(character, source)) for character in characters]
    return [each for each in having if each[1]]


def _named(held: list[Held], change: Change) -> str:
    """Who has what, to whoever asked: a character they may not know of is not
    named."""
    known = [each for each in held if can_read(change.viewer, each[0])]
    lines = [
        f"• {character.name}: {', '.join(titled(entry)[1] for entry in entries)}"
        for character, entries in known
    ]
    if len(known) < len(held):
        lines.append("• A character another storyguide runs")
    return "\n".join(lines)


def problem_of(source: SagaSource, catalog: Catalog) -> str:
    """Why `source` doesn't pass this version's checks, or nothing if it does."""
    return next(
        (out.problem for out in catalog.out_of_play if out.source_id == source.id), ""
    )


def refuse_without_what_it_uses(source: SagaSource, change: Change) -> None:
    """Refusal if `source`'s entries need those of a source out of play."""
    for used in used_by(source, change.saga.saga_sources()):
        if not used.in_play:
            raise Refusal(
                f"{source.title} can't be put in play while {used.title} is "
                f"disabled, because it uses entries from it.\n\nPut {used.title} in "
                "play first."
            )


def refuse_if_used(source: SagaSource, change: Change, done: str) -> None:
    """Refusal if another source in play has entries that need `source`'s."""
    for user in users_of(source, change.saga.saga_sources()):
        raise Refusal(
            f"{source.title} can't be {done} while {user.title} is in play, because "
            f"{user.title} uses entries from it.\n\nDisable {user.title} first."
        )
