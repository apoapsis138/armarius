"""The Julian calendar, as Mythic Europe kept it, and the saga's reckoning of
its days as seasons.

Python's own dates are Gregorian, so the arithmetic here is the app's. The
reckoning (`season_of`, `first_morning`, `last_night`, `next_season`) alone
knows which days make a season and when a season's year turns: whole months,
with Winter, December to February, keeping the year it began in.

Pattern: Strategy, reduced to plain functions while there is one reckoning.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from itertools import chain
from typing import Final, Literal, Protocol

from .records import (
    FIRST_YEAR,
    LAST_YEAR,
    SEASONS,
    WEEKDAYS,
    DayKind,
    DayMark,
    Recurrence,
    Recurs,
    SagaDate,
    Season,
    SeasonYear,
    Weekday,
    Which,
    date_in,
    day_number,
    days_in_month,
    days_until,
    first_weekday_from,
)

MONTHS: Final = (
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

Interval = Literal["week", "month", "season"]

_DAYS_IN_FOUR_YEARS: Final = 4 * 365 + 1

#: The month each season begins in; it lasts three.
_BEGINS: Final[dict[Season, int]] = {
    "Spring": 3,
    "Summer": 6,
    "Autumn": 9,
    "Winter": 12,
}


def in_words(date: SagaDate) -> str:
    """Such as "the morning of 10 June 1220"."""
    time = "night" if date.night else "morning"
    return f"the {time} of {day_in_words(date)}"


def day_in_words(date: SagaDate) -> str:
    """Such as "10 June 1220"."""
    return f"{date.day} {MONTHS[date.month - 1]} {date.year}"


WHICH: Final[dict[Which, str]] = {
    1: "first",
    2: "second",
    3: "third",
    4: "fourth",
    "last": "last",
}


def recurrence_in_words(recurrence: Recurrence) -> str:
    """Such as "every month on the third Thursday, from 1220 to 1240", to
    follow "It falls"."""
    years = _years_words(recurrence.first_year, recurrence.last_year)
    return _way_words(recurrence) + years


def _way_words(of: Recurrence) -> str:
    month = "" if of.month is None else MONTHS[of.month - 1]
    on = "" if of.weekday is None else of.weekday.capitalize()
    if of.which is not None:
        on = f"{WHICH[of.which]} {on}"
    if of.recurs == "once":
        return f"once, on {of.day} {month} {of.year}"
    if of.recurs == "yearly":
        return f"every year on {of.day} {month}"
    if of.easter_offset is not None:
        return f"every year {_from_easter_words(of.easter_offset)}"
    if of.recurs == "yearly_weekday":
        return f"every year on the {on} of {month}"
    if of.recurs == "monthly_weekday":
        return f"every month on the {on}"
    return f"every year on the first {on} on or after {of.day} {month}"


def _from_easter_words(offset: int) -> str:
    if not offset:
        return "on Easter Sunday"
    days = "1 day" if abs(offset) == 1 else f"{abs(offset)} days"
    return f"{days} {'after' if offset > 0 else 'before'} Easter Sunday"


def _years_words(first: int | None, last: int | None) -> str:
    if first is not None and first == last:
        return f", in {first}"
    since = "" if first is None else f" from {first}"
    until = "" if last is None else f" {'to' if since else 'until'} {last}"
    return f",{since}{until}" if since or until else ""


def weekday(date: SagaDate) -> Weekday:
    return WEEKDAYS[-days_until(date, "monday")]


def days_between(start: SagaDate, end: SagaDate) -> int:
    """How many days `end` is after `start`, below 0 if it is before. Day and
    night of one date are no days apart."""
    return day_number(end) - day_number(start)


def nights_between(start: SagaDate, end: SagaDate) -> int:
    """How many nights begin after `start` and by `end`, which is no earlier.
    A season has as many, from its first morning, as it has days."""
    return days_between(start, end) + end.night - start.night


def days_later(date: SagaDate, days: int) -> SagaDate:
    """The same time of day, `days` on, or back if below 0. ValueError outside
    the years a Saga date may have."""
    fours, left = divmod(day_number(date) + days, _DAYS_IN_FOUR_YEARS)
    # The leap year is the last of each four, so its extra day is no fifth year.
    years = min(left // 365, 3)
    year, left = fours * 4 + years + 1, left - years * 365
    month = 1
    while left >= (length := days_in_month(year, month)):
        month, left = month + 1, left - length
    return SagaDate(year=year, month=month, day=left + 1, night=date.night)


def moment_before(date: SagaDate) -> SagaDate:
    """The day before a night, and the night before a day. ValueError before the
    first morning of all."""
    return replace(date if date.night else days_later(date, -1), night=not date.night)


def next_morning(after: SagaDate) -> SagaDate | None:
    """The first morning later than `after`; None once the calendar has ended."""
    return _tomorrow(replace(after, night=False))


def next_night(after: SagaDate) -> SagaDate | None:
    """The first night later than `after`; None once the calendar has ended."""
    return _tomorrow(after) if after.night else replace(after, night=True)


def _tomorrow(date: SagaDate) -> SagaDate | None:
    ends = (date.year, date.month, date.day) == (LAST_YEAR, 12, 31)
    return None if ends else days_later(date, 1)


def later(date: SagaDate, interval: Interval) -> SagaDate:
    """The same time of day a week, a month or a season after `date`. A day the
    later month lacks falls on its last. ValueError past the last year."""
    if interval == "week":
        return days_later(date, 7)
    turned, month = divmod(date.month - 1 + (3 if interval == "season" else 1), 12)
    year, month = date.year + turned, month + 1
    day = min(date.day, days_in_month(year, month))
    return SagaDate(year=year, month=month, day=day, night=date.night)


def easter(year: int) -> SagaDate:
    """The morning of Easter Sunday, by Meeus's rule for the Julian calendar
    (Astronomical Algorithms, chapter 8)."""
    moon = (19 * (year % 19) + 15) % 30
    sunday = (2 * (year % 4) + 4 * (year % 7) - moon + 34) % 7
    month, day = divmod(moon + sunday + 114, 31)
    return SagaDate(year=year, month=month, day=day + 1)


def _nth_weekday(recurrence: Recurrence, year: int, month: int) -> SagaDate:
    assert recurrence.weekday is not None and recurrence.which is not None
    first = days_until(SagaDate(year=year, month=month, day=1), recurrence.weekday) + 1
    weeks = 4 if recurrence.which == "last" else recurrence.which - 1
    day = first + 7 * weeks
    if day > days_in_month(year, month):
        day -= 7
    return SagaDate(year=year, month=month, day=day)


def _on_its_date(recurrence: Recurrence, year: int, month: int) -> SagaDate | None:
    if month != recurrence.month:
        return None
    assert recurrence.day is not None
    return date_in(year, month, recurrence.day)


def _from_easter(recurrence: Recurrence, year: int, month: int) -> SagaDate | None:
    assert recurrence.easter_offset is not None
    date = days_later(easter(year), recurrence.easter_offset)
    return date if month == date.month else None


def _nth_in_its_month(recurrence: Recurrence, year: int, month: int) -> SagaDate | None:
    return _nth_weekday(recurrence, year, month) if month == recurrence.month else None


def _weekday_from(recurrence: Recurrence, year: int, month: int) -> SagaDate | None:
    if month != recurrence.month:
        return None
    assert recurrence.day is not None and recurrence.weekday is not None
    start = date_in(year, month, recurrence.day)
    return first_weekday_from(start, recurrence.weekday)


#: For each way of recurring, the day counted from one month of a year, or None
#: when that month has none. No way has two from one month, a later month's day
#: is later, and only `weekday_from` lands outside its month, in the next one.
_COUNTED: Final[dict[Recurs, Callable[[Recurrence, int, int], SagaDate | None]]] = {
    "once": _on_its_date,
    "yearly": _on_its_date,
    "easter": _from_easter,
    "yearly_weekday": _nth_in_its_month,
    "monthly_weekday": _nth_weekday,
    "weekday_from": _weekday_from,
}

#: The months `next_after` looks at: one back, for a weekday counted from its
#: end, the month asked about, and 13 on, as Easters are up to 55 weeks apart.
MONTHS_SEARCHED: Final = 15


def _counted_from(recurrence: Recurrence, months: int) -> SagaDate | None:
    """The day it has counted from a month, given in months since the year 0."""
    year, month = divmod(months, 12)
    if not FIRST_YEAR <= year <= LAST_YEAR:
        return None
    found = _COUNTED[recurrence.recurs](recurrence, year, month + 1)
    first, last = recurrence.years
    return found if found is not None and first <= found.year <= last else None


def falls_on(recurrence: Recurrence, date: SagaDate) -> bool:
    """Whether `date` is one of its days, by day or by night."""
    months = date.year * 12 + date.month - 1
    # A weekday counted from the month before lands at most six days into this.
    for counted in range(months - (date.day < 7), months + 1):
        found = _counted_from(recurrence, counted)
        if found and (found.month, found.day) == (date.month, date.day):
            return True
    return False


def next_after(recurrence: Recurrence, after: SagaDate) -> SagaDate | None:
    """The morning of its first day later than the day of `after`; None when
    none is left.

    The months it looks at are a fixed few, whatever the years, as a Content
    pack's author chose them."""
    first, _last = recurrence.years
    begins = max(after.year * 12 + after.month - 1, first * 12) - 1
    for counted in range(begins, begins + MONTHS_SEARCHED):
        found = _counted_from(recurrence, counted)
        if found and days_between(after, found) > 0:
            return found
    return None


