"""A CSV file of events, read into the fields an `event` entry is written with.

The file is untrusted. It is taken whole or refused at the first thing wrong
with it, which is said by row and column and never with what the file holds.

Pattern: Adapter, from a spreadsheet's rows to the shape a Content pack's
`event` has, so that `Event` and `Recurrence` are the one set of checks.
"""

from __future__ import annotations

import csv
import io
import re
import stat
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast, get_args

from ..records import (
    FIRST_YEAR,
    LAST_YEAR,
    LEAST_EASTER_OFFSET,
    MOST_DAY_NAME,
    MOST_EASTER_OFFSET,
    NEEDS,
    WEEKDAYS,
    WHICH,
    BadField,
    DayMark,
    Recurrence,
    Recurs,
    Weekday,
    Which,
)
from .events import Event
from .shapes import Citation

__all__ = [
    "MOST_EVENT_BYTES",
    "MOST_EVENT_ROWS",
    "SUGGESTED_EVENTS",
    "EventsRefused",
    "Problem",
    "ReadEvent",
    "read_events",
]

#: The list of events that comes with the app, read as any other file is.
SUGGESTED_EVENTS: Final = Path(__file__).with_name("suggested_events.csv")
MOST_EVENT_BYTES: Final = 256 * 1024
MOST_EVENT_ROWS: Final = 2000

_NUMBERS: Final = (
    "year",
    "month",
    "day",
    "which",
    "easter_offset",
    "first_year",
    "last_year",
)
_YEARS: Final = ("first_year", "last_year")
_RECURRENCE: Final = (
    "recurs",
    "year",
    "month",
    "day",
    "weekday",
    "which",
    "easter_offset",
    *_YEARS,
)
_COLUMNS: Final = ("name", "day_kind", *_RECURRENCE)
_NEEDED_COLUMNS: Final = ("name", "day_kind", "recurs")
_WHOLE: Final = re.compile(r"-?[0-9]{1,6}")
_WORDS: Final[dict[str, tuple[str, ...]]] = {
    "recurs": get_args(Recurs),
    "day_kind": get_args(DayMark),
    "weekday": WEEKDAYS,
    "which": tuple(map(str, WHICH)),
}
_UNKNOWN_WORD: Final = "The cell is blank, or holds a word the app doesn't know."
_NOT_A_NUMBER: Final = "The cell holds something the app can't use."


@dataclass(frozen=True, slots=True, kw_only=True)
class Problem:
    """What is wrong with a file of events. Every word of it is the app's."""

    said: str
    #: What to do about it; empty when `said` leaves nothing to add.
    todo: str = ""
    #: The words a cell may hold, when it takes one of a few.
    values: tuple[str, ...] = ()
    #: As a spreadsheet numbers rows; 0 for the file as a whole.
    row: int = 0
    #: Empty for a row as a whole.
    column: str = ""


class EventsRefused(ValueError):
    def __init__(self, problem: Problem) -> None:
        super().__init__(problem.said)
        self.problem = problem


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadEvent:
    """One row, as `read_events` has checked it."""

    name: str
    day_kind: DayMark
    recurrence: Recurrence


def read_events(path: Path) -> tuple[ReadEvent, ...]:
    """The events of the CSV file at `path`. EventsRefused if it isn't a file of
    events the app can take whole."""
    rows = _rows(_text(path))
    header = next((each for each in rows if any(each[1])), None)
    if header is None:
        raise _refused("The file is empty.")
    columns = _columns(*header)
    found: list[ReadEvent] = []
    for row, cells in rows:
        if not any(cells):
            continue
        if len(found) == MOST_EVENT_ROWS:
            raise _refused(f"The file holds more than {MOST_EVENT_ROWS} events.")
        if any(cells[len(header[1]) :]):
            raise _refused(
                "This row has more cells than there are column names.",
                todo="Put quotation marks around a name that holds a comma.",
                row=row,
            )
        written = {
            name: cells[at] if at < len(cells) else "" for name, at in columns.items()
        }
        found.append(_event(row, written))
    if not found:
        raise _refused("The file holds no events.")
    return tuple(found)


def _refused(
    said: str,
    *,
    todo: str = "",
    values: tuple[str, ...] = (),
    row: int = 0,
    column: str = "",
) -> EventsRefused:
    problem = Problem(said=said, todo=todo, values=values, row=row, column=column)
    return EventsRefused(problem)


def _text(path: Path) -> str:
    try:
        if not stat.S_ISREG(path.stat(follow_symlinks=False).st_mode):
            raise _refused("This isn't an ordinary file.")
        with path.open("rb") as handle:
            raw = handle.read(MOST_EVENT_BYTES + 1)
    except OSError:
        raise _refused("The file can't be opened.") from None
    if len(raw) > MOST_EVENT_BYTES:
        raise _refused(f"The file is larger than {MOST_EVENT_BYTES // 1024} KiB.")
    try:
        # Excel begins its UTF-8 files with a byte-order mark.
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _refused(
            "The file isn't saved as UTF-8.", todo='Save it as "CSV UTF-8".'
        ) from None


def _rows(text: str) -> Iterator[tuple[int, list[str]]]:
    """Each row with its number, its cells trimmed."""
    row = 0
    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        for row, cells in enumerate(reader, 1):
            yield row, [cell.strip() for cell in cells]
    except csv.Error:
        raise _refused(
            "The app can't read this row as CSV.",
            todo="Check that every quotation mark is closed.",
            row=row + 1,
        ) from None


