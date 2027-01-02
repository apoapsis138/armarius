"""The forms that plan a character's seasons: one planned, changed or dropped,
and what they do with a season nobody planned (DE p. 376).

Pattern: Builder. Plan Season asks for the season and where it is spent, and
leaves the rest to the activity's own questions (`season_questions`). What is
wrong with the answers is what the Command itself would be refused for.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import ClassVar, Final

from ..calendarium import SeasonYear, days_in, next_season, season_of
from ..catalog import Catalog
from ..commands import (
    PlanSeason,
    RecordsRead,
    Refusal,
    Refused,
    SeasonRuling,
    SetDefaultPlan,
    auras_today,
)
from ..commands.season_plans import (
    BookTaken,
    TooLittleWork,
    has_same_book,
    home_place,
)
from ..commands.season_work import order_of, season_problem, when
from ..records import (
    LAST_YEAR,
    MOST_YEARS_AHEAD,
    RULED_QUALITY,
    UNNAMED,
    Activity,
    ActivityName,
    SeasonPlan,
    is_same_activity,
)
from ..rules import (
    LIKELY,
    NO_TIME_LOST,
    NOT_GIVEN,
    RuleContext,
    TimeLost,
    activity_label,
    default_activity,
    has_days,
    season_gains,
    season_hindrance,
    season_label,
    seasons_of_work,
    stopped,
    subject_label,
    subject_score,
    subject_xp,
    time_lost,
    unsettled,
    with_gains,
    within_year,
    words_of_lost,
)
from ..seats import Viewer
from ..store import SagaReads
from .book_questions import BOOKS_OFFERED, the_work
from .creation import called, text
from .entry_choices import Asking
from .forms import (
    OUT_OF_DATE,
    ActForm,
    ActRequest,
    Answer,
    Asked,
    Choice,
    FormRequest,
    Question,
)
from .lesson_questions import LESSONS_OFFERED
from .lessons import read_lessons
from .places import with_aura
from .reveals import Exposed, agreed_by_lessons, told_by_lessons
from .season_plans import how_far
from .season_questions import (
    SOLITARY,
    SORTS,
    Asks,
    Began,
    Doing,
    Offered,
    Planner,
    as_planned,
)
from .shared_questions import CHURCH, QUALITY_NOTES, SHARED_OFFERED, quality_key
from .sheet import SEASON_KINDS, Entry, Fact, Group, SectionView, Summary
from .subject import Subject, subject
from .vis_questions import VIS_OFFERED

#: Each thing a season may be spent at, in the order they are offered.
OFFERED: Final[Mapping[ActivityName, Offered]] = {
    **SOLITARY,
    **VIS_OFFERED,
    **SHARED_OFFERED,
    **LESSONS_OFFERED,
    **BOOKS_OFFERED,
}
#: Those somebody may do by default.
DEFAULTS_OFFERED: Final[Mapping[ActivityName, Offered]] = {
    name: each for name, each in OFFERED.items() if each.usual
}

RULING: Final = "Storyguide's Ruling"
_ONCE, _SEVERAL, _UNTIL, _REST = "once", "several", "until", "rest"
#: The value of a Place nobody has said, which no record has for an id.
_UNSAID: Final = "(unsaid)"
#: The value of what the rule says, and how it is listed.
BY_RULE: Final = "by_rule"
BY_RULE_ENTRY: Final = Entry(key=BY_RULE, cells=("As the rules suggest",))
#: How many of the activities someone last spent a season at are listed first.
_MOST_RECENT: Final = 3


def planner(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> tuple[Subject, tuple[SeasonPlan, ...]] | None:
    """The character as one who may plan their seasons read them, with every
    plan they have; None for anyone else, and for the dead."""
    with saga.snapshot():
        found = subject(saga, viewer, character_id, catalog, "In Play")
        if found is None or not has_days(found.character):
            return None
        stored = saga.season_plans(character_id=character_id)
    versions = {each.record.id: each.version for each in stored}
    read = RecordsRead({**found.read.versions, **versions})
    return replace(found, read=read), tuple(each.record for each in stored)


def last_before(season: SeasonYear, plans: tuple[SeasonPlan, ...]) -> SeasonPlan | None:
    """What they did last, or are to do, before that season, if Plan Season can
    ask for the same again."""
    before = [
        (each, each.activity.name)
        for each in plans
        if each.activity and order_of(when(each)) < order_of(season)
    ]
    return before[-1][0] if before and before[-1][1] in OFFERED else None


def _has_no_place(plan: SeasonPlan) -> bool:
    """Whether what is planned says nothing of where anything else would be."""
    return plan.activity is None or plan.activity.is_taken


def rest_of_run(
    season: SeasonYear, plans: tuple[SeasonPlan, ...]
) -> tuple[SeasonPlan, ...]:
    """What is planned for that season and for those of its run after it."""
    held = next((each for each in plans if when(each) == season), None)
    if held is None or held.applied:
        return ()
    return tuple(
        each
        for each in plans
        if each is held
        or held.run_id
        and each.run_id == held.run_id
        and not each.applied
        and order_of(when(each)) > order_of(season)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanSeasonForm:
    """What a character is to do with a season, and with those after it."""

    character_id: str
    #: None for the first one nobody planned.
    season: SeasonYear | None = None
    #: The plans it must find there still, to change: that season's, or the rest
    #: of its run too. Empty for a season that may have none.
    changes: tuple[str, ...] = ()
    #: Whether it starts from what they did last before it.
    repeats: bool = False
    title: ClassVar[str] = "Plan Season"

    def prepare(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | Refused:
        made = self.request(saga, viewer, catalog)
        return Refused("stale", OUT_OF_DATE) if made is None else made

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            read = planner(saga, viewer, self.character_id, catalog)
            if read is None:
                return None
            found, plans = read
            now = season_of(found.context.saga.date)
            planned = {when(each): each for each in plans}
            held = planned.get(self.season) if self.season else None
            busy = {when(each) for each in plans if each.activity}
            free = [each for each in _from(now) if each not in busy]
            season = self.season or next(iter(free), None)
            open_to_it = season in free if held is None else not held.applied
            if season is None or not open_to_it:
                return None
            run = rest_of_run(season, plans)
            changing = run if len(self.changes) > 1 else run[:1]
            if self.changes and self.changes != tuple(each.id for each in changing):
                return None
            starts = last_before(season, plans) if self.repeats else held
            if self.repeats and starts is None:
                return None
            was = starts.activity if starts else None
            if was and was.name not in OFFERED:
                was = None
            began = began_from(was, starts, changing if held and held.activity else ())
            # A lesson was where its teacher was, which anything else isn't.
            stays, starts = (
                None if each and _has_no_place(each) else each
                for each in (held, starts)
            )
            places, place = _places(saga, viewer, catalog, found, starts, stays)
            lessons = read_lessons(saga, viewer, self.character_id, catalog)
            plans_it = Planner(viewer=viewer, found=found, lessons=lessons)
            asks = asks_of(saga, plans_it, began, OFFERED)
        planning = _Planning(
            found=found,
            plans=plans,
            seasons=(season,) if held else tuple(free),
            now=now,
            season=season,
            held=held,
            was=was,
            run=changing if len(changing) > 1 else (),
            fixed=next_season(season) in [when(each) for each in run]
            or bool(held and held.work and len(run) > 1),
            places=places,
            place=place,
            asks=asks,
        )

        return FormRequest(
            title=f"{self.title}: {called(found.seen)}",
            asks=lambda given: planning.worked_out(given)[0],
            build=lambda given: answered(planning.worked_out(given)[1]),
            confirm="Save",
        )


def _from(now: SeasonYear) -> list[SeasonYear]:
    """Every season that may be planned."""
    last, seasons, season = min(now.year + MOST_YEARS_AHEAD, LAST_YEAR), [now], now
    while (season := next_season(season)).year <= last:
        seasons.append(season)
    return seasons


def answered[C](command: C | None) -> C:
    """What a form's answers ask for, once every one of them is given."""
    if command is None:
        raise ValueError("Something is still to be answered.")
    return command