def falls_between(
    recurrence: Recurrence, start: SagaDate, end: SagaDate
) -> Iterator[SagaDate]:
    """The morning of each of its days from the day of `start` to that of
    `end`, in order."""
    # A weekday counted from the month before may land in the first.
    begins = start.year * 12 + start.month - 2
    for counted in range(begins, end.year * 12 + end.month):
        found = _counted_from(recurrence, counted)
        if found and days_between(start, found) >= 0 <= days_between(found, end):
            yield found


class MarkedDay(Protocol):
    """A day someone has marked, such as a catalog's event."""

    @property
    def day_kind(self) -> DayMark: ...

    @property
    def recurrence(self) -> Recurrence: ...


def kinds_of_day(
    date: SagaDate,
    events: Iterable[MarkedDay],
    calendar_entries: Iterable[MarkedDay] = (),
) -> frozenset[DayKind]:
    """Every kind of day `date` is, which may be several or none. `events`
    are the catalog's and `calendar_entries` the saga's own."""
    kinds: set[DayKind] = set()
    if date.night:
        kinds.add("night")
    if weekday(date) == "sunday":
        kinds.add("sunday")
    if days_between(date, easter(date.year)) == 1:
        kinds.add("easter_saturday")
    for marked in chain(events, calendar_entries):
        if marked.day_kind != "neither" and falls_on(marked.recurrence, date):
            kinds.add(marked.day_kind)
    return frozenset(kinds)


