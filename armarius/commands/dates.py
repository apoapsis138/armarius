"""Moving the Saga date, each move one Command from the host's desktop or a
storyguide's Remote seat (ADR 0048). A move reads the whole saga, so it is
refused if anything changed since it was asked for, and the writer keeps a
snapshot from before it for `UndoAdvance`.

Pattern: Strategy. What falls due as days pass, and a season's work, are plain
lists of functions that each rule adds its own to, run in one loop, since their
order matters and any of them may stop the move.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from itertools import chain
from typing import ClassVar, Final

from ..calendarium import (
    SeasonYear,
    first_morning,
    in_words,
    last_night,
    next_season,
    nights_between,
    season_of,
)
from ..catalog import Catalog
from ..diary_lines import DiaryKind, DiaryLine
from ..records import (
    LAST_YEAR,
    MOST_YEARS_AHEAD,
    SEASONS,
    UNNAMED,
    Book,
    Character,
    DaysHurt,
    Record,
    SagaDate,
    SagaInfo,
    SeasonPlan,
)
from ..rules import (
    NO_AURA,
    DieSource,
    EnteredDice,
    NeedDie,
    RuleContext,
    days_hurt_after,
    days_hurt_words,
)
from ..seats import DESKTOP, Viewer, names_known, runs_all
from ..store import SagaReads
from .bound import bound_due, waiting_to_stay_well
from .command import (
    Actor,
    Change,
    Command,
    Move,
    Refusal,
    RollEvent,
    SagaCommand,
    Stopped,
    WholeSaga,
    WorkedOut,
)
from .conditions import conditions_due
from .disclosing import reveal, revealed_by_lesson
from .due import Due, DueSource, Offered, SeasonStep, SeasonWorking
from .fatigue import fatigue_due, fatigue_once_date_set, short_term_due
from .recovery import recovery_due, recovery_once_date_set, waiting_to_recover
from .rolling import require_entered_allowed
from .season_work import order_of, season_throws, spend_season, unready
from .vis_hunger import vis_hunger_due
from .vis_study import SeasonFaces, VisThrow

_CALENDAR_ENDS: Final = f"The calendar ends with the year {LAST_YEAR}."
_WAITS_FOR_DICE: Final = "A roll already waits for its dice, so the date rests here."

#: Every due source. Things due at one moment are worked out in this order,
#: then by record. What passes with time comes after all that can stop the move
#: before any has gone by.
DUE_SOURCES: tuple[DueSource, ...] = (
    fatigue_due,
    recovery_due,
    bound_due,
    short_term_due,
    conditions_due,
    vis_hunger_due,
)


#: The work every season advance does, in order, on the last night of the
#: season it leaves.
SEASON_STEPS: tuple[SeasonStep, ...] = (spend_season,)


class _Mover:
    """One move of the date, while it is made."""

    def __init__(
        self,
        change: Change,
        actor: Actor,
        *,
        own_dice: bool = False,
        request_id: str = "",
        entered: Mapping[str, EnteredDice] | None = None,
    ) -> None:
        self._change = change
        self._actor = actor
        self._request_id = request_id
        self._rolled_for: str | None = None
        #: Whether each die that falls due is left for the host to throw.
        self._own_dice = own_dice
        #: By character, whose die nobody else's faces may stand for.
        self._entered = entered or {}
        self._working = SeasonWorking(
            change.saga,
            self._put,
            change.dice,
            change.catalog,
            plan=self._plan,
            drop=self._drop,
            add=self._add,
            tell=self._enter,
            dice_for=self._dice_for,
        )
        #: Whether anything was put since the last Diary entry.
        self._untold = False
        #: Each with the records it is about, and those it names besides.
        self._worked: list[tuple[WorkedOut, frozenset[str], frozenset[str]]] = []
        #: By a character's id, the days hurt that are counted and not yet saved.
        #: Saved on the way, the next entry would be about them too.
        self._hurt: dict[str, DaysHurt] = {}

    @property
    def now(self) -> SagaDate:
        return self._change.saga.info().date

    def _put(self, record: Record) -> None:
        if self._change.saga.look_up(record.id) is None:
            raise RuntimeError(f"A move of the date can't add {record.id!r}.")
        self._change.write.put(record)
        self._untold = True

    def _plan(self, plan: SeasonPlan) -> str:
        self._untold = True
        reveals = revealed_by_lesson(self._change.saga, plan)
        plan_id = self._change.write.create(plan)
        reveal(self._change, reveals)
        return plan_id

    def _drop(self, plan: SeasonPlan) -> None:
        self._change.write.delete(SeasonPlan, plan.id)
        self._untold = True

    def _add(self, book: Book) -> str:
        self._untold = True
        return self._change.write.create(book)

    def _pass_to(self, date: SagaDate) -> None:
        """Rest on `date`, having counted the nights on the way for whoever is
        badly hurt as they begin."""
        if nights_between(self.now, date):
            info = self._change.saga.info()
            for stored in self._change.saga.find(Character):
                who = stored.record
                so_far = self._hurt.get(who.id, who.days_hurt)
                context = RuleContext(
                    saga=info,
                    character=replace(who, days_hurt=so_far),
                    aura=NO_AURA,
                    catalog=self._change.catalog,
                )
                counted = days_hurt_after(context, date)
                if counted is not None and counted != so_far:
                    self._hurt[who.id] = counted
        self.rest_on(date)

    def _save_days_hurt(self) -> None:
        """Save what was counted, with an entry for each person, as one about
        several would be kept from whoever may not read of them all. Only the
        Diary tells of it, as nothing fell due."""
        for character_id, counted in self._hurt.items():
            who = self._change.saga.get(Character, character_id).record
            self._put(replace(who, days_hurt=counted))
            words = f"{who.name or UNNAMED} {days_hurt_words(counted)}"
            self._change.enter(DiaryLine(words, "wound"), ())
            self._untold = False
        self._hurt.clear()

    def rest_on(self, date: SagaDate) -> None:
        self._change.write.set_info(replace(self._change.saga.info(), date=date))

    def _host_throws_for(self, record_id: str) -> bool:
        """Whether a roll due for them waits for the host's own dice. Not for a
        character the host doesn't run: they couldn't make the roll, and may not
        know that there is anyone to make it for."""
        if not self._own_dice:
            return False
        found = self._change.saga.look_up(record_id)
        return found is not None and self._change.viewer.runs(found.record)

    def _dice_for(self, record_id: str) -> DieSource:
        return self._entered.get(record_id) or self._change.dice

    def waits_for_season_dice(self) -> bool:
        """Whether the season's work throws a die the host is still to enter."""
        change = self._change
        return (
            self._own_dice
            and not self._entered
            and bool(season_throws(change.saga, change.viewer, change.catalog))
        )

    def rests_at_season_dice(self, sources: tuple[DueSource, ...]) -> bool:
        """Whether those dice are all that is left before the season's work."""
        change = self._change
        return self.waits_for_season_dice() and bool(
            season_dice_due(change.saga, change.viewer, change.catalog, sources)
        )

    def _offers(self, offered: Offered) -> bool:
        """Give the roll to whoever asked for the move, as one they made. Not
        for a character they don't run: they may not spend for them, nor know
        of them."""
        change, character = self._change, offered.character
        if not change.viewer.runs(character):
            return False
        change.rolls.append(
            RollEvent(
                change.viewer,
                character,
                offered.roll,
                shown=offered.roll,
                request_id=self._request_id,
                command=offered.judged_by(self._actor),
            )
        )
        self._rolled_for = character.id
        return True

    def refuse_waiting(self) -> None:
        """Refusal if a roll for the host's own dice waits before the move."""
        saga, catalog = self._change.saga, self._change.catalog
        waiting = chain(waiting_to_recover(saga), waiting_to_stay_well(saga, catalog))
        if any(self._host_throws_for(each) for each in waiting):
            raise Refusal(_WAITS_FOR_DICE)

    def pass_until(
        self, last: SagaDate, sources: tuple[DueSource, ...]
    ) -> Stopped | None:
        """Work out all that falls due by `last` in order of time, then rest
        there. Gives what stopped the move on the way, if anything did."""
        with self._change.saga.rereading():
            stopped = self._pass_until(last, sources)
            self._save_days_hurt()
            return stopped

    def _pass_until(
        self, last: SagaDate, sources: tuple[DueSource, ...]
    ) -> Stopped | None:
        done: set[tuple[int, tuple[SagaDate, str, str]]] = set()
        saga, catalog = self._change.saga, self._change.catalog
        while (first := _first_due(saga, catalog, last, sources)) is not None:
            number, due = first
            if (number, due.order) in done:
                raise RuntimeError(f"{due.order} is still due once worked out.")
            done.add((number, due.order))
            self._pass_to(max(self.now, due.when))
            if due.rolls and self._host_throws_for(due.record_id):
                return "dice due"
            outcome = due.work(self._working)
            self._enter(outcome.line, {due.record_id})
            if outcome.aside:
                self._enter(DiaryLine(outcome.aside, "aside"), {due.record_id})
            if outcome.offered is not None and self._offers(outcome.offered):
                return "confidence"
            if outcome.stops:
                return "something due"
        self._pass_to(last)
        return None

    def work_season(self, steps: tuple[SeasonStep, ...]) -> None:
        for step in steps:
            work = step(self._working)
            if work is not None:
                self._enter(work.line, work.about)
            elif self._untold:
                # The next entry would be about its records.
                raise RuntimeError(
                    "A season's work changed something and told nothing."
                )

    def unready(self) -> str:
        """Why the season can't end as things stand; empty if it can."""
        return unready(self._change.saga, self._change.catalog)

    def _enter(self, line: DiaryLine, about: Collection[str]) -> None:
        kept_about = self._change.enter(line, about)
        words, source = line.words, line.source
        if source is not None:
            knows = names_known(self._change.viewer, self._change.saga)
            # Whoever runs the character may not know of their book or teacher.
            if not all(map(knows, source.record_ids)):
                words = source.unnamed
        self._worked.append((WorkedOut(self.now, words), kept_about, line.named))
        self._untold = False

    def end(self, stopped: Stopped, why: str, *, tells_work: bool = True) -> None:
        """Answer the move, and if it `tells_work`, with what of it whoever asked
        may read in the Diary."""
        change = self._change
        told = tuple(
            worked
            for worked, about, named in self._worked
            if tells_work and runs_all(change.viewer, change.saga, about, named)
        )
        change.moves.append(Move(told, self.now, stopped, why, self._rolled_for))