def began_from(
    was: Activity | None, starts: SeasonPlan | None, changes: tuple[SeasonPlan, ...]
) -> Began:
    """What each question begins with: what `was` done in the plan it `starts` from,
    where there is one."""
    if starts is None:
        return Began(activity=was, changes=changes)
    return Began(
        activity=was,
        book_id=starts.book_id,
        teacher_id=starts.teacher_id,
        covers=starts.parma_covers_students,
        work=starts.work,
        making_id=starts.making_id,
        source_ids=starts.source_ids,
        place_id=starts.place_id,
        source_quality=starts.source_quality,
        typed_teacher=starts.typed_teacher,
        typed_book=starts.typed_book,
        changes=changes,
    )


def asks_of(
    saga: SagaReads,
    planner: Planner,
    began: Began,
    offered: Mapping[ActivityName, Offered],
) -> Mapping[ActivityName, Asks]:
    """What each activity `offered` asks, the one they `began` with starting from
    that."""
    was = began.activity.name if began.activity else None
    other = Began(changes=began.changes)
    with saga.snapshot():
        return {
            name: each.reads(saga, planner, began if was == name else other)
            for name, each in offered.items()
        }


def _places(
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    found: Subject,
    was: SeasonPlan | None,
    held: SeasonPlan | None,
) -> tuple[dict[str, str], str]:
    """Each Place the asker knows of, by id, with its aura, and the one to start
    from: where it `was` spent, or where it is saved if none is said. One they
    don't know of is as if none was said."""
    with saga.snapshot():
        named = places_known(saga, viewer, catalog)
        saved = held.place_id if held else None
        if held is None:
            saved = home_place(viewer, saga, found.character)
    for place_id in (was.place_id if was else None, saved):
        if place_id in named:
            return named, str(place_id)
    return {_UNSAID: "Not said", **named}, _UNSAID


