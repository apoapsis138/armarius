"""The saga's own sources, as Commands: a Content pack is brought in, and what
it brought is put in or out of play."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .. import catalog as catalog_queries
from ..catalog import MagicalTradition
from ..records import Character, SagaSource, SourceEntry
from ..rules import switch_tradition
from ..seats import can_read
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal


def _source_called(saga: SagaReads, source_id: str) -> SagaSource:
    """Refusal if the saga has no such source."""
    for source in saga.saga_sources():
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


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchSource(SourceCommand):
    """Have the source `in_play` or not from now on."""

    source_id: str
    in_play: bool

    def apply(self, change: Change) -> str:
        source = _source_called(change.saga, self.source_id)
        if source.in_play != self.in_play:
            if self.in_play:
                _refuse_without_what_it_uses(source, change)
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
        source = _source_called(change.saga, self.source_id)
        held = _held(source, change)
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
        others = [s for s in change.saga.saga_sources() if s.id != source.id]
        source = replace(source, entries=now.entries)
        if why := catalog_queries.problem_beside(source, others, change.catalog):
            raise Refusal(why)
        change.write.keep_source(source)
        return f"{source.title} was replaced by a newer copy of its pack."


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveSource(SourceCommand):
    """Take the source and its entries out of the saga."""

    source_id: str

    def apply(self, change: Change) -> str:
        source = _source_called(change.saga, self.source_id)
        held = _held(source, change)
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
        removed_ids = {entry.id for entry in source.entries}
        info = change.saga.info()
        kept_unoffered = tuple(
            entry_id
            for entry_id in info.unoffered_traditions
            if entry_id not in removed_ids
        )
        change.write.remove_source(source.id)
        if kept_unoffered != info.unoffered_traditions:
            change.write.set_info(replace(info, unoffered_traditions=kept_unoffered))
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


def _held(source: SagaSource, change: Change) -> list[catalog_queries.Holding]:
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
