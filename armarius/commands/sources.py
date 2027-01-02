"""The saga's own sources, as Commands: a Content pack is brought in, and what
it brought is put in or out of play."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Collection, Iterable
from dataclasses import asdict, dataclass, field, replace

from .. import catalog as catalog_queries
from ..catalog import (
    CONFLICT_CHOICES,
    ConflictChoice,
    MagicalTradition,
    ReadEvent,
)
from ..records import (
    MAX_ID_LENGTH,
    MAX_PACK_NAME_LENGTH,
    Character,
    SagaSource,
    SourceEntry,
)
from ..rules import switch_tradition
from ..seats import as_read_by
from .command import Change, Command, RecordsRead, Refusal


def called(sources: Iterable[SagaSource], source_id: str) -> SagaSource:
    """Refusal if the saga, which has `sources`, has no such one."""
    for source in sources:
        if source.id == source_id:
            return source
    raise Refusal("The saga no longer has that source.")


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceCommand(Command):
    """Any change to the saga's own sources. It says how the source is to be
    rather than flipping it, so it needs no version."""

    line_kind = "saga"
    read: RecordsRead = field(default_factory=lambda: RecordsRead({}))


@dataclass(frozen=True, slots=True, kw_only=True)
class UsedSource:
    """Another source that a pack's entries name entries of, as whoever asked saw
    it: their ids hold its prefix."""

    id: str
    prefix: str

    @classmethod
    def of(cls, source: SagaSource) -> UsedSource:
        return cls(id=source.id, prefix=source.prefix)


@dataclass(frozen=True, slots=True, kw_only=True)
class AddSource(SourceCommand):
    """Copy a Content pack's entries into the saga as a source, in play."""

    #: The pack's own name.
    prefix: str
    abbreviation: str
    #: Empty for one known by its abbreviation alone.
    title: str
    entries: tuple[SourceEntry, ...]
    #: The lasting id of the source it is a copy of; empty for a pack's folder,
    #: which has none, for the writer to give it one.
    lasting_id: str = ""
    #: Each other source its entries name entries of.
    uses: tuple[UsedSource, ...] = ()

    def apply(self, change: Change) -> str:
        sources = change.saga.saga_sources()
        if self.lasting_id and any(s.id == self.lasting_id for s in sources):
            raise Refusal("The saga already has a copy of that source.")
        _refuse_if_moved(self.uses, sources)
        if any(source.prefix == self.prefix for source in sources):
            raise Refusal(f"The saga already has the pack {self.prefix}.")
        if said := catalog_queries.abbreviation_problem(self.abbreviation, sources):
            raise Refusal(said)
        if said := catalog_queries.title_problem(
            self.title, self.abbreviation, sources
        ):
            raise Refusal(said)
        added = SagaSource(
            id=self.lasting_id,
            prefix=self.prefix,
            title=self.title.strip() or self.abbreviation.strip(),
            abbreviation=self.abbreviation.strip(),
            in_play=True,
            entries=self.entries,
        )
        _refuse_without_what_it_uses(added, change)
        change.write.keep_source(added)
        return f"{added.title} was added to the saga's sources, in play."


def plain_name(names: tuple[str, ...], otherwise: str) -> str:
    """A plain id made from the first of `names` that has a letter or digit an id
    may have, or `otherwise`."""
    plain = (unicodedata.normalize("NFKD", name).casefold() for name in names)
    slugs = (
        re.sub(r"[^a-z0-9]+", "_", re.sub(r"[\u0300-\u036f]", "", each)).strip("_")
        for each in plain
    )
    return next(filter(None, slugs), otherwise)


def untaken(wanted: str, taken: Collection[str], most: int) -> str:
    """The id `wanted`, numbered if it is among `taken`, and at most `most`
    characters long."""
    found, at = wanted[:most], 1
    while found in taken:
        at += 1
        end = f"_{at}"
        found = wanted[: most - len(end)] + end
    return found


