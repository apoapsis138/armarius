"""Adding, changing, deleting, Revealing and Hiding a Calendar entry, at the
port: what a storyguide who runs it is asked, and the one Command their answers
become."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final, Literal, cast

from ..calendarium import (
    MONTHS,
    WHICH,
    days_between,
    easter,
    next_after,
    weekday,
)
from ..catalog import Catalog
from ..commands import (
    MOST_COVENANTS_TOLD,
    AddCalendarEntry,
    DeleteCalendarEntry,
    EditCalendarEntry,
    HideCalendarEntry,
    RecordsRead,
    RevealCalendarEntry,
)
from ..records import (
    FIRST_YEAR,
    LAST_YEAR,
    LEAP_YEAR,
    LEAST_EASTER_OFFSET,
    MOST_DAY_NAME,
    MOST_EASTER_OFFSET,
    NEEDS,
    UNNAMED,
    WEEKDAYS,
    BadField,
    CalendarEntry,
    Covenant,
    DayMark,
    Recurrence,
    Recurs,
    SagaDate,
    Weekday,
    Which,
    days_in_month,
    one_line,
)
from ..seats import Viewer, readable, seen
from ..store import SagaReads
from .almanac import SmallCalendar, almanac, is_short_number, typed_date
from .deleting import for_good
from .forms import Answer, Asked, Choice, FormRequest, Given, Question, actor_for
from .move_forms import NO_SUCH_DAY, date_question

_RECURS: Final[Mapping[Recurs, str]] = {
    "once": "Once",
    "yearly": "Every year, on a date",
    "easter": "Every year, counted from Easter",
    "yearly_weekday": "Every year, on a weekday of a month",
    "monthly_weekday": "Every month, on a weekday",
    "weekday_from": "Every year, on the first weekday on or after a date",
}
_KINDS: Final[Mapping[DayMark, str]] = {
    "neither": "Neither",
    "holy_day": "Holy day",
    "evil_day": "Evil day",
}
#: What a tick box for a covenant is answered under, before the covenant's id.
_TOLD = "told:"
_CLOSED = "Only the storyguide sees it until it is Revealed."


@dataclass(frozen=True, slots=True, kw_only=True)
class _Start:
    """What a form starts from, whatever is answered."""

    name: str
    recurrence: Recurrence
    day_kind: DayMark
    #: The day another way of recurring is filled in from.
    day: SagaDate
    calendar: SmallCalendar


@dataclass(frozen=True, slots=True, kw_only=True)
class AddEntryForm:
    """A new Calendar entry, which every storyguide runs."""

    #: The day it starts from; None for today.
    day: SagaDate | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        days = almanac(saga, viewer, catalog)
        day, actor = self.day or days.now, actor_for(viewer)
        start = _Start(
            name="",
            recurrence=Recurrence(
                recurs="once", year=day.year, month=day.month, day=day.day
            ),
            day_kind="neither",
            day=day,
            calendar=days.calendar(),
        )

        def build(given: Given) -> AddCalendarEntry:
            return AddCalendarEntry(
                actor=actor,
                name=one_line(str(given["name"])),
                recurrence=_recurrence(given),
                day_kind=cast("DayMark", given["day_kind"]),
            )

        return FormRequest(
            title="Add Calendar Entry",
            asks=lambda given: _asks(given, start, _CLOSED),
            build=build,
            confirm="Add",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditEntryForm:
    entry_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = _run_by(saga, viewer, self.entry_id)
            if found is None:
                return None
            days = almanac(saga, viewer, catalog)
        (old, read), actor = found, actor_for(viewer)
        start = _Start(
            name=old.name,
            recurrence=old.recurrence,
            day_kind=old.day_kind,
            day=_starts_on(old.recurrence, days.now),
            calendar=days.calendar(),
        )

        def build(given: Given) -> EditCalendarEntry:
            return EditCalendarEntry(
                actor=actor,
                read=read,
                entry_id=old.id,
                name=one_line(str(given["name"])),
                recurrence=_recurrence(given),
                day_kind=cast("DayMark", given["day_kind"]),
            )

        return FormRequest(
            title="Edit Calendar Entry",
            asks=lambda given: _asks(given, start, "" if old.known else _CLOSED),
            build=build,
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteEntryForm:
    entry_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        del catalog
        with saga.snapshot():
            found = _run_by(saga, viewer, self.entry_id)
            if found is None:
                return None
            entry, read = found
            ends = for_good(saga, viewer, entry.id)
        command = DeleteCalendarEntry(
            actor=actor_for(viewer), read=read, entry_id=entry.id
        )
        asked = Asked(
            questions=(),
            says=f"Every day it falls on goes, with each aura's rating for it.\n{ends}",
        )
        return FormRequest(
            title=f"Delete {entry.name}?",
            asks=lambda _: asked,
            build=lambda _: command,
            confirm="Delete",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RevealEntryForm:
    """Whether to show the players an entry, and which covenants' Diaries get a
    line for it."""

    entry_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        del catalog
        with saga.snapshot():
            found = _run_by(saga, viewer, self.entry_id)
            if found is None or found[0].known:
                return None
            covenants = [c for c in readable(saga, Covenant, viewer) if viewer.runs(c)]
        (entry, read), actor = found, actor_for(viewer)
        covenants.sort(key=lambda each: (each.name.casefold(), each.id))
        boxes = tuple(
            Question(
                key=f"{_TOLD}{each.id}",
                label=each.name or UNNAMED,
                kind="yes_no",
                now=False,
            )
            for each in covenants
        )
        says = f"The players will see {entry.name} on the calendar."
        if boxes:
            says += " Tick each covenant whose Diary gets a line for it."

        def asks(given: Given) -> Asked:
            many = sum(map(bool, given.values())) > MOST_COVENANTS_TOLD
            problem = f"Tick no more than {MOST_COVENANTS_TOLD} covenants."
            return Asked(questions=boxes, says=says, problem=problem if many else "")

        def build(given: Given) -> RevealCalendarEntry:
            return RevealCalendarEntry(
                actor=actor,
                read=read,
                entry_id=entry.id,
                covenant_ids=tuple(
                    key.removeprefix(_TOLD) for key, told in given.items() if told
                ),
            )

        return FormRequest(
            title="Reveal the Calendar Entry",
            asks=asks,
            build=build,
            confirm="Reveal",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class HideEntryForm:
    """Closing an entry to the players again, made at once."""

    entry_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        del catalog
        found = _run_by(saga, viewer, self.entry_id)
        if found is None or not found[0].known:
            return None
        entry, read = found
        command = HideCalendarEntry(
            actor=actor_for(viewer), read=read, entry_id=entry.id
        )
        return FormRequest(
            title=f"Hide {entry.name}",
            asks=lambda _: Asked(questions=()),
            build=lambda _: command,
            confirm="Hide",
        )


def _starts_on(of: Recurrence, now: SagaDate) -> SagaDate:
    """The day a form for it starts from: its own if it falls once, else the
    next it falls on, or today once it has no more."""
    if of.recurs != "once":
        return next_after(of, now) or now
    assert of.year is not None and of.month is not None and of.day is not None
    return SagaDate(year=of.year, month=of.month, day=of.day)


def _run_by(
    saga: SagaReads, viewer: Viewer, entry_id: str
) -> tuple[CalendarEntry, RecordsRead] | None:
    """The entry, for a viewer who runs it; None for any other."""
    stored = seen(viewer, saga, entry_id)
    if stored is None or not isinstance(stored.record, CalendarEntry):
        return None
    if not viewer.runs(stored.record):
        return None
    return stored.record, RecordsRead({entry_id: stored.version})


def _asks(given: Given, start: _Start, says: str) -> Asked:
    recurs = _pick("recurs", "Recurs", start.recurrence.recurs, _RECURS)
    way = cast("Recurs", _said(given, recurs))
    questions = [
        Question(key="name", label="Name", kind="text", now=start.name),
        recurs,
        *_about(way, given, start),
        Question(
            key="day_kind",
            label="Kind of day",
            kind="pick",
            now=start.day_kind,
            choices=tuple(Choice(value=k, label=label) for k, label in _KINDS.items()),
            note="A holy or evil day counts as one for the rules, whether or not "
            "the players know of it.",
        ),
    ]
    answers = {each.key: _said(given, each) for each in questions}
    return Asked(questions=tuple(questions), says=says, problem=_problem(answers))


def _said(given: Given, question: Question) -> Answer:
    answer = given.get(question.key)
    if answer is None or not question.fits(answer):
        return question.now
    return answer


def _about(way: Recurs, given: Given, start: _Start) -> list[Question]:
    """What that way of recurring is asked, and the years it may fall in."""
    if way == "once":
        return [date_question("Date", given, start.day, start.calendar)[0]]
    kept = start.recurrence if start.recurrence.recurs == way else _filled(way, start)
    asked = [_ASKED[name](kept) for name in NEEDS[way]]
    return [
        *asked,
        _year("first_year", "First year", start.recurrence.first_year),
        _year("last_year", "Last year", start.recurrence.last_year),
    ]


def _filled(way: Recurs, start: _Start) -> Recurrence:
    """That way of recurring, so that it falls on the day the form starts from.
    It has no first or last year, as it may fall in none of those answered."""
    day = start.day
    which: Which = "last" if day.day > 28 else cast("Which", (day.day - 1) // 7 + 1)
    offset = days_between(easter(day.year), day)
    offset = min(max(offset, LEAST_EASTER_OFFSET), MOST_EASTER_OFFSET)
    needs = NEEDS[way]
    return Recurrence(
        recurs=way,
        month=day.month if "month" in needs else None,
        day=day.day if "day" in needs else None,
        weekday=weekday(day) if "weekday" in needs else None,
        which=which if "which" in needs else None,
        easter_offset=offset if "easter_offset" in needs else None,
    )


def _pick(
    key: str, label: str, now: object, choices: Mapping[Recurs, str] | dict[str, str]
) -> Question:
    return Question(
        key=key,
        label=label,
        kind="pick",
        now=str(now),
        choices=tuple(
            Choice(value=value, label=said) for value, said in choices.items()
        ),
    )


def _year(key: str, label: str, now: int | None) -> Question:
    return Question(
        key=key,
        label=label,
        kind="short_text",
        now="" if now is None else str(now),
        example="None",
    )


_ASKED: Final[Mapping[str, Callable[[Recurrence], Question]]] = {
    "month": lambda of: _pick(
        "month", "Month", of.month, {str(at): name for at, name in enumerate(MONTHS, 1)}
    ),
    "day": lambda of: Question(key="day", label="Day", kind="number", now=of.day or 1),
    "which": lambda of: _pick(
        "which",
        "Which",
        of.which,
        {str(which): words.capitalize() for which, words in WHICH.items()},
    ),
    "weekday": lambda of: _pick(
        "weekday", "Weekday", of.weekday, {day: day.capitalize() for day in WEEKDAYS}
    ),
    "easter_offset": lambda of: Question(
        key="easter_offset",
        label="Days from Easter",
        kind="number",
        now=of.easter_offset or 0,
        note="Below zero is before Easter: Good Friday is -2.",
    ),
}


def _problem(answers: Given) -> str:
    """Why no entry may be what is answered; empty if one may."""
    name = one_line(str(answers["name"]))
    if not name:
        return "Name: say what it is called."
    if len(name) > MOST_DAY_NAME:
        return f"Name: no more than {MOST_DAY_NAME} letters."
    for key, label in (("first_year", "First year"), ("last_year", "Last year")):
        if _year_said(answers, key) == "wrong":
            return f"{label}: a year from {FIRST_YEAR} to {LAST_YEAR}, or nothing."
    try:
        _recurrence(answers)
    except BadField as error:
        return _why(error.path[0], answers)
    return ""


def _why(field: str | int, answers: Given) -> str:
    """What is wrong with the answer to `field`, in the form's own words."""
    match field:
        case "year":
            return f"Date: {NO_SUCH_DAY}"
        case "day":
            month = int(str(answers["month"]))
            most = days_in_month(LEAP_YEAR, month)
            return f"Day: {MONTHS[month - 1]} has days from 1 to {most}."
        case "easter_offset":
            return (
                f"Days from Easter: from {LEAST_EASTER_OFFSET} to {MOST_EASTER_OFFSET}."
            )
        case _:
            first, last = (str(answers[key]) for key in ("first_year", "last_year"))
            if first.strip() and last.strip() and int(last) < int(first):
                return "Last year: it is before the first."
            return "It never falls in the years it has."


def _year_said(answers: Given, key: str) -> int | None | Literal["wrong"]:
    words = str(answers.get(key, "")).strip()
    if not words:
        return None
    if not is_short_number(words):
        return "wrong"
    return year if FIRST_YEAR <= (year := int(words)) <= LAST_YEAR else "wrong"


def _recurrence(answers: Given) -> Recurrence:
    """How it recurs as answered; BadField if nothing recurs so."""
    way = cast("Recurs", answers["recurs"])
    if way == "once":
        date = typed_date(str(answers["date"]))
        if date is None:
            raise BadField(NO_SUCH_DAY, "year")
        return Recurrence(recurs=way, year=date.year, month=date.month, day=date.day)
    which = answers.get("which")
    return Recurrence(
        recurs=way,
        month=int(str(answers["month"])) if "month" in answers else None,
        day=cast("int | None", answers.get("day")),
        weekday=cast("Weekday | None", answers.get("weekday")),
        which=None
        if which is None
        else "last"
        if which == "last"
        else cast("Which", int(str(which))),
        easter_offset=cast("int | None", answers.get("easter_offset")),
        first_year=cast("int | None", _year_said(answers, "first_year")),
        last_year=cast("int | None", _year_said(answers, "last_year")),
    )
