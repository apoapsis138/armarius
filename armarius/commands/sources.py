"""The saga's own sources, as Commands: a Content pack is brought in, and what
it brought is put in or out of play."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field, replace
from typing import cast

from .. import catalog as catalog_queries
from ..catalog import MagicalTradition
from ..records import (
    MAX_PACK_NAME_LENGTH,
    Character,
    SagaSource,
    SourceEntry,
)
from ..rules import switch_tradition
from ..seats import can_read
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
        if said := catalog_queries.abbreviation_problem(self.abbreviation, sources):
            raise Refusal(said)
        added = SagaSource(
            id="",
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
        abbreviation = self.abbreviation.strip()
        title = self.title.strip() or abbreviation
        edited = replace(
            source,
            abbreviation=abbreviation,
            title=title,
            entries=tuple(
                _citing(entry, source.title, title) for entry in source.entries
            ),
        )
        if edited != source:
            change.write.keep_source(edited)
        return (
            f"The source {source.title} ({source.abbreviation}) was saved as "
            f"{title} ({abbreviation})."
        )


def _citing(entry: SourceEntry, was: str, now: str) -> SourceEntry:
    """`entry` citing the book `now` if it cites `was`, whatever spaces are
    around it. One that can't be read or written again is left as it is: the
    checks give no reason against it while the books have a pack of its name."""
    try:
        raw: object = json.loads(entry.entry)
        fields = cast("dict[str, object]", raw) if isinstance(raw, dict) else {}
        book = fields.get("book")
        if was == now or not isinstance(book, str) or book.strip() != was.strip():
            return entry
        text = json.dumps({**fields, "book": now}, ensure_ascii=False, allow_nan=False)
    except ValueError, RecursionError:
        return entry
    return replace(entry, entry=text)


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
        sources = change.saga.saga_sources()
        source = called(sources, self.source_id)
        if why := catalog_queries.written_here(source):
            raise Refusal(why)
        held = held_from(source, change)
        now = catalog_queries.replacement(
            source, self.entries, catalog_queries.copies_held(held), change.catalog
        )
        unfit = catalog_queries.unfit_holdings(now, held)
        lines = catalog_queries.told_of(unfit, lambda who: can_read(change.viewer, who))
        if why := catalog_queries.unfit_message(lines):
            raise Refusal(why)
        if (source.entries, tuple(entry.id for entry in now.kept)) != (
            self.instead_of,
            self.keeping,
        ):
            raise Refusal(f"{source.title} has changed since. Look it over again.")
        others = [s for s in sources if s.id != source.id]
        source = source.with_entries(now.entries)
        if why := catalog_queries.problem_beside(source, others, change.catalog):
            raise Refusal(why)
        change.write.keep_source(source)
        return f"{source.title} was replaced by a newer copy of its pack."


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveSource(SourceCommand):
    """Take the source and its entries out of the saga."""

    source_id: str

    def apply(self, change: Change) -> str:
        source = called(change.saga.saga_sources(), self.source_id)
        held = held_from(source, change)
        if held:
            lines = catalog_queries.told_of(
                held, lambda who: can_read(change.viewer, who)
            )
            who = catalog_queries.bulleted(lines)
            raise Refusal(
                f"{source.title} can't be removed while a character has an entry "
                f"from it.\n\n{who}\n\nTake the entry off them first, or disable the "
                "source instead."
            )
        _refuse_if_used(source, change, "removed")
        change.write.remove_source(source.id)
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