def new_source(abbreviation: str, title: str, change: Change) -> SagaSource:
    """A source with no entries, in play, under a prefix nothing else has.
    Refusal if it can't be cited by `abbreviation`."""
    sources = change.saga.saga_sources()
    if said := catalog_queries.abbreviation_problem(abbreviation, sources):
        raise Refusal(said)
    if said := catalog_queries.title_problem(title, abbreviation, sources):
        raise Refusal(said)
    abbreviation, title = abbreviation.strip(), title.strip()
    taken = {source.prefix for source in sources} | change.catalog.packs.keys()
    name = plain_name((title, abbreviation), "source")
    return SagaSource(
        id="",
        prefix=untaken(name, taken, MAX_PACK_NAME_LENGTH),
        title=title or abbreviation,
        abbreviation=abbreviation,
        in_play=True,
        entries=(),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddEmptySource(SourceCommand):
    """Add a source with no entries, in play. The writer gives it a prefix."""

    abbreviation: str
    #: Empty for one known by its abbreviation alone.
    title: str

    def apply(self, change: Change) -> str:
        added = new_source(self.abbreviation, self.title, change)
        change.write.keep_source(added)
        return f"{added.title} was added to the saga's sources, in play."


@dataclass(frozen=True, slots=True, kw_only=True)
class AddEventsSource(SourceCommand):
    """Add a source holding `events`, in play. The writer gives it a prefix and
    each event an id of its own, as several may have one name."""

    abbreviation: str
    #: Empty for one known by its abbreviation alone.
    title: str
    events: tuple[ReadEvent, ...]

    def apply(self, change: Change) -> str:
        added = new_source(self.abbreviation, self.title, change)
        taken: set[str] = set()
        entries: list[SourceEntry] = []
        for event in self.events:
            name = plain_name((event.name,), "event")
            entry_id = untaken(f"{added.prefix}:{name}", taken, MAX_ID_LENGTH)
            taken.add(entry_id)
            entries.append(_event_entry(entry_id, event, added.title))
        change.write.keep_source(replace(added, entries=tuple(entries)))
        return f"{added.title} was added to the saga's sources, in play."


def _event_entry(entry_id: str, event: ReadEvent, book: str) -> SourceEntry:
    """`event` as a pack's file would write it."""
    recurs = {
        key: value
        for key, value in asdict(event.recurrence).items()
        if value is not None
    }
    written = {
        "id": entry_id,
        "kind": "event",
        "name": event.name,
        "day_kind": event.day_kind,
        **recurs,
        "book": book,
        "verified": False,
    }
    text = json.dumps(written, ensure_ascii=False, allow_nan=False)
    return SourceEntry(id=entry_id, entry=text, delivered=text)


@dataclass(frozen=True, slots=True, kw_only=True)
class EditSource(SourceCommand):
    """Give the source another abbreviation and title. Its entries that cite it
    by its title cite the new one."""

    source_id: str
    #: The abbreviation and title whoever asked saw, for them to be asked again
    #: if they have changed.
    instead_of: tuple[str, str]
    abbreviation: str
    #: Empty for one known by its abbreviation alone.
    title: str

    def apply(self, change: Change) -> str:
        sources = change.saga.saga_sources()
        source = called(sources, self.source_id)
        if why := catalog_queries.problem_of(source, change.catalog):
            raise Refusal(
                f"{source.title} can't be edited while it doesn't pass this "
                f"version's checks.\n\n{why}"
            )
        if (source.abbreviation, source.title) != self.instead_of:
            raise Refusal(f"{source.title} has changed since. Look it over again.")
        if said := catalog_queries.abbreviation_problem(
            self.abbreviation, sources, source
        ):
            raise Refusal(said)
        if said := catalog_queries.title_problem(
            self.title, self.abbreviation, sources, source
        ):
            raise Refusal(said)
        abbreviation = self.abbreviation.strip()
        title = self.title.strip() or abbreviation
        edited = replace(
            source,
            abbreviation=abbreviation,
            title=title,
            entries=tuple(
                catalog_queries.with_book(entry, source.title, title)
                for entry in source.entries
            ),
        )
        if edited != source:
            change.write.keep_source(edited)
        return (
            f"The source {source.title} ({source.abbreviation}) was saved as "
            f"{title} ({abbreviation})."
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceSnapshot:
    """The parts of a Saga source whose concurrent edit makes a queued
    `ReplaceSource` stale."""

    entries: tuple[SourceEntry, ...]
    deleted_ids: tuple[str, ...]
    abbreviation: str
    title: str

    @classmethod
    def of(cls, source: SagaSource) -> SourceSnapshot:
        return cls(
            entries=source.entries,
            deleted_ids=source.deleted_ids,
            abbreviation=source.abbreviation,
            title=source.title,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchSource(SourceCommand):
    """Have the source `in_play` or not from now on."""

    source_id: str
    in_play: bool

    def apply(self, change: Change) -> str:
        source = called(change.saga.saga_sources(), self.source_id)
        if source.in_play != self.in_play:
            if self.in_play:
                _refuse_without_what_it_uses(source, change)
                if why := catalog_queries.problem_of(source, change.catalog):
                    raise Refusal(why)
            else:
                _refuse_if_used(source, change, "disabled")
            change.write.keep_source(replace(source, in_play=self.in_play))
        elif self.in_play and (
            why := catalog_queries.problem_of(source, change.catalog)
        ):
            raise Refusal(why)
        return f"{source.title} was {'put in play' if self.in_play else 'disabled'}."


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaceSource(SourceCommand):
    """Apply a three-way update from a newer Content pack copy onto an existing
    source: untouched entries take updates, locally edited entries stay or
    resolve conflicts via `choices`, deleted pack ids stay deleted, entries gone
    from the pack stay as local rules, and local-only entries stay untouched."""

    source_id: str
    #: The source's state as whoever asked saw it, so any concurrent edit asks
    #: them to look it over again.
    instead_of: SourceSnapshot
    entries: tuple[SourceEntry, ...]
    #: Per-conflict choices, each `(entry_id, "saga" | "pack")`.
    choices: tuple[tuple[str, ConflictChoice], ...] = ()
    #: Whether the copy has this source's lasting id, not only its pack's name.
    same_source: bool = False
    #: As `AddSource.uses`.
    uses: tuple[UsedSource, ...] = ()

    def apply(self, change: Change) -> str:
        sources = change.saga.saga_sources()
        source = called(sources, self.source_id)
        if SourceSnapshot.of(source) != self.instead_of:
            raise Refusal(f"{source.title} has changed since. Look it over again.")
        _refuse_if_moved(self.uses, sources)
        _check_incoming_entries(source, self.entries)
        choice_map = _validated_choices(self.choices)
        held = held_from(source, change)
        now = catalog_queries.replacement(
            source,
            self.entries,
            catalog_queries.copies_held(held),
            choice_map,
            same_source=self.same_source,
        )
        if why := catalog_queries.collision_message(source, now.collisions):
            raise Refusal(why)
        conflict_ids = {conflict.saga.id for conflict in now.conflicts}
        if choice_map.keys() != conflict_ids:
            raise Refusal(
                "Choose whether to keep the saga's copy or take the pack's for "
                "each conflicting House rule."
            )
        unfit = catalog_queries.unfit_holdings(now, held)
        lines = catalog_queries.told_of(
            unfit, change.catalog, lambda who: as_read_by(change.viewer, who)
        )
        if why := catalog_queries.unfit_message(lines):
            raise Refusal(why)
        others = [s for s in sources if s.id != source.id]
        updated = replace(source, entries=now.entries)
        if why := catalog_queries.problem_beside(updated, others, change.catalog):
            raise Refusal(why)
        if updated != source:
            change.write.keep_source(updated)
        return f"{source.title} was replaced by a newer copy of its pack."


def _refuse_if_moved(
    uses: tuple[UsedSource, ...], sources: Collection[SagaSource]
) -> None:
    """Refusal if a source in `uses` has gone or goes by another prefix: the
    entries would name someone else's."""
    if not {*uses} <= {UsedSource.of(source) for source in sources}:
        raise Refusal("A source it uses has changed since. Import the file again.")


def _check_incoming_entries(
    source: SagaSource, entries: tuple[SourceEntry, ...]
) -> None:
    prefix = f"{source.prefix}:"
    seen: set[str] = set()
    for entry in entries:
        if entry.id in seen:
            raise Refusal("The pack lists the same entry id twice.")
        seen.add(entry.id)
        if not entry.id.startswith(prefix):
            raise Refusal(
                f"Every entry of {source.title} must start with {source.prefix}:."
            )


def _validated_choices(
    choices: tuple[tuple[str, ConflictChoice], ...],
) -> dict[str, ConflictChoice]:
    seen: dict[str, ConflictChoice] = {}
    for entry_id, pick in choices:
        if entry_id in seen:
            raise Refusal("Each conflict may only be answered once.")
        if pick not in CONFLICT_CHOICES:
            raise Refusal("Choose whether to keep the saga's copy or take the pack's.")
        seen[entry_id] = pick
    return seen


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveSource(SourceCommand):
    """Take the source and its entries out of the saga, and forget which of its
    traditions were switched off, for another source to have its prefix."""

    source_id: str

    def apply(self, change: Change) -> str:
        source = called(change.saga.saga_sources(), self.source_id)
        held = held_from(source, change)
        if held:
            lines = catalog_queries.told_of(
                held, change.catalog, lambda who: as_read_by(change.viewer, who)
            )
            who = catalog_queries.bulleted(lines)
            raise Refusal(
                f"{source.title} can't be removed while a character has an entry "
                f"from it.\n\n{who}\n\nTake the entry off them first, or disable the "
                "source instead."
            )
        _refuse_if_used(source, change, "removed")
        change.write.remove_source(source.id)
        info = change.saga.info()
        left = tuple(
            each
            for each in info.unoffered_traditions
            if not each.startswith(f"{source.prefix}:")
        )
        if left != info.unoffered_traditions:
            change.write.set_info(replace(info, unoffered_traditions=left))
        return f"{source.title} was removed from the saga's sources."


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchTradition(SourceCommand):
    """Offer or switch off a magical tradition in pickers for the saga.
    Existing members keep it and stay checked."""

    tradition_id: str
    offered: bool

    def apply(self, change: Change) -> str:
        entry = change.catalog.get(self.tradition_id)
        if not isinstance(entry, MagicalTradition):
            raise Refusal("The catalog has no such magical tradition.")
        info = change.saga.info()
        after = switch_tradition(info, self.tradition_id, offered=self.offered)
        if after != info:
            change.write.set_info(after)
        state = "offered" if self.offered else "switched off"
        return f"{entry.label()} was {state} for the saga."


def held_from(source: SagaSource, change: Change) -> list[catalog_queries.Holding]:
    everyone = (stored.record for stored in change.saga.find(Character))
    return catalog_queries.holders(everyone, source, change.catalog)


def _refuse_without_what_it_uses(source: SagaSource, change: Change) -> None:
    if why := catalog_queries.lacking(
        source, change.saga.saga_sources(), change.catalog
    ):
        raise Refusal(why)


def _refuse_if_used(source: SagaSource, change: Change, done: str) -> None:
    """Refusal if another source in play has entries that need `source`'s."""
    for user in catalog_queries.users_of(
        source, change.saga.saga_sources(), change.catalog
    ):
        raise Refusal(
            f"{source.title} can't be {done} while {user.title} is in play, because "
            f"{user.title} uses entries from it.\n\nDisable {user.title} first."
        )