def season_of(date: SagaDate) -> SeasonYear:
    """The season `date` falls in, with that season's year."""
    # Counted from March, so that a Winter's months stay with the year before.
    year, month = divmod(date.year * 12 + date.month - _BEGINS["Spring"], 12)
    return SeasonYear(SEASONS[month // 3], year)


def next_season(now: SeasonYear) -> SeasonYear:
    turned, at = divmod(SEASONS.index(now.season) + 1, len(SEASONS))
    return SeasonYear(SEASONS[at], now.year + turned)


def order_of(season: SeasonYear) -> tuple[int, int]:
    """What puts seasons in the order they come in."""
    return season.year, SEASONS.index(season.season)


def season_before(now: SeasonYear) -> SeasonYear:
    back, at = divmod(SEASONS.index(now.season) - 1, len(SEASONS))
    return SeasonYear(SEASONS[at], now.year + back)


def first_morning(of: SeasonYear) -> SagaDate:
    """The morning a season begins on. The Winter the calendar opens in begins
    with it. ValueError if the calendar doesn't reach the season."""
    if of == SeasonYear("Winter", FIRST_YEAR - 1):
        return SagaDate(year=FIRST_YEAR, month=1, day=1)
    return SagaDate(year=of.year, month=_BEGINS[of.season], day=1)


def days_in(season: SeasonYear) -> int:
    return days_between(first_morning(season), last_night(season)) + 1


def last_night(of: SeasonYear) -> SagaDate:
    """The night a season ends on. The Winter the calendar closes in ends with
    it. ValueError if the calendar doesn't reach the season."""
    if of == SeasonYear("Winter", LAST_YEAR):
        return SagaDate(year=LAST_YEAR, month=12, day=31, night=True)
    ended = days_later(first_morning(next_season(of)), -1)
    return SagaDate(year=ended.year, month=ended.month, day=ended.day, night=True)
