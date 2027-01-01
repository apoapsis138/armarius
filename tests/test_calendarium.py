"""The Julian calendar, Easter and the reckoning, against published tables and
stepping one day at a time."""

from __future__ import annotations

from itertools import pairwise
from typing import get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st

from armarius.calendarium import (
    SeasonYear,
    Weekday,
    days_between,
    days_later,
    easter,
    first_morning,
    last_night,
    later,
    next_season,
    season_of,
    weekday,
)
from armarius.records import SEASONS, SagaDate, Season, days_in_month


def on(year: int, month: int, day: int, *, night: bool = False) -> SagaDate:
    return SagaDate(year=year, month=month, day=day, night=night)


@st.composite
def dates(draw: st.DrawFn, last_year: int = 9999) -> SagaDate:
    year, month = draw(st.integers(1, last_year)), draw(st.integers(1, 12))
    day = draw(st.integers(1, days_in_month(year, month)))
    return on(year, month, day, night=draw(st.booleans()))


def stepped(date: SagaDate) -> SagaDate:
    """The day after `date`, by turning the page rather than by arithmetic."""
    if date.day < days_in_month(date.year, date.month):
        return on(date.year, date.month, date.day + 1, night=date.night)
    if date.month < 12:
        return on(date.year, date.month + 1, 1, night=date.night)
    return on(date.year + 1, 1, 1, night=date.night)


@pytest.mark.parametrize(
    ("year", "month", "day"),
    [
        (1220, 2, 31),
        (1221, 2, 29),
        (1220, 13, 1),
        (1220, 0, 1),
        (1220, 4, 31),
        (1220, 1, 0),
        (0, 1, 1),
        (10_000, 1, 1),
    ],
)
def test_a_date_the_calendar_lacks_is_refused(year: int, month: int, day: int):
    with pytest.raises(ValueError):
        on(year, month, day)


def test_every_fourth_year_is_a_leap_year_and_a_day_comes_before_its_night():
    leaps = [year for year in range(1196, 1206) if days_in_month(year, 2) == 29]
    assert leaps == [1196, 1200, 1204]
    assert days_in_month(1600, 2) == days_in_month(1700, 2) == 29
    morning, night = on(1220, 2, 29), on(1220, 2, 29, night=True)
    assert on(1220, 2, 28, night=True) < morning < night < on(1220, 3, 1)
    assert on(1219, 12, 31, night=True) < on(1220, 1, 1)


#: The Sunday letters of each year of the 28-year cycle: Encyclopaedia
#: Britannica, 11th ed. (1911), "Calendar", Table I, first column. A leap
#: year has two, the first until the end of February.
SUNDAY_LETTERS = [
    *(*"BAG", "FE", *"DCB", "AG", *"FED", "CB", *"AGF", "ED"),
    *(*"CBA", "GF", *"EDC", "BA", *"GFE", "DC"),
]

#: The letter of the first of each month, January first: Table II there. The
#: letters run from A to G and begin again.
MONTH_LETTERS = "ADDGBEGCFADF"

#: Easter's full moon by golden number, from the first: the verse "Nonae
#: Aprilis norunt quinos" (St Gallen, Codex Sangallensis 378, p. 28).
EASTER_MOONS = [
    *((4, 5), (3, 25), (4, 13), (4, 2), (3, 22), (4, 10), (3, 30), (4, 18)),
    *((4, 7), (3, 27), (4, 15), (4, 4), (3, 24), (4, 12), (4, 1), (3, 21)),
    *((4, 9), (3, 29), (4, 17)),
]


WEEK_FROM_SUNDAY = ("sunday", *get_args(Weekday)[:-1])


def tabled_weekday(date: SagaDate) -> str:
    """The weekday of `date` read from the Sunday letters."""
    letters = SUNDAY_LETTERS[(date.year - 1) % 28]
    sunday = letters[0] if date.month < 3 else letters[-1]
    letter = ord(MONTH_LETTERS[date.month - 1]) + date.day - 1
    return WEEK_FROM_SUNDAY[(letter - ord(sunday)) % 7]