def _first_due(
    saga: SagaReads, catalog: Catalog, last: SagaDate, sources: tuple[DueSource, ...]
) -> tuple[int, Due] | None:
    now = saga.info().date
    found = [
        (number, due)
        for number, source in enumerate(sources)
        if (due := source(saga, last, catalog)) is not None and due.when <= last
    ]
    # All that was due before now is worked out now, so at one moment.
    return min(found, key=lambda each: (max(now, each[1].when), each[0]), default=None)


def season_dice_due(
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    sources: tuple[DueSource, ...] = DUE_SOURCES,
) -> tuple[VisThrow, ...]:
    """The dice of the season's work, for those `viewer` runs, that are next to be
    thrown: it is the last night, and nothing else due by then is left to change
    who throws or how many."""
    with saga.snapshot():
        now = saga.info().date
        if now != last_night(season_of(now)) or _first_due(saga, catalog, now, sources):
            return ()
        return season_throws(saga, viewer, catalog)


def _rested(mover: _Mover) -> str:
    # Never what the move was aimed at, which can be a day only the storyguide
    # knows of.
    return f"The saga came to rest on {in_words(mover.now)}."


#: Why a move rests short of where it was aimed. They name nobody.
_WHY: Mapping[Stopped, str] = {
    "something due": "Something fell due that needs a storyguide, "
    "so the date rests there.",
    "dice due": "A roll fell due and waits for its dice, so the date rests there.",
    "confidence": "A roll was made that can take Confidence, so the date rests there.",
}


