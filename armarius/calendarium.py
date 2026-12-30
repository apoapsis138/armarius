"""The Julian calendar, as Mythic Europe kept it, and the saga's reckoning of
its days as seasons.

Python's own dates are Gregorian, so the arithmetic here is the app's. The
reckoning (`season_of`, `first_morning`, `last_night`, `next_season`) alone
knows which days make a season and when a season's year turns: whole months,
with Winter, December to February, keeping the year it began in.

Pattern: Strategy, reduced to plain functions while there is one reckoning.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import chain
from typing import Final, Literal, Protocol, get_args

from .records import (
    FIRST_YEAR,
    LAST_YEAR,
    SEASONS,
    DayMark,
    SagaDate,
    Season,
    days_in_month,
)

Weekday = Literal[
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
]
WEEKDAYS: Final[tuple[Weekday, ...]] = get_args(Weekday)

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

Interval = Literal["week", "month", "season"]

#: What a rule may ask of a day (DE pp. 415, 418).
DayKind = Literal["sunday", "holy_day", "evil_day", "easter_saturday", "night"]

_DAYS_IN_FOUR_YEARS: Final = 4 * 365 + 1

#: 1 January of the year 1, which `_day_number` counts from.
_FIRST_WEEKDAY: Final = WEEKDAYS.index("Saturday")

#: The month each season begins in; it lasts three.
_BEGINS: Final[dict[Season, int]] = {
    "Spring": 3,
    "Summer": 6,
    "Autumn": 9,
    "Winter": 12,
}


def _day_number(date: SagaDate) -> int:
    """How many days `date` is after 1 January of the year 1."""
    years = date.year - 1
    months = sum(days_in_month(date.year, month) for month in range(1, date.month))
    return years * 365 + years // 4 + months + date.day - 1


def in_words(date: SagaDate) -> str:
    """Such as "the morning of 10 June 1220"."""
    time = "night" if date.night else "morning"
    return f"the {time} of {date.day} {_MONTHS[date.month - 1]} {date.year}"


def weekday(date: SagaDate) -> Weekday:
    return WEEKDAYS[(_day_number(date) + _FIRST_WEEKDAY) % len(WEEKDAYS)]


def days_between(start: SagaDate, end: SagaDate) -> int:
    """How many days `end` is after `start`, below 0 if it is before. Day and
    night of one date are no days apart."""
    return _day_number(end) - _day_number(start)


def days_later(date: SagaDate, days: int) -> SagaDate:
    """The same time of day, `days` on, or back if below 0. ValueError outside
    the years a Saga date may have."""
    fours, left = divmod(_day_number(date) + days, _DAYS_IN_FOUR_YEARS)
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


class MarkedDay(Protocol):
    """A day someone has marked, such as a catalog's named day."""

    @property
    def day_kind(self) -> DayMark: ...

    def in_year(self, year: int) -> SagaDate | None:
        """None in a year without it."""
        ...


def kinds_of_day(
    date: SagaDate,
    named_days: Iterable[MarkedDay],
    calendar_entries: Iterable[MarkedDay] = (),
) -> frozenset[DayKind]:
    """Every kind of day `date` is, which may be several or none. `named_days`
    are the catalog's and `calendar_entries` the saga's own."""
    kinds: set[DayKind] = set()
    if date.night:
        kinds.add("night")
    if weekday(date) == "Sunday":
        kinds.add("sunday")
    if days_between(date, easter(date.year)) == 1:
        kinds.add("easter_saturday")
    for marked in chain(named_days, calendar_entries):
        if marked.day_kind == "neither":
            continue
        falls = marked.in_year(date.year)
        if falls is not None and days_between(date, falls) == 0:
            kinds.add(marked.day_kind)
    return frozenset(kinds)


@dataclass(frozen=True, slots=True)
class SeasonYear:
    """A season and the year it belongs to, such as Winter 1220."""

    season: Season
    year: int

    def __str__(self) -> str:
        return f"{self.season} {self.year}"


def season_of(date: SagaDate) -> SeasonYear:
    """The season `date` falls in, with that season's year."""
    # Counted from March, so that a Winter's months stay with the year before.
    year, month = divmod(date.year * 12 + date.month - _BEGINS["Spring"], 12)
    return SeasonYear(SEASONS[month // 3], year)


def next_season(now: SeasonYear) -> SeasonYear:
    turned, at = divmod(SEASONS.index(now.season) + 1, len(SEASONS))
    return SeasonYear(SEASONS[at], now.year + turned)


def first_morning(of: SeasonYear) -> SagaDate:
    """The morning a season begins on. The Winter the calendar opens in begins
    with it. ValueError if the calendar doesn't reach the season."""
    if of == SeasonYear("Winter", FIRST_YEAR - 1):
        return SagaDate(year=FIRST_YEAR, month=1, day=1)
    return SagaDate(year=of.year, month=_BEGINS[of.season], day=1)


def last_night(of: SeasonYear) -> SagaDate:
    """The night a season ends on. The Winter the calendar closes in ends with
    it. ValueError if the calendar doesn't reach the season."""
    if of == SeasonYear("Winter", LAST_YEAR):
        return SagaDate(year=LAST_YEAR, month=12, day=31, night=True)
    ended = days_later(first_morning(next_season(of)), -1)
    return SagaDate(year=ended.year, month=ended.month, day=ended.day, night=True)
