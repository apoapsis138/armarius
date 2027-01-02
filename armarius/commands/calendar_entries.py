"""Adding, editing, deleting, Revealing and Hiding a Calendar entry, as
Commands, and what kinds of day the saga's own entries make a date."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Final

from ..calendarium import DayKind, kinds_of_day, recurrence_in_words
from ..catalog import Catalog
from ..diary_lines import DiaryLine
from ..records import (
    UNNAMED,
    Aura,
    CalendarEntry,
    Covenant,
    DayMark,
    DayRating,
    Place,
    Recurrence,
    SagaDate,
    one_line,
)
from ..seats import Viewer, can_read
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_unread
from .places import cant_be_deleted

#: The most covenants whose Diaries one Reveal writes in.
MOST_COVENANTS_TOLD: Final = 200


@dataclass(frozen=True, slots=True, kw_only=True)
class AddCalendarEntry(Command):
    """Mark a day on the saga's calendar, closed to the players until it is
    Revealed."""

    line_kind = "saga"
    read: RecordsRead = field(init=False, default=RecordsRead({}))
    name: str
    recurrence: Recurrence
    day_kind: DayMark
    #: Whoever adds it, to keep it from the other storyguides; empty for an
    #: entry that is every storyguide's.
    storyguide_id: str = ""

    def apply(self, change: Change) -> str:
        try:
            new = CalendarEntry(
                id="",
                name=one_line(self.name),
                recurrence=self.recurrence,
                day_kind=self.day_kind,
                storyguide_id=self.storyguide_id,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.create(new)
        return f"The Calendar entry {new.name} was added."


@dataclass(frozen=True, slots=True, kw_only=True)
class EditCalendarEntry(Command):
    """Give a Calendar entry this name, recurrence and kind. Whether the players know
    of it, and who runs it, stay as they are."""

    line_kind = "saga"
    read: RecordsRead
    entry_id: str
    name: str
    recurrence: Recurrence
    day_kind: DayMark

    def apply(self, change: Change) -> str:
        old = _entry(change, self.read, self.entry_id)
        try:
            new = replace(
                old,
                name=one_line(self.name),
                recurrence=self.recurrence,
                day_kind=self.day_kind,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(new)
        renamed = "" if new.name == old.name else f", and is called {new.name}"
        return f"The Calendar entry {old.name} was changed{renamed}."


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteCalendarEntry(Command):
    """Take a Calendar entry off the saga's calendar, with every rating an aura
    has for it. One that is all an aura has stays."""

    line_kind = "saga"
    read: RecordsRead
    entry_id: str

    def apply(self, change: Change) -> str:
        old = _entry(change, self.read, self.entry_id)
        rated = [
            stored.record
            for stored in change.saga.find(Place)
            if any(
                _names_entry(each, old)
                for aura in stored.record.auras
                for each in aura.day_ratings
            )
        ]
        if held := [
            (
                change.viewer.runs(place),
                f"the {aura.realm.capitalize()} aura of the Place {place.name} is"
                " there only on that day",
            )
            for place in rated
            for aura in place.auras
            if not aura.rating and not any(each.rating for each in _without(old, aura))
        ]:
            raise Refusal(
                cant_be_deleted(
                    old.name,
                    held,
                    unseen="something you can't see is there only on that day",
                )
            )
        for place in rated:
            auras = tuple(
                replace(aura, day_ratings=_without(old, aura)) for aura in place.auras
            )
            change.write.put(replace(place, auras=auras))
            # A line about both would keep it from whoever runs only one.
            change.enter(DiaryLine(f"The Place {place.name} was changed.", "saga"), ())
        change.write.delete(CalendarEntry, old.id)
        return f"The Calendar entry {old.name} was deleted."


@dataclass(frozen=True, slots=True, kw_only=True)
class RevealCalendarEntry(Command):
    """Show the players a Calendar entry, and write a line of it in the Diary of
    each of the covenants named."""

    line_kind = "saga"
    read: RecordsRead
    entry_id: str
    covenant_ids: tuple[str, ...] = ()

    def apply(self, change: Change) -> str:
        entry = _entry(change, self.read, self.entry_id)
        if entry.known:
            raise Refusal("That Calendar entry is already Revealed.")
        change.write.put(replace(entry, known=True))
        falls = recurrence_in_words(entry.recurrence)
        for covenant in _told(change, self.covenant_ids):
            # A line each, so that no covenant's Diary names another.
            told = (
                f"{covenant.name or UNNAMED} was told of {entry.name}. It falls"
                f" {falls}."
            )
            change.enter(DiaryLine(told, "saga"), (covenant.id,))
        return f"The Calendar entry {entry.name} was Revealed. It falls {falls}."


@dataclass(frozen=True, slots=True, kw_only=True)
class HideCalendarEntry(Command):
    """Close a Calendar entry to the players again."""

    line_kind = "saga"
    read: RecordsRead
    entry_id: str

    def apply(self, change: Change) -> str:
        entry = _entry(change, self.read, self.entry_id)
        if not entry.known:
            raise Refusal("That Calendar entry is already hidden.")
        change.write.put(replace(entry, known=False))
        return f"The Calendar entry {entry.name} was hidden."


def _told(change: Change, covenant_ids: tuple[str, ...]) -> list[Covenant]:
    """The covenants with those ids, each once. One the asker doesn't run, one
    that is hidden and none at all are refused alike."""
    if len(covenant_ids) > MOST_COVENANTS_TOLD:
        raise Refusal("That is too many covenants to tell at once.")
    found: list[Covenant] = []
    for covenant_id in dict.fromkeys(covenant_ids):
        stored = change.saga.look_up(covenant_id)
        covenant = None if stored is None else stored.record
        if not isinstance(covenant, Covenant) or not change.viewer.runs(covenant):
            raise Refusal("One of those is no covenant whose Diary you may write in.")
        found.append(covenant)
    return found


def _names_entry(rating: DayRating, entry: CalendarEntry) -> bool:
    return rating.entry_id == entry.id


def _without(entry: CalendarEntry, aura: Aura) -> tuple[DayRating, ...]:
    """The aura's ratings for every other day."""
    return tuple(each for each in aura.day_ratings if not _names_entry(each, entry))


def _entry(change: Change, read: RecordsRead, entry_id: str) -> CalendarEntry:
    refuse_unread(entry_id, read)
    if len(read.versions) > 1:
        # The Diary line is read by whoever runs every record that was read.
        raise Refusal("A Calendar entry's change reads that entry and nothing else.")
    return change.saga.get(CalendarEntry, entry_id).record


def kinds_on(
    date: SagaDate, saga: SagaReads, catalog: Catalog, viewer: Viewer | None = None
) -> frozenset[DayKind]:
    """Every kind of day `date` is in this saga, for a rule worked out on the
    host. Closed entries count, so an answer for a seat never says which entry
    made it so. With a `viewer`, only what the entries they can read make it."""
    entries = [
        stored.record
        for stored in saga.find(CalendarEntry)
        if viewer is None or can_read(viewer, stored.record)
    ]
    return kinds_of_day(date, catalog.events, entries)