def _own_dice(change: Change, asked: bool) -> bool:
    """Whether the host throws what falls due by hand. The host app throws all
    of a move a seat asks for."""
    info = change.saga.info()
    if asked and change.viewer == DESKTOP:
        require_entered_allowed(info)
    return enters_dice_for(change.viewer, info, asked=asked)


def _entered(
    change: Change, entered: tuple[SeasonFaces, ...], sources: tuple[DueSource, ...]
) -> dict[str, EnteredDice]:
    """The faces the host read off their own dice, for each whose die the date
    rests at and nobody else. Each is thrown once here to see that the faces are
    what it takes, as a refusal after the app's own dice fell would use them up."""
    require_entered_allowed(change.saga.info())
    due = season_dice_due(change.saga, change.viewer, change.catalog, sources)
    if not due:
        raise Refusal("The season doesn't wait for any dice yet.")
    if sorted(each.character_id for each in entered) != [each.who.id for each in due]:
        raise Refusal("Enter the dice of each whose roll the season waits for.")
    fell = {each.character_id: each.faces for each in entered}
    try:
        for throw in due:
            tried = EnteredDice(fell[throw.who.id])
            throw.made(tried)
            if tried.unused:
                raise Refusal("More dice were entered than the season needed.")
    except NeedDie as need:
        raise Refusal("The season needed more dice than were entered.") from need
    except ValueError as error:
        raise Refusal(str(error)) from error
    return {who: EnteredDice(faces) for who, faces in fell.items()}


