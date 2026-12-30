"""Moving the Saga date, each move one Command from the host's desktop or a
storyguide's Remote seat (ADR 0048). A move reads the whole saga, so it is
refused if anything changed since it was asked for, and the writer keeps a
snapshot from before it for `UndoAdvance`.

Pattern: Strategy. What falls due as days pass, and a season's work, are plain
lists of functions that each rule adds its own to, run in one loop, since their
order matters and any of them may stop the move.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass, replace
from typing import ClassVar

from ..calendarium import (
    SeasonYear,
    first_morning,
    in_words,
    last_night,
    next_season,
    season_of,
)
from ..catalog import Catalog
from ..records import LAST_YEAR, Record, SagaDate
from ..rules import DieSource
from ..seats import runs_all
from ..store import SagaReads
from .command import (
    Change,
    Command,
    Move,
    Refusal,
    SagaCommand,
    Stopped,
    WholeSaga,
    WorkedOut,
)


@dataclass(frozen=True, slots=True)
class Working:
    """What is worked out as the date moves has this to work with. It isn't
    told who asked for the move, and has no way to send them a roll: they may
    not be able to read whom it is about, so its words say what was thrown."""

    #: The saga, dated to the moment being worked out.
    saga: SagaReads
    #: Changes a character or covenant the saga has. What a move works out
    #: changes nothing else, and adds none.
    put: Callable[[Record], None]
    dice: DieSource
    catalog: Catalog


@dataclass(frozen=True, slots=True)
class Outcome:
    """What came of something that fell due. Its words are only about the record
    it fell due on and those it changed, since who may read them is settled by
    those."""

    words: str
    #: Whether the storyguide is needed before the date moves any further.
    stops: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Due:
    """Something that falls due: at sunrise if `when` is a day, at sunset if it
    is a night."""

    when: SagaDate
    record_id: str
    #: Tells apart what falls due on one record at one moment.
    thing: str = ""
    #: Works it out, so that it is due no longer.
    work: Callable[[Working], Outcome]

    @property
    def order(self) -> tuple[SagaDate, str, str]:
        """What a due source with several gives the first of."""
        return self.when, self.record_id, self.thing


#: The first thing due by the end of a span of time, given the saga, whose date
#: the span begins at, and its last moment. What is due at the saga's own date
#: or earlier counts, since a move can stop before all of one moment is worked
#: out, and a season begins with its first morning still to be.
DueSource = Callable[[SagaReads, SagaDate], Due | None]

#: Every due source. Things due at one moment are worked out in this order,
#: then by record.
DUE_SOURCES: tuple[DueSource, ...] = ()


@dataclass(frozen=True, slots=True)
class SeasonWork:
    """What a season's work came to. Who may read its words is settled by the
    records they are about, along with those it changed."""

    words: str
    #: The ids of every record its words tell of, changed or not.
    about: frozenset[str]


#: A season's work: it makes its changes and tells of them, or gives None if it
#: changed nothing and has nothing to tell.
SeasonStep = Callable[[Working], SeasonWork | None]

#: The work every season advance does, in order, on the last night of the
#: season it leaves.
SEASON_STEPS: tuple[SeasonStep, ...] = ()


class _Mover:
    """One move of the date, while it is made."""

    def __init__(self, change: Change) -> None:
        self._change = change
        self._working = Working(change.saga, self._put, change.dice, change.catalog)
        #: Whether anything was put since the last Diary entry.
        self._untold = False
        #: Each with the records it is about.
        self._worked: list[tuple[WorkedOut, frozenset[str]]] = []

    @property
    def now(self) -> SagaDate:
        return self._change.saga.info().date

    def _put(self, record: Record) -> None:
        if self._change.saga.look_up(record.id) is None:
            raise RuntimeError(f"A move of the date can't add {record.id!r}.")
        self._change.write.put(record)
        self._untold = True

    def rest_on(self, date: SagaDate) -> None:
        self._change.write.set_info(replace(self._change.saga.info(), date=date))

    def pass_until(self, last: SagaDate, sources: tuple[DueSource, ...]) -> bool:
        """Work out all that falls due by `last` in order of time, then rest
        there. False if something stopped the move on the way."""
        done: set[tuple[int, tuple[SagaDate, str, str]]] = set()
        while (first := self._first_due(last, sources)) is not None:
            number, due = first
            if (number, due.order) in done:
                raise RuntimeError(f"{due.order} is still due once worked out.")
            done.add((number, due.order))
            self.rest_on(max(self.now, due.when))
            outcome = due.work(self._working)
            self._enter(outcome.words, {due.record_id})
            if outcome.stops:
                return False
        self.rest_on(last)
        return True

    def _first_due(
        self, last: SagaDate, sources: tuple[DueSource, ...]
    ) -> tuple[int, Due] | None:
        found = [
            (number, due)
            for number, source in enumerate(sources)
            if (due := source(self._change.saga, last)) is not None and due.when <= last
        ]
        return min(found, key=lambda each: (each[1].when, each[0]), default=None)

    def work_season(self, steps: tuple[SeasonStep, ...]) -> None:
        for step in steps:
            if (work := step(self._working)) is not None:
                self._enter(work.words, work.about)
            elif self._untold:
                # The next entry would be about its records.
                raise RuntimeError(
                    "A season's work changed something and told nothing."
                )

    def _enter(self, words: str, about: Collection[str]) -> None:
        kept_about = self._change.enter(words, about)
        self._worked.append((WorkedOut(self.now, words), kept_about))
        self._untold = False

    def end(self, stopped: Stopped, why: str) -> None:
        """Answer the move with what of it whoever asked may read in the Diary."""
        change = self._change
        told = tuple(
            worked
            for worked, about in self._worked
            if runs_all(change.viewer, change.saga, about)
        )
        change.moves.append(Move(told, self.now, stopped, why))


def _rested(mover: _Mover) -> str:
    # Never what the move was aimed at, which can be a day only the storyguide
    # knows of.
    return f"The saga came to rest on {in_words(mover.now)}."


_SOMETHING_DUE = "Something fell due that needs a storyguide, so the date rests there."


def _ends(season: SeasonYear) -> str:
    return f"{season} ends with this night. Advance Season goes on to the next."


@dataclass(frozen=True, slots=True, kw_only=True)
class Advance(Command):
    """Move the date on to `target`, or to the last night of the season if that
    comes first, working out all that falls due on the way."""

    takes_snapshot: ClassVar[bool] = True
    read: WholeSaga
    target: SagaDate
    sources: tuple[DueSource, ...] = DUE_SOURCES

    def apply(self, change: Change) -> str:
        mover = _Mover(change)
        if self.target <= mover.now:
            raise Refusal(f"The saga has already reached {in_words(self.target)}.")
        season = season_of(mover.now)
        end = last_night(season)
        if mover.now == end:
            raise Refusal(_ends(season))
        if not mover.pass_until(min(self.target, end), self.sources):
            mover.end("something due", _SOMETHING_DUE)
        elif self.target > end:
            mover.end("season's end", _ends(season))
        else:
            mover.end("target", "The date reached the day asked for.")
        return _rested(mover)


@dataclass(frozen=True, slots=True, kw_only=True)
class AdvanceSeason(Command):
    """Move the date on to the season's last night, do the season's work, and
    begin the next. What stops the move on the way ends it there, with none of
    the season's work done."""

    takes_snapshot: ClassVar[bool] = True
    read: WholeSaga
    sources: tuple[DueSource, ...] = DUE_SOURCES
    steps: tuple[SeasonStep, ...] = SEASON_STEPS

    def apply(self, change: Change) -> str:
        mover = _Mover(change)
        ending = season_of(mover.now)
        season = next_season(ending)
        if season.year > LAST_YEAR:
            raise Refusal(f"The calendar ends with the year {LAST_YEAR}.")
        if not mover.pass_until(last_night(ending), self.sources):
            mover.end("something due", _SOMETHING_DUE)
            return _rested(mover)
        mover.work_season(self.steps)
        mover.rest_on(first_morning(season))
        mover.end("target", f"{season} has begun.")
        return f"The saga moved on to {season}."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDate(Command):
    """Put the saga on another day, earlier or later, with nothing worked out."""

    takes_snapshot: ClassVar[bool] = True
    read: WholeSaga
    target: SagaDate

    def apply(self, change: Change) -> str:
        mover = _Mover(change)
        if self.target == mover.now:
            raise Refusal(f"The saga is already on {in_words(self.target)}.")
        mover.rest_on(self.target)
        mover.end("target", "The date was set, with nothing worked out.")
        return f"The date was set by hand to {in_words(self.target)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoAdvance(SagaCommand):
    """Take back the last Advance, Advance Season or Set date, optionally
    confirming at `confirm_at`."""

    confirm_at: int | None = None
