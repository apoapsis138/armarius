"""What a character is to do with their seasons, what each of those gave them,
what another would give, and who the season now ending waits for."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear, season_of
from ..catalog import Catalog
from ..commands import LacksPlan, lacking_plans
from ..commands.foresight import as_planned
from ..commands.season_work import known_home, season_problem, when
from ..records import (
    UNNAMED,
    Activity,
    Book,
    BookWork,
    Character,
    Place,
    PlanGain,
    SeasonPlan,
)
from ..rules import (
    NO_TIME_LOST,
    Breakdown,
    RuleContext,
    gains_label,
    season_gains,
    season_hindrance,
    season_label,
    seasons_of_work,
    seasons_until,
    time_lost,
    words_of_lost,
)
from ..seats import Viewer, known_by_name, seen
from ..store import SagaReads, Stored
from .sheet import SeenContext
from .subject import character_read

#: How far ahead an estimate looks for a goal: a hundred years.
MOST_SEASONS_ESTIMATED: Final = 400


@dataclass(frozen=True, slots=True, kw_only=True)
class PlannedSeason:
    plan_id: str
    version: int
    season: SeasonYear
    activity: Activity
    #: What they do, or were to do: "Exposure to Magic Theory".
    doing: str
    #: Where; empty if nowhere is said, or nowhere the viewer may know of.
    place: str
    #: Who teaches them, whom the viewer may know by name alone; empty if nobody
    #: does, or nobody they may know of.
    teacher: str
    #: What they read, write or copy; empty if nothing, or nothing the viewer may
    #: know of.
    book: str
    #: Whether the season is over and was worked out.
    applied: bool
    #: What it gave, or for a season to come what it would give as they are now.
    #: Empty for one to come if the viewer can't plan for them, and so may not
    #: know all it depends on.
    gains: str
    #: The same, subject by subject.
    gained: tuple[PlanGain, ...]
    #: What stops them doing it as they are now, or that they couldn't once the
    #: season is over; empty if nothing does, or if it is to come and the viewer
    #: can't plan for them.
    problem: str
    #: The same for every season planned in one run; empty for one by itself.
    run_id: str
    #: The score a run made "until done" goes on to.
    goal: int | None
    #: How many days of it their storyguide says they are away.
    days_away: int
    #: Whether their storyguide lets it count as a season of work they owe.
    work_excused: bool
    #: What wounds and days away have taken from one to come, in sentences; empty
    #: for nothing, or if the viewer can't plan for them.
    lost: str

    @property
    def is_by_die(self) -> bool:
        """Whether what it would give is only likely, until a die is thrown."""
        return not self.applied and self.activity.studies_vis


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonsOwed:
    """What a year asks of a character before any season of it is theirs, and why."""

    work: Breakdown
    worship: Breakdown
    free: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonEstimate:
    """What a season of something would give a character as they are now."""

    #: What stops them; empty if nothing does.
    problem: str = ""
    gains: str = ""
    #: How many seasons reach the goal asked about; None if none was, or if it
    #: is further off than an estimate looks.
    seasons: int | None = None
    #: How far off the goal is, in a sentence; empty if none was asked about.
    words: str = ""


def planned_seasons(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> tuple[PlannedSeason, ...] | None:
    """Every season planned for the character, worked out or to come, the first
    first, without any they are only said to be away for; None if there is no such
    character `viewer` may read."""
    with saga.snapshot():
        found = character_read(saga, viewer, character_id, catalog)
        if found is None:
            return None
        read = read_plans(saga, viewer, found[0])
    return drawn_plans(found[0], read)


@dataclass(frozen=True, slots=True)
class PlansRead:
    """A character's plans with the Places, teachers and books in them, as one
    viewer may have them."""

    plans: tuple[Stored[SeasonPlan], ...]
    #: What each Place is called, by its id; empty for one they may not know of.
    places: Mapping[str | None, str]
    #: The same for whoever teaches them, one known by name alone included.
    teachers: Mapping[str | None, str]
    #: Those teachers known by name alone: why one can't teach isn't said.
    by_name: frozenset[str | None]
    #: The same for what they read, write or copy.
    books: Mapping[str | None, str]
    #: The character in the lesson each plan to come is of, or with the book it is
    #: to read, by the plan's id, if the viewer may plan for them. Others in it,
    #: and the book, may be unknown to the viewer.
    around: Mapping[str, RuleContext]
    #: Where they spend a season nobody planned; empty as above.
    home: str


def read_plans(saga: SagaReads, viewer: Viewer, viewed: SeenContext) -> PlansRead:
    context, character = viewed.rules, viewed.character
    with saga.snapshot():
        plans = tuple(saga.season_plans(character_id=character.id))
        home = known_home(saga, character)
        at = {home, *(each.record.place_id for each in plans)}
        by = {each.record.teacher_id for each in plans}
        read = {book for each in plans for book in _books_in(each.record)}
        around = {
            each.record.id: _around(saga, viewer, context, each.record)
            for each in plans
            if viewed.standing != "anyone" and not each.record.applied
        }
        places = {each: name_of(saga, viewer, each, Place) for each in at}
        teachers = {each: name_of(saga, viewer, each, Character) for each in by}
        names = {each: known_by_name(viewer, saga, each) for each in by}
        books = {each: name_of(saga, viewer, each, Book) for each in read}
    return PlansRead(
        plans=plans,
        places=places,
        teachers={each: teachers[each] or names[each] for each in by},
        by_name=frozenset(each for each in by if names[each]),
        books=books,
        around=around,
        home=places[home],
    )


def _around(
    saga: SagaReads, viewer: Viewer, context: RuleContext, plan: SeasonPlan
) -> RuleContext:
    there = as_planned(saga, viewer, context, plan)
    if plan.activity is None or when(plan) == season_of(context.saga.date):
        return there
    # More pawns than they need now are for what they are to learn first. Were too
    # many said to be so, it could tell a player of an aura they can't read.
    return replace(there, most_pawns=plan.activity.pawns_of_vis)


def seasons_planned(read: PlansRead) -> frozenset[SeasonYear]:
    """Every season that something is planned for."""
    return frozenset(when(x.record) for x in read.plans if x.record.activity)


def drawn_plans(viewed: SeenContext, read: PlansRead) -> tuple[PlannedSeason, ...]:
    """Each of them with something planned."""
    return tuple(
        drawn(viewed, read, each, each.record.activity)
        for each in read.plans
        if each.record.activity
    )


def typed_source(plan: SeasonPlan) -> tuple[str, str]:
    """The teacher and the book somebody typed for it, each empty if nobody did.
    Nothing typed is hidden from who reads the plan."""
    return (
        f"{plan.typed_teacher.name} (typed)" if plan.typed_teacher else "",
        f"{plan.typed_book.title} (typed)" if plan.typed_book else "",
    )


def drawn(
    seen_context: SeenContext,
    read: PlansRead,
    stored: Stored[SeasonPlan],
    activity: Activity,
) -> PlannedSeason:
    plan, context = stored.record, seen_context.rules
    problem, gains = "They couldn't do it." if plan.missed else "", plan.gains
    season, lost = when(plan), NO_TIME_LOST
    typed_teacher, typed_book = typed_source(plan)
    teacher = typed_teacher or read.teachers.get(plan.teacher_id, "")
    theirs = seen_context.standing != "anyone"
    book = typed_book or read.books.get(plan.book_id, "")
    if plan.work:
        book = _worked_on(read, plan, plan.work) if theirs else ""
    if not plan.applied and theirs:
        context = read.around.get(plan.id, context)
        lost = time_lost(context.character, season, plan.days_away)
        reads_teacher = bool(teacher) and plan.teacher_id not in read.by_name
        knows = reads_teacher
        if activity.is_reading or activity.makes_book:
            knows = all(read.books.get(each) for each in _books_from(plan))
        problem = season_problem(context, activity, season, lost, knows_source=knows)
        gains = () if problem else season_gains(context, activity, lost)
    return PlannedSeason(
        plan_id=plan.id,
        version=stored.version,
        season=season,
        activity=activity,
        doing=season_label(context, activity),
        place=read.places.get(plan.place_id, ""),
        teacher=teacher,
        book=book,
        applied=plan.applied,
        gains=gains_label(context, gains),
        gained=gains,
        problem=problem,
        run_id=plan.run_id,
        goal=plan.goal,
        days_away=plan.days_away,
        work_excused=plan.work_excused,
        lost=words_of_lost(activity, lost),
    )


def _books_from(plan: SeasonPlan) -> tuple[str | None, ...]:
    """What they read, go on with or copy, which somebody else may have kept to themselves."""
    if plan.work is None:
        return (plan.book_id,)
    begun = (plan.making_id,) if plan.work.goes_on and plan.making_id else ()
    return (*begun, *plan.source_ids)


def _books_in(plan: SeasonPlan) -> tuple[str | None, ...]:
    return tuple(dict.fromkeys((plan.making_id, *_books_from(plan))))


def _worked_on(read: PlansRead, plan: SeasonPlan, work: BookWork) -> str:
    """The title of what they write or copy, for whoever plans for them; empty if
    any of it is a book the viewer may not know of."""
    made = read.books.get(plan.making_id, "")
    if made and len(plan.source_ids) < 2:
        return made
    if work.begins:
        return work.begins.title or UNNAMED
    titles = [read.books.get(each, "") for each in dict.fromkeys(plan.source_ids)]
    return ", ".join(titles) if all(titles) else made


def name_of(
    saga: SagaReads,
    viewer: Viewer,
    record_id: str | None,
    kind: type[Place | Character | Book],
) -> str:
    """Empty for one they may not know of."""
    stored = seen(viewer, saga, record_id) if record_id else None
    if stored is None or not isinstance(stored.record, kind):
        return ""
    found = stored.record
    return (found.title if isinstance(found, Book) else found.name) or UNNAMED


def season_estimate(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    activity: Activity,
    goal: int | None = None,
) -> SeasonEstimate | None:
    """What a season of `activity` would give the character, and how many take
    them to a score of `goal`; None if there is no such character `viewer` may
    plan for. It is never saved."""
    found = character_read(saga, viewer, character_id, catalog)
    if found is None or found[0].standing == "anyone":
        return None
    context = found[0].rules
    if stops := season_hindrance(context, activity):
        return SeasonEstimate(problem=stops.words)
    gains = gains_label(context, season_gains(context, activity))
    if gains and activity.studies_vis:
        gains = f"about {gains}"
    if goal is None:
        return SeasonEstimate(gains=gains)
    seasons, words = how_far(context, activity, goal)
    return SeasonEstimate(gains=gains, seasons=seasons, words=words)


def how_far(
    context: RuleContext, activity: Activity, goal: int
) -> tuple[int | None, str]:
    """How many seasons of it take them to a score of `goal`, as
    `SeasonEstimate` has it, and the same in a sentence."""
    seasons = seasons_until(context, activity, goal, MOST_SEASONS_ESTIMATED)
    if seasons is None:
        years = MOST_SEASONS_ESTIMATED // 4
        return None, f"They won't come to a score of {goal} within {years} years."
    if seasons == 0:
        return 0, f"They already have a score of {goal}."
    many = "1 season" if seasons == 1 else f"{seasons} seasons"
    return seasons, f"{many} to a score of {goal}."


def seasons_owed(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog, year: int
) -> SeasonsOwed | None:
    """The seasons of work and of worship the character owes in `year`; None if
    there is no such character `viewer` may plan for."""
    found = character_read(saga, viewer, character_id, catalog)
    if found is None or found[0].standing == "anyone":
        return None
    owed = seasons_of_work(found[0].rules, year)
    return SeasonsOwed(work=owed.work, worship=owed.worship, free=owed.free)


def missing_plans(saga: SagaReads, catalog: Catalog) -> tuple[LacksPlan, ...]:
    """Each the season now ending waits for, by name. All of them have a player,
    so every seat may know of them."""
    return lacking_plans(saga, catalog)