def enters_dice_for(viewer: Viewer, info: SagaInfo, *, asked: bool) -> bool:
    """Whether a move of the date `viewer` makes rests at the rolls due for
    those they run, having `asked` to or not."""
    allowed = info.who_rolls == "every" or (asked and info.who_rolls == "allowed")
    return viewer == DESKTOP and allowed


def _ends(season: SeasonYear) -> str:
    return f"{season} ends with this night. Advance Season goes on to the next."


@dataclass(frozen=True, slots=True, kw_only=True)
class Advance(Command):
    """Move the date on to `target`, or to the last night of the season if that
    comes first, working out all that falls due on the way. With `own_dice`, or
    in a saga where every die is entered, it stops at each roll."""

    takes_snapshot: ClassVar[bool] = True
    line_kind: ClassVar[DiaryKind] = "date"
    read: WholeSaga
    target: SagaDate
    own_dice: bool = False
    #: As its asker's app named it, to read again the roll the move rests at.
    request_id: str = ""
    sources: tuple[DueSource, ...] = DUE_SOURCES

    def apply(self, change: Change) -> str:
        mover = _Mover(
            change,
            self.actor,
            own_dice=_own_dice(change, self.own_dice),
            request_id=self.request_id,
        )
        if self.target <= mover.now:
            raise Refusal(f"The saga has already reached {in_words(self.target)}.")
        season = season_of(mover.now)
        end = last_night(season)
        if mover.now == end:
            raise Refusal(_ends(season))
        mover.refuse_waiting()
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
    begin the next, working out what falls due by its first morning. It is
    refused while a player's magus or companion has no plan they can carry out.
    What stops the move before the season's work ends it there, with none of that
    work done; what stops it after leaves the date on that morning. With `own_dice`
    it rests on the last night if that work throws a die for anyone the host runs,
    and goes on from there once it is asked again with the faces `entered`."""

    takes_snapshot: ClassVar[bool] = True
    line_kind: ClassVar[DiaryKind] = "date"
    read: WholeSaga
    own_dice: bool = False
    #: What the host's dice fell for each of `season_dice_due`. No seat's message
    #: carries it.
    entered: tuple[SeasonFaces, ...] = ()
    #: As its asker's app named it, to read again the roll the move rests at.
    request_id: str = ""
    sources: tuple[DueSource, ...] = DUE_SOURCES
    steps: tuple[SeasonStep, ...] = SEASON_STEPS

    def apply(self, change: Change) -> str:
        mover = _Mover(
            change,
            self.actor,
            own_dice=_own_dice(change, self.own_dice or bool(self.entered)),
            request_id=self.request_id,
            entered=_entered(change, self.entered, self.sources)
            if self.entered
            else None,
        )
        _begin_to_end(mover, self.sources)
        season = next_season(season_of(mover.now))
        stopped, why = _end_season(mover, self.sources, self.steps) or (
            "target",
            f"{season} has begun.",
        )
        mover.end(stopped, why)
        return _moved_on(mover, season)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunDowntime(Command):
    """End season after season, each as Advance Season does, until `until` has
    begun. It is refused where Advance Season would be, and what would stop or
    refuse a later one ends the run there. One Undo Advance takes back all of
    it. The answer says where it stopped, and leaves what it worked out to the
    Diary."""

    takes_snapshot: ClassVar[bool] = True
    line_kind: ClassVar[DiaryKind] = "date"
    read: WholeSaga
    until: SeasonYear
    own_dice: bool = False
    #: As its asker's app named it, to read again the roll the move rests at.
    request_id: str = ""
    sources: tuple[DueSource, ...] = DUE_SOURCES
    steps: tuple[SeasonStep, ...] = SEASON_STEPS

    def apply(self, change: Change) -> str:
        mover = _Mover(
            change,
            self.actor,
            own_dice=_own_dice(change, self.own_dice),
            request_id=self.request_id,
        )
        now = season_of(mover.now)
        if why := why_no_run(now, self.until):
            raise Refusal(why)
        _begin_to_end(mover, self.sources)
        while True:
            season = next_season(season_of(mover.now))
            short = _end_season(mover, self.sources, self.steps)
            said = _moved_on(mover, season)
            if short is None and season != self.until and (why := mover.unready()):
                short = "plans", why
            if short is not None or season == self.until:
                break
            change.enter(DiaryLine(said, "date"), ())
        stopped, why = short or ("target", f"{season} has begun.")
        mover.end(stopped, why, tells_work=False)
        return said


def seasons_between(now: SeasonYear, until: SeasonYear) -> int:
    """How many seasons end before `until` begins, from `now`; below 1 if it is
    no later."""
    ended, at = order_of(until), order_of(now)
    return (ended[0] - at[0]) * len(SEASONS) + ended[1] - at[1]


def why_no_run(now: SeasonYear, until: SeasonYear) -> str:
    """Why downtime can't run from `now` until `until`; empty if it can."""
    if seasons_between(now, until) < 1:
        return f"Downtime runs until a season after {now}."
    if until.year > LAST_YEAR:
        return _CALENDAR_ENDS
    if seasons_between(now, until) > MOST_YEARS_AHEAD * len(SEASONS):
        return f"Downtime runs at most {MOST_YEARS_AHEAD} years at once."
    return ""