def places_known(saga: SagaReads, viewer: Viewer, catalog: Catalog) -> dict[str, str]:
    """Each Place `viewer` knows of, by id, said with its aura."""
    with saga.snapshot():
        auras = auras_today(saga, catalog, viewer).values()
    known = {each.place.record.id: with_aura(each) for each in auras}
    return dict(sorted(known.items(), key=lambda each: each[1].casefold()))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Planning:
    """All Plan Season starts from, read in one snapshot."""

    found: Subject
    plans: tuple[SeasonPlan, ...]
    #: Those it may be for.
    seasons: tuple[SeasonYear, ...]
    now: SeasonYear
    season: SeasonYear
    held: SeasonPlan | None
    was: Activity | None
    #: What it changes of a run; empty unless it changes the rest of one.
    run: tuple[SeasonPlan, ...]
    #: Whether the next season is planned in the same run, or for work on a book,
    #: any later one.
    fixed: bool
    places: Mapping[str, str]
    place: str
    asks: Mapping[ActivityName, Asks]

    def worked_out(
        self, given: Mapping[str, Answer]
    ) -> tuple[Asked, PlanSeason | None]:
        """What is asked after `given`, and what the answers come to; None while
        one is missing."""
        asking = Asking(self.found.context, given)
        named = {
            _value(each): f"{each} (now)" if each == self.now else str(each)
            for each in self.seasons
        }
        picked = asking.pick("season", "Season", named, _value(self.season))
        season = {_value(each): each for each in self.seasons}.get(picked)
        name = pick_activity(asking, self.plans, self.was.name if self.was else "")
        at = season or self.season
        doing = self.asks[name](asking, at) if name else Doing()
        activity, tables = doing.activity, doing.tables
        place = self._place(asking, doing)
        doing, times, until = self._length(asking, doing, at)
        if name and name in RULED_QUALITY and doing.quality is not None and self._rules:
            self._source_quality(asking, name, doing.quality)
        days = self._days_away(asking, season)
        tables += self._the_work(doing, at, days)
        if season is None or activity is None or asking.problem:
            return replace(asking.asked(), tables=tables), None
        at_place = None if place == _UNSAID else place
        if at_place is None and activity.is_given and self._stays is not None:
            at_place = self._stays.place_id
        if doing.people:
            tables += doing.people(season, at_place)
        command = PlanSeason(
            actor=self.found.actor,
            read=self.found.read,
            character_id=self.found.character.id,
            season=season,
            activity=activity,
            place_id=self._place_told(place, doing),
            times=times,
            until=until,
            later=bool(self.run),
            book_id=doing.book_id,
            teacher_id=doing.teacher_id,
            teaches=doing.teaches,
            parma_covers_students=doing.covers,
            work=doing.work,
            making_id=doing.making_id,
            source_ids=doing.source_ids,
        )
        command, judged = self._ruled(asking, command, doing, days, at_place)
        self._say_how_far(asking, doing, command, at_place)
        refusal = judged if isinstance(judged, Refusal) else None
        exposed = list[Exposed]()
        if isinstance(judged, Refusal):
            asking.wrong(str(judged))
        else:
            exposed += (doing.exposes(when(each), each.place_id) for each in judged)
        asking.advice += told_by_lessons(exposed)
        command = replace(command, agreed=agreed_by_lessons(exposed))
        problem = ""
        if 0 <= days <= days_in(season):
            taken = isinstance(refusal, BookTaken)
            context = self._around(command, doing, at_place, shared=not taken)
            lost = time_lost(context.character, season, days)
            problem = season_problem(
                context, activity, season, lost, knows_source=doing.knows_source
            )
            later = unsettled(context, activity)
            if not problem or (later and problem == later.words):
                tables += would_give(context, activity, lost)
            if problem == NOT_GIVEN.words:
                # A table says so already.
                problem = ""
        return (
            replace(
                asking.asked(),
                says="" if refusal else problem,
                tables=tables,
                facts=(self._owed(season.year, refusal),),
                confirm="Save and Reveal" if any(e.now for e in exposed) else "",
            ),
            doing.partner.with_both(command) if doing.partner else command,
        )

    def _the_work(
        self, doing: Doing, season: SeasonYear, days: int
    ) -> tuple[SectionView, ...]:
        """What becomes of the book they write or copy, for an asker shown it."""
        if doing.making is None or not doing.knows_source:
            return ()
        context = doing.around(self.found.context, season, shared=True)
        away = days if 0 <= days <= days_in(season) else 0
        return the_work(context, time_lost(context.character, season, away))

    def _around(
        self,
        command: PlanSeason,
        doing: Doing,
        place_id: str | None,
        *,
        shared: bool = True,
    ) -> RuleContext:
        """All that bears on that season as it would be planned."""
        there = within_year(self.found.context, command.season, self.plans)
        there = replace(
            there,
            limit_lifted=command.may_pass(self.held),
            season_quality=doing.quality,
        )
        return doing.around(there, command.season, place_id, shared=shared)

    def _lifts(
        self,
        asking: Asking,
        command: PlanSeason,
        doing: Doing,
        days: int,
        place_id: str | None,
    ) -> bool | None:
        """Whether their storyguide lets them pass a score the season would stop
        them at, asked only if it would. None leaves it as it was ruled, which for
        the rest of a run is for each of its seasons."""
        season, activity = command.season, command.activity
        if activity is None or not 0 <= days <= days_in(season):
            return None
        context = self._around(command, doing, place_id)
        lost = time_lost(context.character, season, days)
        if season_hindrance(context, activity, lost):
            return None
        before = context.limit_lifted
        allowed = ask_to_lift(asking, context, activity, lost)
        # Left as it was, it would be for none of the seasons a new run adds.
        return None if allowed and before and command.later else allowed

    def _ruled(
        self,
        asking: Asking,
        command: PlanSeason,
        doing: Doing,
        days: int,
        place_id: str | None,
    ) -> tuple[PlanSeason, list[SeasonPlan] | Refusal]:
        """It with what their storyguide rules, who is asked only what would
        otherwise stop it, and every plan it comes to, or why it can't stand. What
        was ruled before stands, though it takes no ruling any more."""

        def around(plan: SeasonPlan) -> RuleContext:
            there = as_planned(self.found.context, plan, self.plans)
            shared = plan.book_shared
            return doing.around(there, when(plan), plan.place_id, shared=shared)

        def judged(
            ruling: SeasonRuling | None,
        ) -> tuple[PlanSeason, list[SeasonPlan] | Refusal]:
            made = replace(command, ruling=ruling)
            try:
                new = made.would_plan(
                    self.found.context,
                    self.plans,
                    around,
                    knows_source=doing.knows_source,
                )
            except Refusal as refusal:
                return made, refusal
            partner = doing.partner
            stops = partner.why_not(partner.with_both(made)) if partner else None
            return made, stops or new

        if not self._rules:
            return judged(None)
        held = self.held
        lifts = self._lifts(asking, command, doing, days, place_id)
        ruling = SeasonRuling(
            days_away=days,
            shares_book=False,
            lifts_limit=lifts,
            source_quality=self._gives(command, doing),
        )
        made, refusal = judged(ruling)
        shares = excused = None
        if isinstance(refusal, BookTaken):
            # Ticked if what was ruled is enough, and left so, it rules on no
            # season of a run that wasn't ruled on.
            _, still = judged(replace(ruling, shares_book=None))
            before = not isinstance(still, BookTaken)
            ticked = asking.yes(
                "shared", "Allow sharing the book", str(refusal), before
            )
            shares = None if ticked and before else ticked
            made, refusal = judged(replace(ruling, shares_book=shares))
        if isinstance(refusal, TooLittleWork):
            before = bool(held and held.work_excused)
            excused = asking.yes(
                "excused", "Allow too few seasons of work", str(refusal), before
            )
            ruling = replace(ruling, work_excused=excused, shares_book=shares)
            made, refusal = judged(ruling)
        ruling = replace(ruling, work_excused=excused, shares_book=shares)
        return replace(made, ruling=ruling), refusal

    def _gives(self, command: PlanSeason, doing: Doing) -> int | None:
        """The Source Quality they give it. None leaves it as it was, which for the
        rest of a run is each season's own, and Practice at the usual one."""
        held, given = self.held, doing.quality
        keeps = held is not None and is_same_activity(held.activity, command.activity)
        before = held.source_quality if held and keeps else None
        if command.later and given == before:
            return None
        if before is None and given == doing.usual:
            return None
        return given

    @property
    def _rules(self) -> bool:
        return self.found.standing == "storyguide"

    def _place(self, asking: Asking, doing: Doing) -> str:
        if doing.churches is not None:
            named = {id: self.places[id] for id in self.places if id in doing.churches}
            unmade = "(choose the Place...)"
            return asking.pick(CHURCH, "Place", named, doing.church, unmade=unmade)
        if doing.where is None:
            return asking.pick("place", "Place", self.places, self.place)
        there = {_UNSAID: doing.where or "Not said"}
        note = "A lesson is held where its teacher is."
        return asking.pick("where", "Place", there, _UNSAID, note=note)

    def _place_told(self, place: str, doing: Doing) -> str | None:
        """As Plan Season is told of it. One left where it was says nothing, as the
        rest of a run may be elsewhere."""
        is_told = doing.partner is not None or not self._is_kept(place)
        return place if is_told and place != _UNSAID else None

    @property
    def _stays(self) -> SeasonPlan | None:
        """The plan there is already, if it stays where it is unless a Place is
        said."""
        return self.held if self.held and not _has_no_place(self.held) else None

    def _is_kept(self, place: str) -> bool:
        return self._stays is not None and self._stays.place_id == place

    def _length(
        self, asking: Asking, doing: Doing, season: SeasonYear
    ) -> tuple[Doing, int, int | None]:
        """What they do and how many seasons it is for, or the score it goes on to.
        Work on a book goes on until that is done."""
        held = self.held
        goal = held.goal if held and self.run else None
        endless = bool(held and held.work and held.work.until_done)
        keeps = bool(goal)
        if doing.work:
            keeps = endless
        offered = {
            _ONCE: "This season only",
            _SEVERAL: "Several seasons",
            _UNTIL: "Until done",
        }
        if self.run:
            # It changes the seasons there are, and adds and drops none.
            many = f"This season and {len(self.run) - 1} after it"
            goes_on = keeps and doing.may_last
            offered = {_UNTIL: offered[_UNTIL]} if goes_on else {_REST: many}
        elif self.fixed:
            offered = {_ONCE: offered[_ONCE]}
        else:
            if doing.once:
                offered.pop(_SEVERAL)
            if doing.partner or not doing.may_last:
                offered.pop(_UNTIL)
        start = next(iter(offered))
        if doing.work and endless and _UNTIL in offered:
            start = _UNTIL
        picked = asking.pick("for", "For", offered, start)
        if doing.work:
            lasts = picked == _UNTIL
            if self.fixed and not self.run and held:
                # One season of a run stays in it while it is for the same book.
                lasts = endless and has_same_book(
                    held, doing.work, doing.making_id, doing.source_ids
                )
            doing = replace(doing, work=replace(doing.work, until_done=lasts))
        if picked == _SEVERAL:
            return doing, asking.number("times", "Seasons", 2), None
        if picked != _UNTIL or doing.work:
            return doing, 1, None
        context = doing.around(self.found.context, season, shared=True)
        activity = doing.activity
        scores = (
            [subject_score(context, each) for each in activity.learnt]
            if activity
            else []
        )
        until = asking.number(
            "until", "Up to a score of", goal or min(scores, default=0) + 1
        )
        return doing, 1, until

    def _say_how_far(
        self, asking: Asking, doing: Doing, command: PlanSeason, place_id: str | None
    ) -> None:
        """Say beside the score a run is to reach how many seasons it takes, with
        what their storyguide allows."""
        activity, until = command.activity, command.until
        if activity is None or until is None or not doing.knows_source:
            return
        context = self._around(command, doing, place_id)
        if season_hindrance(context, activity):
            return
        said = how_far(context, activity, until)[1]
        if self.run:
            said += f" {len(self.run)} are planned."
        asking.questions[:] = [
            replace(each, note=said) if each.key == "until" else each
            for each in asking.questions
        ]

    def _days_away(self, asking: Asking, season: SeasonYear | None) -> int:
        """How many days of it they are away, which only their storyguide says."""
        held = next((p.days_away for p in self.plans if when(p) == season), 0)
        if not self._rules:
            return held
        days = asking.number("days_away", "Days away", held)
        if all(each.heading != RULING for each in asking.questions):
            asking.questions[-1] = replace(asking.questions[-1], heading=RULING)
        return days

    def _source_quality(self, asking: Asking, name: ActivityName, given: int) -> None:
        """Ask what it is worth, which its own questions have read already."""
        note = QUALITY_NOTES[name]
        asking.number(quality_key(name), "Source Quality", given, note)
        asking.questions[-1] = replace(asking.questions[-1], heading=RULING)

    def _owed(self, year: int, refusal: Refusal | None) -> Fact:
        if not isinstance(refusal, TooLittleWork):
            return Fact(label=WORK_OWED, value=work_owed(self.found.context, year))
        short = f"✘ {_seasons(refusal.seasons).capitalize()} short"
        see = ": see the ruling" if self._rules else ""
        return Fact(label=WORK_OWED, value=f"{short}{see}", problem=True)


