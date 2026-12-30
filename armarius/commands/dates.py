"""Moving the Saga date, each move one Command from the host's desktop or a
storyguide's Remote seat (ADR 0048). A move reads the whole saga, so it is
refused if anything changed since it was asked for, and the writer keeps a
snapshot from before it for `UndoAdvance`.

Pattern: Strategy. What falls due as days pass, and a season's work, are plain
lists of functions that each rule adds its own to, run in one loop, since their
order matters and any of them may stop the move.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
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
from ..records import LAST_YEAR, Record, SagaDate
from ..seats import DESKTOP, runs_all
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
from .conditions import conditions_due
from .due import Due, DueSource, Working
from .fatigue import fatigue_due, fatigue_once_date_set
from .recovery import recovery_due, recovery_once_date_set
from .rolling import require_entered_allowed

#: Every due source. Things due at one moment are worked out in this order,
#: then by record.
DUE_SOURCES: tuple[DueSource, ...] = (fatigue_due, recovery_due, conditions_due)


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

    def __init__(self, change: Change, *, own_dice: bool = False) -> None:
        self._change = change
        #: Whether each die that falls due is left for the host to throw.
        self._own_dice = own_dice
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

    def refuse_waiting(self, sources: tuple[DueSource, ...]) -> None:
        """Refuse a move while a roll left for the host still waits."""
        if not self._own_dice:
            return
        waiting = (source(self._change.saga, self.now) for source in sources)
        if any(
            due.when <= self.now and self._host_throws(due) for due in waiting if due
        ):
            raise Refusal("A roll already waits for its dice, so the date rests here.")

    def _host_throws(self, due: Due) -> bool:
        """Whether `due` waits for the host's own dice. Not for a character they
        neither run nor play: they couldn't make the roll, and may not know that
        there is anyone to make it for."""
        if not (due.rolls and self._own_dice):
            return False
        found = self._change.saga.look_up(due.record_id)
        viewer = self._change.viewer
        return found is not None and viewer.standing(found.record) != "anyone"

    def pass_until(
        self, last: SagaDate, sources: tuple[DueSource, ...]
    ) -> Stopped | None:
        """Work out all that falls due by `last` in order of time, then rest
        there. Gives what stopped the move on the way, if anything did."""
        with self._change.saga.rereading():
            return self._pass_until(last, sources)

    def _pass_until(
        self, last: SagaDate, sources: tuple[DueSource, ...]
    ) -> Stopped | None:
        done: set[tuple[int, tuple[SagaDate, str, str]]] = set()
        while (first := self._first_due(last, sources)) is not None:
            number, due = first
            if (number, due.order) in done:
                raise RuntimeError(f"{due.order} is still due once worked out.")
            done.add((number, due.order))
            self.rest_on(max(self.now, due.when))
            if self._host_throws(due):
                return "dice due"
            outcome = due.work(self._working)
            self._enter(outcome.words, {due.record_id})
            if outcome.stops:
                return "something due"
        self.rest_on(last)
        return None

    def _first_due(
        self, last: SagaDate, sources: tuple[DueSource, ...]
    ) -> tuple[int, Due] | None:
        found = [
            (number, due)
            for number, source in enumerate(sources)
            if (due := source(self._change.saga, last)) is not None and due.when <= last
        ]
        # All that was due before now is worked out now, so at one moment.
        return min(
            found, key=lambda each: (max(self.now, each[1].when), each[0]), default=None
        )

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


#: Why a move rests short of where it was aimed. They name nobody.
_WHY: Mapping[Stopped, str] = {
    "something due": "Something fell due that needs a storyguide, "
    "so the date rests there.",
    "dice due": "A roll fell due and waits for its dice, so the date rests there.",
}


def _own_dice(change: Change, asked: bool) -> bool:
    """Whether the host throws what falls due by hand. The host app throws all
    of a move a seat asks for."""
    if change.viewer != DESKTOP:
        return False
    info = change.saga.info()
    if asked:
        require_entered_allowed(info)
    return asked or info.who_rolls == "every"


def _ends(season: SeasonYear) -> str:
    return f"{season} ends with this night. Advance Season goes on to the next."


@dataclass(frozen=True, slots=True, kw_only=True)
class Advance(Command):
    """Move the date on to `target`, or to the last night of the season if that
    comes first, working out all that falls due on the way. With `own_dice`, or
    in a saga where every die is entered, it stops at each roll."""

    takes_snapshot: ClassVar[bool] = True
    read: WholeSaga
    target: SagaDate
    own_dice: bool = False
    sources: tuple[DueSource, ...] = DUE_SOURCES

    def apply(self, change: Change) -> str:
        mover = _Mover(change, own_dice=_own_dice(change, self.own_dice))
        if self.target <= mover.now:
            raise Refusal(f"The saga has already reached {in_words(self.target)}.")
        season = season_of(mover.now)
        end = last_night(season)
        if mover.now == end:
            raise Refusal(_ends(season))
        mover.refuse_waiting(self.sources)
        if stopped := mover.pass_until(min(self.target, end), self.sources):
            mover.end(stopped, _WHY[stopped])
        elif self.target > end:
            mover.end("season's end", _ends(season))
        else:
            mover.end("target", "The date reached the day asked for.")
        return _rested(mover)


@dataclass(frozen=True, slots=True, kw_only=True)
class AdvanceSeason(Command):
    """Move the date on to the season's last night, do the season's work, and
    begin the next, working out what falls due by its first morning. What stops
    the move before the season's work ends it there, with none of that work done;
    what stops it after leaves the date on that morning."""

    takes_snapshot: ClassVar[bool] = True
    read: WholeSaga
    own_dice: bool = False
    sources: tuple[DueSource, ...] = DUE_SOURCES
    steps: tuple[SeasonStep, ...] = SEASON_STEPS

    def apply(self, change: Change) -> str:
        mover = _Mover(change, own_dice=_own_dice(change, self.own_dice))
        ending = season_of(mover.now)
        season = next_season(ending)
        if season.year > LAST_YEAR:
            raise Refusal(f"The calendar ends with the year {LAST_YEAR}.")
        mover.refuse_waiting(self.sources)
        if stopped := mover.pass_until(last_night(ending), self.sources):
            mover.end(stopped, _WHY[stopped])
            return _rested(mover)
        mover.work_season(self.steps)
        # The new season has begun before anything due by its first morning is
        # worked out, so a stop there never leaves the last one's work to be done
        # again.
        begins = first_morning(season)
        mover.rest_on(begins)
        if stopped := mover.pass_until(begins, self.sources):
            mover.end(stopped, _WHY[stopped])
        else:
            mover.end("target", f"{season} has begun.")
        return f"The saga moved on to {season}."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDate(Command):
    """Put the saga on another day, earlier or later, with nothing worked out.
    Short-Term Fatigue passes, and what counts days counts from the new date."""

    takes_snapshot: ClassVar[bool] = True
    read: WholeSaga
    target: SagaDate

    def apply(self, change: Change) -> str:
        mover = _Mover(change)
        if self.target == mover.now:
            raise Refusal(f"The saga is already on {in_words(self.target)}.")
        mover.rest_on(self.target)
        fatigue_once_date_set(change)
        recovery_once_date_set(change)
        mover.end("target", "The date was set, with nothing worked out.")
        return f"The date was set by hand to {in_words(self.target)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoAdvance(SagaCommand):
    """Take back the last Advance, Advance Season or Set date, optionally
    confirming at `confirm_at`."""

    confirm_at: int | None = None
