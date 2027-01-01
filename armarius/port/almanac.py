"""What the days of a saga hold for one viewer: its Calendar entries, the
events of its sources and what they may know falls due on them. The month
on show and the forms that move the date both read it, so they agree."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Final, Literal, get_args

from ..calendarium import (
    MONTHS,
    WHICH,
    days_between,
    falls_between,
    last_night,
    next_after,
    next_morning,
    next_night,
    season_of,
    weekday,
)
from ..catalog import Catalog, Event
from ..commands import condition_clears_on, falls_short
from ..records import (
    FIRST_YEAR,
    LAST_YEAR,
    UNNAMED,
    CalendarEntry,
    Character,
    Recurrence,
    SagaDate,
    SagaInfo,
    days_in_month,
    days_until,
)
from ..rules import (
    NO_AURA,
    RuleContext,
    has_days,
    next_hard_travel,
    recoveries_due,
    unsettled_hungers,
)
from ..seats import Viewer, readable
from ..store import SagaReads

#: What a day is marked with: a holy or evil day, a Calendar entry, something
#: that falls due, or an event that makes it no particular kind of day.
DayMarkKind = Literal["holy_day", "evil_day", "entry", "due", "event"]
#: The order in which a day's own are told.
_ORDER: Final[tuple[DayMarkKind, ...]] = get_args(DayMarkKind)
#: The most said of what is on the way to one day.
MOST_ON_THE_WAY: Final = 12
#: What falls due that is a roll.
RECOVERY: Final = "Recovery roll"
STAYS_WELL: Final = "Stamina roll"
_NUMBERS: Final = [
    "No",
    "One",
    "Two",
    "Three",
    "Four",
    "Five",
    "Six",
    "Seven",
    "Eight",
    "Nine",
    "Ten",
    "Eleven",
    "Twelve",
]


def day_and_month(date: SagaDate) -> str:
    """Such as "10 June"."""
    return f"{date.day} {MONTHS[date.month - 1]}"


def full_date(date: SagaDate) -> str:
    """Such as "10 June 1220"."""
    return f"{day_and_month(date)} {date.year}"


def short_date(date: SagaDate) -> str:
    """Such as "Wed 10 June"."""
    return f"{weekday(date)[:3].capitalize()} {day_and_month(date)}"


def days_in_words(days: int) -> str:
    """Such as "Eight days", to open a sentence."""
    return so_many(days, "day")


def so_many(count: int, what: str) -> str:
    """Such as "Eight plans", to open a sentence."""
    number = _NUMBERS[count] if count < len(_NUMBERS) else str(count)
    return f"{number} {what}{'' if count == 1 else 's'}"


def recurs_in_brief(of: Recurrence) -> str:
    """Such as "every month, third Thursday"."""
    month = "" if of.month is None else MONTHS[of.month - 1]
    on = "" if of.weekday is None else of.weekday.capitalize()
    if of.which is not None:
        on = f"{WHICH[of.which]} {on}"
    match of.recurs:
        case "once":
            return "once"
        case "yearly":
            return f"every year, {of.day} {month}"
        case "easter":
            return f"every year, {_from_easter(of.easter_offset or 0)}"
        case "yearly_weekday":
            return f"every year, {on} of {month}"
        case "monthly_weekday":
            return f"every month, {on}"
        case "weekday_from":
            return f"every year, first {on} on or after {of.day} {month}"


def _from_easter(offset: int) -> str:
    if not offset:
        return "Easter Sunday"
    days = days_in_words(abs(offset)).lower()
    return f"{days} {'after' if offset > 0 else 'before'} Easter Sunday"


def years_in_brief(of: Recurrence) -> str:
    """Such as "1220 to 1240"; empty for one with no first or last year."""
    first, last = of.first_year, of.last_year
    if first is None:
        return "" if last is None else f"until {last}"
    if last is None:
        return f"from {first}"
    return str(first) if first == last else f"{first} to {last}"


@dataclass(frozen=True, slots=True)
class Happening:
    """One thing on one day."""

    date: SagaDate
    mark: DayMarkKind
    name: str
    #: The entry or event it is; None for what falls due.
    of: CalendarEntry | Event | None = None
    #: What falls due, and on whom.
    due: tuple[str, str] = ("", "")
    #: The other kind of day, where one source says holy and another evil.
    also: DayMarkKind | None = None

    @property
    def order(self) -> tuple[SagaDate, int, str, str]:
        kept = "" if self.of is None else self.of.id
        return self.date, _ORDER.index(self.mark), self.name.casefold(), kept


@dataclass(frozen=True, slots=True, kw_only=True)
class Almanac:
    """What one viewer may know of the saga's days, read in one snapshot."""

    now: SagaDate
    #: Whether the viewer may move the date.
    runs: bool
    entries: tuple[CalendarEntry, ...]
    events: tuple[Event, ...]
    #: In order of time. One already due is due now. A player is told only of
    #: their own characters' hunger for vis.
    due: tuple[Happening, ...]
    change_counter: int

    @property
    def season_ends(self) -> SagaDate:
        return last_night(season_of(self.now))

    def calendar(self) -> SmallCalendar:
        marked: dict[tuple[Recurrence, DayMarkKind], None] = {
            (each.recurrence, _mark(each)): None
            for each in (*self.entries, *self.events)
            if _mark(each) != "event"
        }
        for each in self.due:
            on = each.date
            once = Recurrence(recurs="once", year=on.year, month=on.month, day=on.day)
            marked[once, "due"] = None
        return SmallCalendar(today=self.now, marked=tuple(marked))

    def reaches(self, target: SagaDate) -> bool:
        """Whether a move may end at `target`: later, and within the season."""
        return self.runs and self.now < target <= self.season_ends

    def between(self, start: SagaDate, end: SagaDate) -> list[Happening]:
        """All from the day of `start` to that of `end`, in order."""
        found = _falling((*self.entries, *self.events), start, end)
        found += [
            each
            for each in self.due
            if days_between(start, each.date) >= 0 <= days_between(each.date, end)
        ]
        return _each_event_once(found)

    def coming(self) -> list[Happening]:
        """Each entry and event once, on its next day this season."""
        found = [
            Happening(day, _mark(each), each.name, each)
            for each in (*self.entries, *self.events)
            if (day := next_after(each.recurrence, self.now)) is not None
            and day <= self.season_ends
        ]
        return _each_event_once(found)

    def on_the_way(self, target: SagaDate) -> list[Happening]:
        """What comes after today and before `target`, and what a move to
        `target` works out."""
        return [
            each
            for each in self.between(self.now, target)
            if (
                each.date <= target
                if each.mark == "due"
                else days_between(self.now, each.date) > 0 and each.date < target
            )
        ]