WORK_OWED: Final = "Work owed"
_COUNTED: Final = ("no", "one", "two", "three", "four")


def ask_to_lift(
    asking: Asking,
    context: RuleContext,
    activity: Activity,
    lost: TimeLost = NO_TIME_LOST,
) -> bool | None:
    """Ask whether the one in `context` passes the score the season would stop them
    at, starting from whether they do there; None if it stops them at none."""
    stop = next(iter(stopped(context, activity, lost)), None)
    if stop is None:
        return None
    name, most = subject_label(context, stop.subject), stop.line.amount
    asked = f"Allow {name} above {most}"
    allowed = asking.yes("lifted", asked, "", context.limit_lifted)
    cite = context.catalog.cite(stop.line.citation)
    note = (
        f"{'☞' if allowed else '✘'} {name} stops at {most} ({stop.by}, {cite}). "
        f"Allow more {stop.unless}."
    )
    asking.questions[-1] = replace(asking.questions[-1], note=note)
    return allowed


def _value(season: SeasonYear) -> str:
    return f"{season.year} {season.season}"


def _seasons(count: int) -> str:
    return f"{_COUNTED[count]} season{'s' * (count != 1)}"


def work_owed(context: RuleContext, year: int, *, whose: bool = False) -> str:
    """The seasons of work and worship they owe that year, and how many are free:
    "None: four seasons free". It says `whose` they are where nothing but their
    type decides it."""
    owed = seasons_of_work(context, year)
    asks = [
        f"{_seasons(count)}{of}"
        for count, of in ((owed.work.total, ""), (owed.worship.total, " of worship"))
        if count
    ]
    said, free = " and ".join(asks) or "none", f"{_seasons(owed.free)} free"
    kind = context.allowance
    if whose and kind and len(owed.work.lines) == 1 and not owed.worship.lines:
        is_magus = context.character.type == "magus"
        free = f"a {'Hermetic magus' if is_magus else kind.name.lower()} has {free}"
    return f"{said[0].upper()}{said[1:]}: {free}"


