"""How events come round, against published calendars and stepping one day at a
time."""

from __future__ import annotations

import sys
from collections.abc import Callable
from decimal import Decimal
from types import FrameType
from typing import Any

import pytest
from conftest import PURE_MEMORY
from hypothesis import example, given
from hypothesis import strategies as st
from pydantic import TypeAdapter, ValidationError

from armarius.calendarium import (
    days_later,
    easter,
    falls_on,
    next_after,
    weekday,
)
from armarius.records import (
    LEAST_EASTER_OFFSET,
    MOST_EASTER_OFFSET,
    WEEKDAYS,
    WHICH,
    BadField,
    Recurrence,
    SagaDate,
    date_in,
    days_in_month,
)

type TraceFunction = Callable[[FrameType, str, object], TraceFunction]


def on(year: int, month: int, day: int, *, night: bool = False) -> SagaDate:
    return SagaDate(year=year, month=month, day=day, night=night)


COUNCIL = Recurrence(recurs="once", year=1221, month=6, day=10)
MICHAELMAS = Recurrence(recurs="yearly", month=9, day=29)
GOOD_FRIDAY = Recurrence(recurs="easter", easter_offset=-2)
LAST_FRIDAY = Recurrence(
    recurs="yearly_weekday", month=10, weekday="friday", which="last"
)
FIRST_MONDAY = Recurrence(recurs="monthly_weekday", weekday="monday", which=1)
ADVENT = Recurrence(recurs="weekday_from", month=11, day=27, weekday="sunday")
LATE_MONDAY: dict[str, Any] = {
    "recurs": "weekday_from",
    "month": 12,
    "day": 28,
    "weekday": "monday",
}
LEAP_DAY = Recurrence(recurs="yearly", month=2, day=29)


def days_of(recurrence: Recurrence, year: int) -> list[tuple[int, int]]:
    """Every day of `year` it falls on, asked one day at a time."""
    return [
        (month, day)
        for month in range(1, 13)
        for day in range(1, days_in_month(year, month) + 1)
        if falls_on(recurrence, on(year, month, day))
    ]


@pytest.mark.parametrize(
    ("recurrence", "year", "days"),
    [
        (COUNCIL, 1220, []),
        (COUNCIL, 1221, [(6, 10)]),
        (MICHAELMAS, 1220, [(9, 29)]),
        (GOOD_FRIDAY, 1220, [(3, 27)]),
        (GOOD_FRIDAY, 1221, [(4, 9)]),
        # Five Fridays in October 1220, and four in October 1224.
        (LAST_FRIDAY, 1220, [(10, 30)]),
        (LAST_FRIDAY, 1224, [(10, 25)]),
        (
            FIRST_MONDAY,
            1220,
            [(1, 6), (2, 3), (3, 2), (4, 6), (5, 4), (6, 1)]
            + [(7, 6), (8, 3), (9, 7), (10, 5), (11, 2), (12, 7)],
        ),
        (ADVENT, 1220, [(11, 29)]),
        (ADVENT, 1223, [(12, 3)]),
        (Recurrence(**LATE_MONDAY), 1221, []),
        (Recurrence(**LATE_MONDAY), 1224, [(1, 1), (12, 30)]),
        # The years go by where it lands: 1 January 1224 is counted from 1223.
        (Recurrence(**LATE_MONDAY, last_year=1223), 1224, []),
        (Recurrence(**LATE_MONDAY, first_year=1224), 1224, [(1, 1), (12, 30)]),
        (Recurrence(**LATE_MONDAY, first_year=1224, last_year=1224), 1223, []),
        # The calendar has no year 0 to count from.
        (Recurrence(**LATE_MONDAY), 1, []),
        (LEAP_DAY, 1220, [(2, 29)]),
        (LEAP_DAY, 1221, [(2, 28)]),
        # 28 February 1221 was a Sunday.
        (
            Recurrence(recurs="weekday_from", month=2, day=29, weekday="sunday"),
            1221,
            [(2, 28)],
        ),
        (
            Recurrence(recurs="weekday_from", month=2, day=29, weekday="sunday"),
            1220,
            [(3, 1)],
        ),
    ],
)
def test_an_event_falls_on_its_days_and_no_other(
    recurrence: Recurrence, year: int, days: list[tuple[int, int]]
) -> None:
    assert days_of(recurrence, year) == days
    for month, day in days:
        assert falls_on(recurrence, on(year, month, day, night=True))