def test_every_months_first_falls_on_the_weekday_the_sunday_letters_give():
    for year in range(1, 10_000):
        for month in range(1, 13):
            first = on(year, month, 1)
            assert weekday(first) == tabled_weekday(first), first


def test_easter_is_the_first_sunday_after_its_tabled_moon():
    assert easter(1220) == on(1220, 3, 29)
    for year in range(1, 10_000):
        day = stepped(on(year, *EASTER_MOONS[year % 19]))
        while tabled_weekday(day) != "sunday":
            day = stepped(day)
        assert easter(year) == day, year


@given(dates(last_year=9990), st.integers(0, 1500))
def test_days_between_two_dates_is_the_days_stepped(start: SagaDate, count: int):
    end = start
    for _ in range(count):
        end = stepped(end)
    assert days_between(start, end) == count == -days_between(end, start)
    assert days_later(start, count) == end
    assert days_later(end, -count) == start
    names = get_args(Weekday)
    assert names.index(weekday(end)) == (names.index(weekday(start)) + count) % 7


@given(dates(last_year=9998))
def test_a_week_month_and_season_later_count_by_the_calendar(start: SagaDate):
    assert days_between(start, later(start, "week")) == 7
    for end, months in ((later(start, "month"), 1), (later(start, "season"), 3)):
        turned = (end.year - start.year) * 12 + end.month - start.month
        assert turned == months
        assert end.day == min(start.day, days_in_month(end.year, end.month))
        assert end.night == start.night


def test_a_day_the_later_month_lacks_falls_on_its_last():
    assert later(on(1220, 1, 31), "month") == on(1220, 2, 29)
    assert later(on(1221, 1, 31), "month") == on(1221, 2, 28)
    assert later(on(1220, 11, 30), "season") == on(1221, 2, 28)
    assert later(on(1220, 3, 10), "month") == on(1220, 4, 10)
    assert later(on(1220, 3, 10), "season") == on(1220, 6, 10)


def test_winter_keeps_the_year_it_began_in():
    winter = SeasonYear("Winter", 1220)
    assert first_morning(winter) == on(1220, 12, 1)
    assert season_of(on(1221, 1, 1)) == season_of(on(1221, 2, 28)) == winter
    assert last_night(winter) == on(1221, 2, 28, night=True)
    assert last_night(SeasonYear("Winter", 1219)) == on(1220, 2, 29, night=True)
    assert str(next_season(winter)) == "Spring 1221"


def test_the_calendar_opens_in_the_winter_of_the_year_before():
    winter = SeasonYear("Winter", 0)
    assert season_of(on(1, 1, 1)) == winter
    assert first_morning(winter) == on(1, 1, 1)
    assert last_night(winter) == on(1, 2, 28, night=True)
    with pytest.raises(ValueError):
        last_night(SeasonYear("Autumn", 0))


@given(st.sampled_from(SEASONS), st.integers(1, 9998))
def test_the_seasons_meet_with_no_day_between(season: Season, year: int):
    now = SeasonYear(season, year)
    then = next_season(now)
    assert season_of(first_morning(now)) == season_of(last_night(now)) == now
    assert days_between(last_night(now), first_morning(then)) == 1


def test_four_seasons_make_a_year():
    run = [SeasonYear("Spring", 1220)]
    for _ in range(4):
        run.append(next_season(run[-1]))
    assert [each.season for each in run] == [*SEASONS, "Spring"]
    assert all(first_morning(now) < first_morning(then) for now, then in pairwise(run))
    assert run[-1].year == 1221


def test_the_calendar_ends_with_the_year_9999():
    last = SeasonYear("Winter", 9999)
    assert last_night(last) == on(9999, 12, 31, night=True)
    for past in (
        lambda: first_morning(next_season(last)),
        lambda: days_later(on(9999, 12, 31), 1),
        lambda: days_later(on(1, 1, 1), -1),
        lambda: later(on(9999, 12, 1), "month"),
    ):
        with pytest.raises(ValueError):
            past()