def pick_activity(
    asking: Asking,
    plans: tuple[SeasonPlan, ...],
    now: str,
    *extra: Entry,
    offered: Mapping[ActivityName, Offered] = OFFERED,
) -> ActivityName | None:
    """Ask for what to spend a season at, from `extra` and then all `offered`, the
    ones they last did first. It starts from `now`, or else from the first of
    all."""
    last = dict.fromkeys(
        str(each.activity.name) for each in reversed(plans) if each.activity
    )
    recent = [*last][:_MOST_RECENT]
    listed = SectionView(
        key="Activities",
        title="Activities",
        columns=("Activity", "Kind"),
        entries=(
            *extra,
            *(
                _activity(asking.context.catalog, name, each.about, recent)
                for name, each in offered.items()
            ),
        ),
        groups=(
            Group(key="recent", title="Recent"),
            *(Group(key=each, title=title) for each, title in SEASON_KINDS.items()),
        ),
    )
    picked = asking.picked(
        Question(
            key="activity",
            label="Activity",
            kind="pick",
            now=now or next(iter(offered)),
            listing=listed,
            opens="Choose an Activity",
        )
    )
    return next((each for each in offered if each == picked), None)


def _activity(
    catalog: Catalog, name: ActivityName, about: str, recent: list[str]
) -> Entry:
    sort, label = SORTS[name], activity_label(name)
    kind, source = SEASON_KINDS[sort.kind], catalog.cite(sort.citation)
    return Entry(
        key=name,
        cells=(label, kind),
        alone=label,
        group="recent" if name in recent else sort.kind,
        facets=(Fact(label="Kind", value=kind),),
        citation=sort.citation,
        details=Summary(
            title=label,
            facts=(Fact(label="Kind", value=kind), Fact(label="Source", value=source)),
            description=about,
        ),
    )