@pytest.mark.parametrize(
    ("recurrence", "after", "then"),
    [
        (COUNCIL, on(1, 1, 1), on(1221, 6, 10)),
        (COUNCIL, on(1221, 6, 9, night=True), on(1221, 6, 10)),
        (COUNCIL, on(1221, 6, 10), None),
        # One that falls today gives the next, by day and by night.
        (MICHAELMAS, on(1220, 9, 29), on(1221, 9, 29)),
        (MICHAELMAS, on(1220, 9, 29, night=True), on(1221, 9, 29)),
        (MICHAELMAS, on(9999, 9, 29), None),
        (FIRST_MONDAY, on(1220, 1, 6), on(1220, 2, 3)),
        (FIRST_MONDAY, on(9999, 12, 31), None),
        (Recurrence(**LATE_MONDAY), on(1220, 12, 28), on(1222, 1, 3)),
        (Recurrence(**LATE_MONDAY), on(1224, 1, 1), on(1224, 12, 30)),
        (Recurrence(**LATE_MONDAY, first_year=1221), on(1, 1, 1), on(1222, 1, 3)),
        (Recurrence(**LATE_MONDAY, last_year=1221), on(1220, 12, 28), None),
        (LEAP_DAY, on(1220, 2, 29), on(1221, 2, 28)),
        (Recurrence(recurs="yearly", month=1, day=1), on(1, 1, 1), on(2, 1, 1)),
    ],
)
def test_the_next_day_an_event_falls_on(
    recurrence: Recurrence, after: SagaDate, then: SagaDate | None
) -> None:
    assert next_after(recurrence, after) == then


@pytest.mark.parametrize(
    "patch",
    [
        {"first_year": 9999},
        {"last_year": 1},
        {"first_year": 9999, "last_year": 9999},
        {"first_year": 1, "last_year": 1},
    ],
)
@pytest.mark.parametrize("after", [on(1, 1, 1), on(5000, 6, 1), on(9999, 12, 31)])
def test_extreme_years_are_answered_without_searching_them(
    patch: dict[str, Any], after: SagaDate
) -> None:
    """A Content pack's author chooses these years. The lines run are counted:
    a search through the years would run at least one for each."""
    recurrence = Recurrence(recurs="easter", easter_offset=0, **patch)
    lines = 0

    def counting(frame: FrameType, event: str, arg: object) -> TraceFunction:
        nonlocal lines
        lines += event == "line"
        return counting

    traced = sys.gettrace()
    sys.settrace(counting)
    try:
        found = next_after(recurrence, after)
    finally:
        sys.settrace(traced)
    assert lines < 4000
    first, last = patch.get("first_year", 1), patch.get("last_year", 9999)
    assert found is None or first <= found.year <= last
    assert (found is None) == (after >= easter(last) or after.year > last)


@st.composite
def recurrences(draw: st.DrawFn) -> Recurrence:
    """Any way of recurring, its years all near 1220 or at the calendar's ends."""
    month = draw(st.integers(1, 12))
    year = draw(st.sampled_from([1, 2, 1219, 1220, 1221, 1222, 9998, 9999]))
    on_date = {"month": month, "day": draw(st.integers(1, days_in_month(4, month)))}
    on_weekday = {"weekday": draw(st.sampled_from(WEEKDAYS))}
    which = {"which": draw(st.sampled_from(WHICH))}
    offset = draw(st.integers(LEAST_EASTER_OFFSET, MOST_EASTER_OFFSET))
    asked: dict[str, Any] = draw(
        st.sampled_from(
            [
                {"recurs": "once", "year": year, "month": month, "day": 28},
                {"recurs": "yearly", **on_date},
                {"recurs": "easter", "easter_offset": offset},
                {"recurs": "yearly_weekday", "month": month, **on_weekday, **which},
                {"recurs": "monthly_weekday", **on_weekday, **which},
                {"recurs": "weekday_from", **on_date, **on_weekday},
                {"recurs": "weekday_from", "month": 12, "day": 29, **on_weekday},
            ]
        )
    )
    if asked["recurs"] != "once":
        # Two years or more, so that it always comes.
        asked["first_year"] = draw(st.sampled_from([None, 1, 1219, 1220, 9998]))
        last = draw(st.sampled_from([None, 2, 1221, 1222, 9999]))
        if last is None or last > (asked["first_year"] or 1):
            asked["last_year"] = last
    return Recurrence(**asked)


