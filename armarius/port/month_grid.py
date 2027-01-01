"""The Calendarium's month as one viewer may have it: each day with what falls
on it, what a move there passes, and where the date may be moved on to.

Pattern: Composite, a month of days of events, which a calendar look draws
without asking what is in it (Strategy).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

from ..calendarium import days_between, last_night, season_of, weekday
from ..catalog import Catalog
from ..records import CalendarEntry, SagaDate, Season
from ..seats import Viewer
from ..store import SagaReads
from .almanac import (
    Almanac,
    DayMarkKind,
    Happening,
    almanac,
    blanks_before,
    days_of,
    full_date,
    in_calendar,
    in_lines,
    month_number,
    month_title,
    next_moment,
    recurs_in_brief,
    short_date,
    turned,
    years_in_brief,
)
from .calendar_entry_form import (
    AddEntryForm,
    DeleteEntryForm,
    EditEntryForm,
    HideEntryForm,
    RevealEntryForm,
)
from .forms import Act
from .move_forms import UNDO_ADVANCE, AdvanceForm, SetDateForm, UndoAdvanceForm
from .sheet import Fact

_ADD = "Add Entry"
_KINDS: Final[dict[DayMarkKind, str]] = {
    "holy_day": "Holy day",
    "evil_day": "Evil day",
    "entry": "Calendar entry",
    "due": "Falls due",
    "event": "Event",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class DayEventView:
    """One thing on one day."""

    name: str
    mark: DayMarkKind
    #: What it is, such as "Calendar entry, holy day".
    kind: str
    #: The other kind of day it is, if its sources differ.
    also: DayMarkKind | None = None
    facts: tuple[Fact, ...] = ()
    #: Who else can't see it; empty for what the players see too.
    note: str = ""
    acts: tuple[Act, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class DayView:
    number: int
    title: str
    subtitle: str
    is_today: bool
    is_sunday: bool
    events: tuple[DayEventView, ...]
    #: How far it is from today; empty for today.
    away: str
    on_the_way: tuple[str, ...] = ()
    #: Moving the date to it; None where a move can't end there.
    advance: Act | None = None
    add: Act | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class UntilView:
    """Somewhere the date may be moved on to."""

    group: Literal["next", "events", "end"]
    name: str
    date: str
    away: str
    mark: DayMarkKind | None
    act: Act


@dataclass(frozen=True, slots=True, kw_only=True)
class MonthGridView:
    title: str
    #: As `month_number` counts them; the others are None at the calendar's ends.
    month: int
    before: int | None
    after: int | None
    #: The season its first day is in.
    season: Season
    year: int
    #: How many squares come before its first day, in weeks from Sunday.
    blanks: int
    days: tuple[DayView, ...]
    acts: tuple[Act, ...] = ()
    #: Empty for someone who can't move the date.
    until: tuple[UntilView, ...] = ()


def month_grid(
    saga: SagaReads, viewer: Viewer, catalog: Catalog, month: int | None
) -> MonthGridView:
    """That month, or this one for None or a month outside the calendar."""
    with saga.snapshot():
        days, moved_at = almanac(saga, viewer, catalog), saga.undoable_at
    if month is None or not in_calendar(month):
        month = month_number(days.now)
    dates = days_of(month)
    on: dict[int, list[Happening]] = {}
    for each in days.between(dates[0], dates[-1]):
        on.setdefault(each.date.day, []).append(each)
    season = season_of(dates[0])
    acts = (
        Act(label=_ADD, form=AddEntryForm()),
        Act(label="Set Date", form=SetDateForm()),
        *(
            [Act(label=UNDO_ADVANCE, form=UndoAdvanceForm(moved_at=moved_at))]
            if moved_at
            else []
        ),
    )
    return MonthGridView(
        title=month_title(month),
        month=month,
        before=turned(month, -1),
        after=turned(month, 1),
        season=season.season,
        year=season.year,
        blanks=blanks_before(dates[0]),
        days=tuple(_day(date, on.get(date.day, []), days, viewer) for date in dates),
        acts=acts if days.runs else (),
        until=_until(days),
    )


def _day(date: SagaDate, on: list[Happening], days: Almanac, viewer: Viewer) -> DayView:
    away, goes = days_between(days.now, date), days.reaches(date)
    season = season_of(date)
    last = days_between(date, last_night(season)) == 0
    within = f"the last day of {season.season}" if last else f"in {season.season}"
    return DayView(
        number=date.day,
        title=full_date(date),
        subtitle=f"{weekday(date).capitalize()}, {within}",
        is_today=away == 0,
        is_sunday=weekday(date) == "sunday",
        events=tuple(_event(each, days, viewer) for each in on),
        away=_away(away) if away >= 0 else f"{_away(-away)} ago",
        on_the_way=in_lines(days.on_the_way(date)) if goes else (),
        advance=Act(
            label="Advance Here",
            form=AdvanceForm(target=date),
            in_full=f"Advance to {full_date(date)}",
        )
        if goes
        else None,
        add=Act(
            label=_ADD,
            form=AddEntryForm(day=date),
            in_full=f"Add an entry on {full_date(date)}",
        )
        if days.runs
        else None,
    )


def _away(days: int) -> str:
    return f"{days} day{'' if days == 1 else 's'}" if days else ""


def _event(each: Happening, days: Almanac, viewer: Viewer) -> DayEventView:
    if each.of is None:
        return DayEventView(name=each.name, mark=each.mark, kind=_KINDS[each.mark])
    recurrence = each.of.recurrence
    facts = [Fact(label="Recurs", value=recurs_in_brief(recurrence))]
    if years := years_in_brief(recurrence):
        facts.append(Fact(label="Years", value=years))
    kind = _KINDS[each.mark]
    if each.also:
        kind = f"{kind}, {_KINDS[each.also].lower()}"
    closed = isinstance(each.of, CalendarEntry) and not each.of.known
    if isinstance(each.of, CalendarEntry) and each.mark != "entry":
        kind = f"Calendar entry, {kind.lower()}"
    return DayEventView(
        name=each.name,
        mark=each.mark,
        also=each.also,
        kind=kind,
        facts=tuple(facts),
        note="Only the storyguide sees it." if closed and days.runs else "",
        acts=_entry_acts(each.of, viewer) if isinstance(each.of, CalendarEntry) else (),
    )


def _entry_acts(entry: CalendarEntry, viewer: Viewer) -> tuple[Act, ...]:
    if not viewer.runs(entry):
        return ()
    shown = (
        Act(
            label="Hide",
            form=HideEntryForm(entry_id=entry.id),
            in_full=f"Hide {entry.name}",
        )
        if entry.known
        else Act(
            label="Reveal",
            form=RevealEntryForm(entry_id=entry.id),
            in_full=f"Reveal {entry.name}",
        )
    )
    return (
        shown,
        Act(
            label="Edit",
            form=EditEntryForm(entry_id=entry.id),
            in_full=f"Edit {entry.name}",
        ),
        Act(
            label="Delete",
            form=DeleteEntryForm(entry_id=entry.id),
            in_full=f"Delete {entry.name}",
            intent="take_off",
        ),
    )


def _until(days: Almanac) -> tuple[UntilView, ...]:
    found: list[UntilView] = []

    def offer(
        group: Literal["next", "events", "end"],
        name: str,
        target: SagaDate | None,
        mark: DayMarkKind | None = None,
    ) -> None:
        if target is None or not days.reaches(target):
            return
        away = days_between(days.now, target)
        found.append(
            UntilView(
                group=group,
                name=name,
                date=short_date(target),
                away=_away(away) or "tonight",
                mark=mark,
                act=Act(
                    label=name,
                    form=AdvanceForm(target=target),
                    in_full=f"Advance to {full_date(target)}",
                ),
            )
        )

    soon = next_moment(days.now)
    offer("next", "Next morning" if days.now.night else "Nightfall", soon)
    if days.due:
        first = days.due[0]
        # What is due already is met by the shortest move there is.
        when = soon if first.date <= days.now else first.date
        offer("next", f"Next thing due: {', '.join(first.due)}", when, "due")
    for each in days.coming():
        offer("events", each.name, each.date, each.mark)
    offer("end", "Season's end", days.season_ends)
    return tuple(found)