def _columns(row: int, header: list[str]) -> dict[str, int]:
    """Where each column the app reads is. Any other is ignored."""
    found: dict[str, int] = {}
    for at, name in enumerate(header):
        if name not in _COLUMNS:
            continue
        if name in found:
            raise _refused(
                "The column names list this one twice.", column=name, row=row
            )
        found[name] = at
    for name in _NEEDED_COLUMNS:
        if name not in found:
            raise _refused(
                "No column has this name.",
                todo="Name the columns in the first row that isn't blank, separated by commas.",
                column=name,
                row=row,
            )
    return found


def _event(row: int, written: dict[str, str]) -> ReadEvent:
    name = _name(row, written["name"])
    for column in ("recurs", "day_kind"):
        if written[column] not in _WORDS[column]:
            raise _word(row, column)
    try:
        recurrence = _recurrence(written)
    except BadField as error:
        raise _recurrence_refused(row, str(error.path[0]), written) from None
    day_kind = cast("DayMark", written["day_kind"])
    try:
        Event(
            id="event:read",
            name=name,
            citation=Citation(book="file", verified=False),
            recurrence=recurrence,
            day_kind=day_kind,
        )
    except ValueError:
        raise _refused(
            "The name holds braces or other characters the app can't keep.",
            todo="Take them out of the name.",
            row=row,
            column="name",
        ) from None
    return ReadEvent(name=name, day_kind=day_kind, recurrence=recurrence)


def _recurrence(written: dict[str, str]) -> Recurrence:
    """The cells as a `Recurrence` takes them, which refuses what isn't one."""

    def said(column: str) -> object:
        cell = written.get(column, "")
        if not cell:
            return None
        return int(cell) if column in _NUMBERS and _WHOLE.fullmatch(cell) else cell

    return Recurrence(
        recurs=cast(Recurs, written["recurs"]),
        year=cast(int | None, said("year")),
        month=cast(int | None, said("month")),
        day=cast(int | None, said("day")),
        weekday=cast(Weekday | None, said("weekday")),
        which=cast(Which | None, said("which")),
        easter_offset=cast(int | None, said("easter_offset")),
        first_year=cast(int | None, said("first_year")),
        last_year=cast(int | None, said("last_year")),
    )


def _name(row: int, name: str) -> str:
    if not name:
        said, todo = "The cell is blank. Every event needs a name.", "Type its name."
    elif len(name) > MOST_DAY_NAME:
        said = "The name is too long."
        todo = f"Type at most {MOST_DAY_NAME} characters."
    elif any(unicodedata.category(each) == "Cc" for each in name):
        said = "The name holds a line break or another control character."
        todo = "Write the name on one line."
    else:
        return name
    raise _refused(said, todo=todo, row=row, column="name")


def _word(row: int, column: str, said: str = _UNKNOWN_WORD) -> EventsRefused:
    return _refused(
        said,
        todo="Type one of these into the cell:",
        values=_WORDS[column],
        row=row,
        column=column,
    )


def _recurrence_refused(
    row: int, column: str, written: dict[str, str]
) -> EventsRefused:
    recurs = cast(Recurs, written["recurs"])
    said = written.get(column, "")
    unused = column not in (*NEEDS[recurs], *_YEARS) or (
        recurs == "once" and column in _YEARS
    )
    if unused:
        return _refused(
            f"This row recurs {recurs}, which doesn't use this column.",
            todo="Empty the cell.",
            row=row,
            column=column,
        )
    if not said and column not in _YEARS:
        way = "on a weekday" if column == "weekday" else recurs
        blank = f"The cell is blank. This row recurs {way}, so it needs one."
        if column in _WORDS:
            return _word(row, column, blank)
        return _refused(blank, todo=_number(column), row=row, column=column)
    if column in _WORDS:
        return _word(row, column)
    if column in _YEARS:
        return _years_refused(row, column, written)
    return _refused(_NOT_A_NUMBER, todo=_number(column), row=row, column=column)


def _years_refused(row: int, column: str, written: dict[str, str]) -> EventsRefused:
    first, last = (written.get(each, "") for each in _YEARS)
    if not all(
        _WHOLE.fullmatch(each) and FIRST_YEAR <= int(each) <= LAST_YEAR
        for each in (first, last)
        if each
    ):
        return _refused(_NOT_A_NUMBER, todo=_number(column), row=row, column=column)
    if first and last and int(last) < int(first):
        said, todo = "It is before first_year.", "Type a later year, or empty the cell."
    else:
        said = "This event never falls on any date in its years."
        todo = "Give it more years, or empty the cell."
    return _refused(said, todo=todo, row=row, column=column)


def _number(column: str) -> str:
    """What whole number a cell takes."""
    least, most = {
        "month": (1, 12),
        "day": (1, 31),
        "easter_offset": (LEAST_EASTER_OFFSET, MOST_EASTER_OFFSET),
    }.get(column, (FIRST_YEAR, LAST_YEAR))
    fewer = " Some months have fewer days." if column == "day" else ""
    return f"Type a whole number from {least} to {most} into the cell.{fewer}"