@st.composite
def near(draw: st.DrawFn) -> SagaDate:
    year = draw(st.sampled_from([1, 2, 1218, 1219, 1220, 1221, 1222, 9998, 9999]))
    month = draw(st.integers(1, 12))
    day = draw(st.integers(1, days_in_month(year, month)))
    return on(year, month, day, night=draw(st.booleans()))


@PURE_MEMORY
@given(recurrences(), near())
@example(Recurrence(recurs="easter", easter_offset=0), on(72, 4, 1))
def test_the_next_day_agrees_with_stepping_to_it(
    recurrence: Recurrence, after: SagaDate
) -> None:
    found = next_after(recurrence, after)
    assert found is None or (found > after and not found.night)
    first, last = recurrence.years
    day = after if after.year >= first else on(first - 1, 12, 31)
    for _ in range(800):
        if (day.year, day.month, day.day) == (9999, 12, 31):
            break
        day = days_later(day, 1)
        if falls_on(recurrence, day):
            assert found == on(day.year, day.month, day.day)
            return
    else:
        assert last < day.year
    assert found is None


def plainly_falls(recurrence: Recurrence, date: SagaDate) -> bool:
    """Whether it falls on `date`, by what its way says, in few steps and slowly."""
    first, last = recurrence.years
    if not first <= date.year <= last:
        return False

    def is_its_date(day: SagaDate) -> bool:
        asked = (recurrence.month, recurrence.day)
        moved = asked == (2, 29) and days_in_month(day.year, 2) == 28
        return (day.month, day.day) == ((2, 28) if moved else asked)

    def back(days: int) -> SagaDate | None:
        begun = (date.year, date.month) == (1, 1) and date.day <= days
        return None if begun else days_later(date, -days)

    if recurrence.recurs in ("once", "yearly"):
        return is_its_date(date)
    if recurrence.recurs == "easter":
        assert recurrence.easter_offset is not None
        found = days_later(easter(date.year), recurrence.easter_offset)
        return (found.month, found.day) == (date.month, date.day)
    if weekday(date) != recurrence.weekday:
        return False
    if recurrence.recurs == "weekday_from":
        return any(day and is_its_date(day) for day in map(back, range(7)))
    if recurrence.month not in (None, date.month):
        return False
    if recurrence.which == "last":
        return date.day + 7 > days_in_month(date.year, date.month)
    return recurrence.which == len(range(date.day, 0, -7))


@PURE_MEMORY
@given(recurrences(), near())
def test_falling_on_a_day_is_what_its_way_says(
    recurrence: Recurrence, start: SagaDate
) -> None:
    for month in range(1, 13):
        for day in range(1, days_in_month(start.year, month) + 1):
            date = on(start.year, month, day, night=start.night)
            assert falls_on(recurrence, date) == plainly_falls(recurrence, date), date


def test_only_29_february_moves_in_a_year_without_it() -> None:
    assert date_in(1220, 2, 29) == on(1220, 2, 29)
    assert date_in(1221, 2, 29) == on(1221, 2, 28)
    for month, day in ((2, 30), (4, 31), (4, 0)):
        with pytest.raises(ValueError):
            date_in(1221, month, day)


ONCE: dict[str, Any] = {"recurs": "once", "year": 1221, "month": 6, "day": 10}
YEARLY: dict[str, Any] = {"recurs": "yearly", "month": 9, "day": 29}
EASTER: dict[str, Any] = {"recurs": "easter", "easter_offset": -2}
NTH: dict[str, Any] = {
    "recurs": "yearly_weekday",
    "month": 10,
    "weekday": "friday",
    "which": "last",
}
MONTHLY: dict[str, Any] = {"recurs": "monthly_weekday", "weekday": "monday", "which": 1}