def _falling(
    found: tuple[CalendarEntry | Event, ...], start: SagaDate, end: SagaDate
) -> list[Happening]:
    return [
        Happening(day, _mark(each), each.name, each)
        for each in found
        for day in falls_between(each.recurrence, start, end)
    ]


def happenings_on(
    day: SagaDate, entries: tuple[CalendarEntry, ...], events: tuple[Event, ...]
) -> list[Happening]:
    """Each of them that falls on `day`, in order."""
    return _each_event_once(_falling((*entries, *events), day, day))


def in_lines(happenings: list[Happening]) -> tuple[str, ...]:
    """Each on a line under its date, and how many more once there are many."""
    told = [f"{day_and_month(each.date)}, {each.name}" for each in happenings]
    left = len(told) - MOST_ON_THE_WAY
    return (*told[:MOST_ON_THE_WAY], *([f"and {left} more"] if left > 0 else []))


def almanac(saga: SagaReads, viewer: Viewer, catalog: Catalog) -> Almanac:
    with saga.snapshot():
        info, counted = saga.info(), saga.change_counter
        entries = tuple(readable(saga, CalendarEntry, viewer))
        characters = [
            each for each in readable(saga, Character, viewer) if has_days(each)
        ]
        due: list[Happening] = []
        for character in characters:
            runs = viewer.runs(character)
            if runs:
                due += _due_on(character, info.date, saga, viewer, catalog)
            # The troupe's are every player's, and so no one's own.
            if runs or viewer.is_player(character.owner):
                due += _hungers_on(character, info, catalog)
    return Almanac(
        now=info.date,
        runs=viewer.role == "storyguide",
        entries=entries,
        events=catalog.events,
        due=tuple(sorted(due, key=lambda each: each.order)),
        change_counter=counted,
    )


def _due_on(
    character: Character,
    now: SagaDate,
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
) -> Iterator[Happening]:
    who = character.name or UNNAMED
    found = [(when, RECOVERY) for when, _ in recoveries_due(character)]
    short = falls_short(saga, catalog, character.id, viewer)
    if short is not None and short.place_name is not None:
        found.append((last_night(season_of(now)), STAYS_WELL))
    if (tires := next_hard_travel(character)) is not None:
        found.append((tires, "Hard travel"))
    found += [
        (when, f"{held.name} ends")
        for held in character.conditions
        if (when := condition_clears_on(held)) is not None
    ]
    for when, what in found:
        yield _falls_due(max(now, when), what, who)