#: Said alike of every Place, so that it tells nobody of an aura hidden there.
BY_DIE: Final = (
    f"A die is thrown as the season ends. This counts {LIKELY.result} for it, and "
    "the aura there that you know of."
)


def would_give(
    context: RuleContext, activity: Activity, lost: TimeLost = NO_TIME_LOST
) -> tuple[SectionView, ...]:
    """What a season of it would give them as they are now; nothing if they can't
    spend one so."""
    if season_hindrance(context, activity, lost):
        return ()
    gains = season_gains(context, activity, lost)
    after = replace(context, character=with_gains(context.character, gains))
    given = {each.subject.key: each.xp for each in gains}
    stops = () if context.limit_lifted else stopped(context, activity, lost)
    learnt = activity.learnt
    if context.making:
        learnt = context.making.work.exposure
    beside = {each.subject.key: each.subject for each in (*gains, *stops)}
    for each in learnt:
        beside.pop(each.key, None)
    is_work = activity.is_given or activity.makes_book
    exposed = " (your Exposure)" if is_work else ""
    rows = (*((each, exposed) for each in learnt), *((e, "") for e in beside.values()))
    nothing = Entry(key="nothing", cells=("Nothing yet", "", "", ""))
    words = words_of_lost(activity, lost)
    about_so = "about " if activity.studies_vis else ""
    columns = ("Art or Ability", "Experience", "Score now", "Score after")
    return (
        SectionView(
            key="would_give",
            title="This Season Would Give",
            columns=columns,
            numeric_columns=columns[1:],
            entries=tuple(
                Entry(
                    key=str(place),
                    cells=(
                        f"{subject_label(context, each)}{about}",
                        f"{about_so}+{given.get(each.key, 0)} xp",
                        *(
                            f"{subject_score(then, each)} ({subject_xp(then, each)} xp)"
                            for then in (context, after)
                        ),
                    ),
                )
                for place, (each, about) in enumerate(rows)
            )
            or (nothing,),
            notes=(
                *([BY_DIE] if activity.studies_vis else []),
                *([words] if words else []),
                *(f"{each.line.label}." for each in stops),
            ),
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditSeasonForm:
    """What is planned for a season, changed. For one of a run, it asks first
    whether those after it change too."""

    character_id: str
    season: SeasonYear

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | None:
        with saga.snapshot():
            read = planner(saga, viewer, self.character_id, catalog)
            run = rest_of_run(self.season, read[1]) if read else ()
            ids = tuple(each.id for each in run)
            alone = PlanSeasonForm(
                character_id=self.character_id, season=self.season, changes=ids[:1]
            )
            if len(run) == 1:
                return alone.request(saga, viewer, catalog)
        if not run:
            return None

        def build(answers: Mapping[str, Answer]) -> ActForm:
            return replace(alone, changes=ids) if _has_later(answers) else alone

        return FormRequest[ActForm](
            title=f"Edit {self.season}",
            asks=lambda _: Asked(questions=(_which_of(run, "Change"),)),
            build=build,
            confirm="Continue",
        )


def _which_of(run: tuple[SeasonPlan, ...], label: str) -> Question:
    return Question(
        key="which",
        label=label,
        kind="pick",
        now=_ONCE,
        choices=(
            Choice(value=_ONCE, label="Only this one"),
            Choice(value=_REST, label=f"This one and the {len(run) - 1} after it"),
        ),
        note=f"It is one of a run that goes on to {when(run[-1])}.",
    )


def _has_later(answers: Mapping[str, Answer]) -> bool:
    return text(answers, "which") == _REST


@dataclass(frozen=True, slots=True, kw_only=True)
class DropSeasonForm:
    """Whether to drop what is planned for a season, and for one of a run,
    whether to drop those after it too."""

    character_id: str
    season: SeasonYear

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        read = planner(saga, viewer, self.character_id, catalog)
        run = rest_of_run(self.season, read[1]) if read else ()
        if read is None or not run or run[0].activity is None:
            return None
        found, last = read[0], when(run[-1])
        doing = season_label(found.context, run[0].activity)
        question = (_which_of(run, "Drop"),) if len(run) > 1 else ()

        def asks(given: Mapping[str, Answer]) -> Asked:
            dropped = str(self.season)
            if _has_later(given):
                dropped += f" to {last}"
            says = f"{doing} won't be planned for {dropped} any more."
            return Asked(questions=question, says=says)

        return FormRequest(
            title=f"Drop {self.season}?",
            asks=asks,
            build=lambda answers: PlanSeason(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                season=self.season,
                activity=None,
                later=_has_later(answers),
            ),
            confirm="Drop",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DefaultPlanForm:
    """What a character does with each season nobody planned, which only their
    storyguide says."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            read = planner(saga, viewer, self.character_id, catalog)
            if read is None or read[0].standing != "storyguide":
                return None
            found, plans = read
            own, who = found.character.default_plan, self.character_id
            read_of_them = RecordsRead({who: found.read.versions[who]})
            plans_it = Planner(viewer=viewer, found=found)
            began = Began(activity=own)
            asks = asks_of(saga, plans_it, began, DEFAULTS_OFFERED)
        context = found.context
        now_on = season_of(context.saga.date)
        unset = replace(context, character=replace(found.character, default_plan=None))

        def worked_out(given: Mapping[str, Answer]) -> tuple[Asked, Activity | None]:
            asking = Asking(context, given)
            now = own.name if own else BY_RULE
            offered = DEFAULTS_OFFERED
            name = pick_activity(asking, plans, now, BY_RULE_ENTRY, offered=offered)
            activity = asks[name](asking, now_on).activity if name else None
            shown = activity if name else default_activity(unset)
            if activity and (stops := season_hindrance(context, activity)):
                asking.wrong(stops.words)
            tables = would_give(context, shown) if shown else ()
            return replace(asking.asked(), says="", tables=tables), activity

        return FormRequest(
            title=f"Default Plan: {found.character.name or UNNAMED}",
            asks=lambda given: worked_out(given)[0],
            build=lambda answers: SetDefaultPlan(
                actor=found.actor,
                read=read_of_them,
                character_id=who,
                activity=worked_out(answers)[1],
            ),
            confirm="Save",
        )