@pytest.mark.parametrize(
    ("asked", "patch", "field"),
    [
        (ONCE, {"recurs": "leak"}, "recurs"),
        (ONCE, {"year": None}, "year"),
        (ONCE, {"year": 0}, "year"),
        (ONCE, {"year": 10_000}, "year"),
        (ONCE, {"month": 2, "day": 29}, "day"),
        (ONCE, {"first_year": 1221}, "first_year"),
        (ONCE, {"last_year": 1221}, "last_year"),
        (ONCE, {"weekday": "friday"}, "weekday"),
        (YEARLY, {"year": 1221}, "year"),
        (YEARLY, {"month": None}, "month"),
        (YEARLY, {"day": None}, "day"),
        (YEARLY, {"month": 13}, "month"),
        (YEARLY, {"month": True}, "month"),
        (YEARLY, {"month": 1.0}, "month"),
        (YEARLY, {"day": 31}, "day"),
        (YEARLY, {"month": 2, "day": 30}, "day"),
        (YEARLY, {"easter_offset": 0}, "easter_offset"),
        (YEARLY, {"first_year": 0}, "first_year"),
        (YEARLY, {"last_year": 10_000}, "last_year"),
        (YEARLY, {"first_year": 1222, "last_year": 1221}, "last_year"),
        (EASTER, {"easter_offset": None}, "easter_offset"),
        (EASTER, {"easter_offset": -81}, "easter_offset"),
        (EASTER, {"easter_offset": 251}, "easter_offset"),
        (EASTER, {"month": 3}, "month"),
        (NTH, {"weekday": "leak"}, "weekday"),
        (NTH, {"which": None}, "which"),
        (NTH, {"which": 5}, "which"),
        (NTH, {"which": 0}, "which"),
        (NTH, {"which": True}, "which"),
        (NTH, {"which": Decimal(1)}, "which"),
        (NTH, {"day": 1}, "day"),
        (MONTHLY, {"month": 1}, "month"),
        (MONTHLY, {"weekday": None}, "weekday"),
        (LATE_MONDAY, {"which": 1}, "which"),
        # It lands on 3 January 1222.
        (LATE_MONDAY, {"first_year": 1221, "last_year": 1221}, "last_year"),
        (LATE_MONDAY, {"weekday": "tuesday", "last_year": 1}, "last_year"),
    ],
)
def test_an_impossible_way_of_recurring_is_refused_at_its_field(
    asked: dict[str, Any], patch: dict[str, Any], field: str
) -> None:
    Recurrence(**asked)
    with pytest.raises(BadField) as raised:
        Recurrence(**{**asked, **patch})
    assert raised.value.path == (field,)
    assert "leak" not in str(raised.value)


@pytest.mark.parametrize("name", WEEKDAYS)
@pytest.mark.parametrize("day", range(24, 32))
def test_an_event_is_refused_only_in_a_year_it_never_comes(name: str, day: int) -> None:
    """Every start of a year there is: 28 years, and the calendar's two ends."""
    for year in (*range(1201, 1229), 1, 9999):
        asked: dict[str, Any] = {**LATE_MONDAY, "weekday": name, "day": day}
        comes = bool(days_of(Recurrence(**asked), year))
        if comes:
            Recurrence(**asked, first_year=year, last_year=year)
        else:
            with pytest.raises(BadField):
                Recurrence(**asked, first_year=year, last_year=year)


@pytest.mark.parametrize("which", ["true", "1.0", '"1"'])
def test_json_gives_which_as_a_whole_number_or_last(which: str) -> None:
    """Pydantic reads what comes from a pack, a seat or a saved saga."""
    said = '{"recurs": "monthly_weekday", "weekday": "monday", "which": %s}'
    reader = TypeAdapter(Recurrence)
    assert reader.validate_json(said % 1) == FIRST_MONDAY
    assert reader.validate_json(said % '"last"').which == "last"
    with pytest.raises(ValidationError):
        reader.validate_json(said % which)
