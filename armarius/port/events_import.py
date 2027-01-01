"""Events brought into a saga from a CSV file, whether the storyguide's own or
the list that comes with the app: what is asked before they are added, and what
is said of a file that is refused."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from ..catalog import (
    SUGGESTED_EVENTS,
    Catalog,
    EventsRefused,
    Problem,
    ReadEvent,
    read_events,
)
from ..commands import AddEventsSource, Command
from ..records import DayMark, Recurrence
from ..rules import count
from ..seats import Viewer
from ..store import SagaReads
from .forms import Act, FormRequest, Told, actor_for
from .saga_content import naming
from .sheet import Passage

NOT_IMPORTED_EVENTS: Final = "Events not imported"
IMPORTING_EVENTS_HELP: Final = "importing-events"
_ABBREVIATION: Final = "Events"
_SUGGESTED_TITLE: Final = "Suggested events, 1220"

_KINDS: Final[dict[DayMark, tuple[str, str]]] = {
    "holy_day": ("holy day", "Holy days"),
    "evil_day": ("evil day", "Evil days"),
    "neither": ("neither", "Neither"),
}
_MONTHS: Final = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_WHICH: Final = {1: "first", 2: "second", 3: "third", 4: "fourth", "last": "last"}


@dataclass(frozen=True, slots=True, kw_only=True)
class EventsForm:
    """A list of events that has been read, to be added to the saga as a source
    of its own."""

    heading: str
    #: What the source's title starts as.
    source_title: str
    events: tuple[ReadEvent, ...]

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None

        def add(abbreviation: str, title: str) -> Command:
            return AddEventsSource(
                actor=actor_for(viewer),
                abbreviation=abbreviation,
                title=title,
                events=self.events,
            )

        return naming(
            self.heading,
            "Import",
            saga.saga_sources(),
            add,
            named=(_ABBREVIATION, self.source_title),
            says="The saga keeps its own copy of these events, in play.",
            passages=_listing(self.events),
        )


def import_events(path: Path, viewer: Viewer) -> Act | Told:
    """Adding the events of the CSV file at `path`, or why they can't be."""
    return _read(path, viewer, "Import Events", path.stem)


def suggest_events(viewer: Viewer) -> Act | Told:
    """Adding the events that come with the app."""
    return _read(SUGGESTED_EVENTS, viewer, "Suggest Events", _SUGGESTED_TITLE)


def _read(path: Path, viewer: Viewer, heading: str, title: str) -> Act | Told:
    if viewer.role != "storyguide":
        words = "Only a storyguide may bring events in."
        return Told(title=NOT_IMPORTED_EVENTS, words=words)
    try:
        events = read_events(path)
    except EventsRefused as refused:
        return _told(path.name, refused.problem)
    form = EventsForm(heading=heading, source_title=title, events=events)
    return Act(label=heading, form=form)


def _told(name: str, problem: Problem) -> Told:
    if problem.row and problem.column:
        fix = f"Fix this cell in {name}, then import the file again."
    else:
        fix = f"Fix {name}, then import it again."
    where = ""
    if problem.row:
        where = f"Row {problem.row}"
        if problem.column:
            where += ", column "
    passages = [Passage(title=where, code=problem.column, lines=(problem.said,))]
    if problem.todo:
        passages.append(Passage(title=problem.todo, lines=problem.values, typed=True))
    return Told(
        title=NOT_IMPORTED_EVENTS,
        words=f"Nothing was added. {fix}",
        passages=tuple(passages),
        help=IMPORTING_EVENTS_HELP,
    )


def _listing(events: Sequence[ReadEvent]) -> tuple[Passage, ...]:
    """How many of each kind of day there are, then each event under its kind,
    the kinds in the order the list first has them."""
    grouped: dict[DayMark, list[str]] = {}
    for event in events:
        line = f"• {event.name}: {event_line(event.recurrence)}"
        grouped.setdefault(event.day_kind, []).append(line)
    counts = ", ".join(_how_many(len(grouped.get(kind, ())), kind) for kind in _KINDS)
    total = Passage(title=f"Adds {count(len(events), 'event')}", lead=f": {counts}.")
    return (
        total,
        *(
            Passage(title=f"{_KINDS[kind][1]} ({len(lines)})", lines=tuple(lines))
            for kind, lines in grouped.items()
        ),
    )


def _how_many(many: int, kind: DayMark) -> str:
    return f"{many} neither" if kind == "neither" else count(many, _KINDS[kind][0])


def event_line(of: Recurrence) -> str:
    """Such as "every year, last Friday of October, 1221 to 1240"."""
    first, last = of.first_year, of.last_year
    if first is not None and first == last:
        years = f", in {first}"
    elif first is not None:
        years = f", from {first}" if last is None else f", {first} to {last}"
    else:
        years = "" if last is None else f", until {last}"
    return _way(of) + years


def _way(of: Recurrence) -> str:
    month = "" if of.month is None else _MONTHS[of.month - 1]
    on = "" if of.weekday is None else of.weekday.capitalize()
    if of.which is not None:
        on = f"{_WHICH[of.which]} {on}"
    if of.recurs == "once":
        return f"once, {of.day} {month} {of.year}"
    if of.recurs == "yearly":
        return f"every year, {of.day} {month}"
    if of.easter_offset is not None:
        return f"every year, {_from_easter(of.easter_offset)}"
    if of.recurs == "yearly_weekday":
        return f"every year, {on} of {month}"
    if of.recurs == "monthly_weekday":
        return f"every month, {on}"
    return f"every year, first {on} on or after {of.day} {month}"


def _from_easter(offset: int) -> str:
    if not offset:
        return "Easter Sunday"
    days = count(abs(offset), "day")
    return f"{days} {'after' if offset > 0 else 'before'} Easter"