def _hungers_on(
    character: Character, info: SagaInfo, catalog: Catalog
) -> Iterator[Happening]:
    """What the season's last night settles, unless they consume a pawn first."""
    context = RuleContext(saga=info, character=character, aura=NO_AURA, catalog=catalog)
    night = last_night(season_of(info.date))
    for form in unsettled_hungers(context):
        what = f"Hunger for {form.capitalize()} vis"
        yield _falls_due(night, what, character.name or UNNAMED)


def _falls_due(when: SagaDate, what: str, who: str) -> Happening:
    return Happening(when, "due", f"{what}: {who}", due=(what, who))


def _mark(of: CalendarEntry | Event) -> DayMarkKind:
    if of.day_kind != "neither":
        return of.day_kind
    return "entry" if isinstance(of, CalendarEntry) else "event"


def _each_event_once(found: list[Happening]) -> list[Happening]:
    """In order, with one of each name the saga's sources give one day, of both
    kinds if they differ. What a storyguide entered is always kept."""
    told: list[Happening] = []
    named: dict[tuple[SagaDate, str], int] = {}
    for each in sorted(found, key=lambda each: each.order):
        if isinstance(each.of, Event):
            if (said := (each.date, each.name.casefold())) in named:
                first = told[named[said]]
                if each.mark not in (first.mark, "event"):
                    told[named[said]] = replace(first, also=each.mark)
                continue
            named[said] = len(told)
        told.append(each)
    return told


@dataclass(frozen=True, slots=True, kw_only=True)
class SmallMonth:
    title: str
    #: As `month_number` gives them; None past the ends of the calendar.
    before: int | None
    after: int | None
    #: How many squares come before its first day, in weeks from Sunday.
    blanks: int
    #: What is typed for each of its days.
    days: tuple[str, ...]
    #: The marks on each of them, in the same order.
    marks: tuple[tuple[DayMarkKind, ...], ...]
    #: Today's place among its days; None for a month without it.
    today: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SmallCalendar:
    """What a date is chosen on: any month of it, worked out when it is turned
    to."""

    today: SagaDate
    marked: tuple[tuple[Recurrence, DayMarkKind], ...]

    def month(self, number: int) -> SmallMonth:
        days = days_of(number)
        on: dict[int, set[DayMarkKind]] = {}
        for recurrence, mark in self.marked:
            for date in falls_between(recurrence, days[0], days[-1]):
                on.setdefault(date.day, set()).add(mark)
        return SmallMonth(
            title=month_title(number),
            before=turned(number, -1),
            after=turned(number, 1),
            blanks=blanks_before(days[0]),
            days=tuple(full_date(each) for each in days),
            marks=tuple(
                tuple(sorted(on.get(each.day, ()), key=_ORDER.index)) for each in days
            ),
            today=self.today.day - 1 if month_number(self.today) == number else None,
        )


def month_number(date: SagaDate) -> int:
    """The month of `date`, counted from the first of the year 0."""
    return date.year * 12 + date.month - 1


def month_title(number: int) -> str:
    return f"{MONTHS[number % 12]} {number // 12}"


def days_of(number: int) -> tuple[SagaDate, ...]:
    """The morning of each day of that month."""
    year, month = number // 12, number % 12 + 1
    return tuple(
        SagaDate(year=year, month=month, day=day)
        for day in range(1, days_in_month(year, month) + 1)
    )


def turned(number: int, by: int) -> int | None:
    """The month `by` months on; None past the ends of the calendar."""
    return number + by if in_calendar(number + by) else None


def in_calendar(number: int) -> bool:
    return FIRST_YEAR <= number // 12 <= LAST_YEAR


def blanks_before(first: SagaDate) -> int:
    return -days_until(first, "sunday") % 7


def typed_date(words: str) -> SagaDate | None:
    """The morning of the day typed, such as "18 June 1220", "18 Jun 1220" or
    "June 18, 1220"; None if it is no day of the calendar."""
    said = words.replace(",", " ").split()
    if len(said) != 3:
        return None
    day, month, year = said if said[0][:1].isdecimal() else (said[1], said[0], said[2])
    begins = month.casefold().rstrip(".")
    months = [
        number
        for number, name in enumerate(MONTHS, 1)
        if len(begins) >= 3 and name.casefold().startswith(begins)
    ]
    if len(months) != 1 or not (is_short_number(day) and is_short_number(year)):
        return None
    try:
        return SagaDate(year=int(year), month=months[0], day=int(day))
    except ValueError:
        return None


def is_short_number(words: str) -> bool:
    """Whether that is a whole number of at most four digits."""
    return words.isascii() and words.isdecimal() and len(words) <= 4


def next_moment(after: SagaDate) -> SagaDate | None:
    """The night of a day, and the morning after a night; None once the calendar
    has ended."""
    return next_morning(after) if after.night else next_night(after)