def _begin_to_end(mover: _Mover, sources: tuple[DueSource, ...]) -> None:
    """Refusal if the season can't begin to end as things stand."""
    if next_season(season_of(mover.now)).year > LAST_YEAR:
        raise Refusal(_CALENDAR_ENDS)
    mover.refuse_waiting()
    if why := mover.unready():
        raise Refusal(why)
    if mover.rests_at_season_dice(sources):
        raise Refusal(_WAITS_FOR_DICE)


def _end_season(
    mover: _Mover, sources: tuple[DueSource, ...], steps: tuple[SeasonStep, ...]
) -> tuple[Stopped, str] | None:
    """End the season it is and begin the next. Gives what stopped the move and
    why, if anything did."""
    ending = season_of(mover.now)
    if stopped := mover.pass_until(last_night(ending), sources):
        return stopped, _WHY[stopped]
    if why := mover.unready():
        return "plans", why
    if mover.waits_for_season_dice():
        return "dice due", _WHY["dice due"]
    mover.work_season(steps)
    # The new season has begun before anything due by its first morning is
    # worked out, so a stop there never leaves the last one's work to be done
    # again.
    begins = first_morning(next_season(ending))
    mover.rest_on(begins)
    if stopped := mover.pass_until(begins, sources):
        return stopped, _WHY[stopped]
    return None


def _moved_on(mover: _Mover, season: SeasonYear) -> str:
    """Where a move towards `season` came to rest."""
    if season_of(mover.now) != season:
        return _rested(mover)
    return f"The saga moved on to {season}."


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDate(Command):
    """Put the saga on another day, earlier or later, with nothing worked out.
    Short-Term Fatigue passes, and what counts days counts from the new date."""

    takes_snapshot: ClassVar[bool] = True
    read_by_all: ClassVar[bool] = True
    line_kind: ClassVar[DiaryKind] = "date"
    read: WholeSaga
    target: SagaDate

    def apply(self, change: Change) -> str:
        mover = _Mover(change, self.actor)
        if self.target == mover.now:
            raise Refusal(f"The saga is already on {in_words(self.target)}.")
        was = mover.now
        mover.rest_on(self.target)
        fatigue_once_date_set(change, was)
        recovery_once_date_set(change)
        mover.end("target", "The date was set, with nothing worked out.")
        return f"The date was set by hand to {in_words(self.target)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoAdvance(SagaCommand):
    """Take back the last Advance, Advance Season or Set date, optionally
    confirming at `confirm_at`."""

    confirm_at: int | None = None
