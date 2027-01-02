"""The lessons a character can join in a season, and who could teach them in it.
`read_lessons` reads all of that there is for every season to come, and what it
gives judges any of them with no saga, as a form asks.

Pattern: Ports and Adapters. Both lists start from what `viewer` may read, so a
teacher or a Place they may not know of is left out without a word. How many
places a lesson has left, and what it gives, count every student it has, since
both are what its teacher goes by."""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, replace

from ..calendarium import SeasonYear
from ..catalog import Catalog
from ..commands import (
    RecordsRead,
    Students,
    known_to,
    lesson_among,
    lesson_of,
    revealed_among,
    students_by_teacher,
)
from ..commands.season_plans import home_place
from ..commands.season_work import when
from ..records import (
    ARTS,
    LESSONS,
    TROUPE,
    UNNAMED,
    Activity,
    Character,
    Covenant,
    Place,
    PlanGain,
    PlanSubject,
    SeasonPlan,
)
from ..rules import (
    NO_PLACE_LEFT,
    InLesson,
    Lesson,
    RuleContext,
    TimeLost,
    gains_label,
    has_days,
    is_incapacitated,
    is_language,
    places_in,
    season_gains,
    season_hindrance,
    season_label,
    time_lost,
    unexposed,
    within_year,
)
from ..seats import TABLE, Viewer, can_read, seen
from ..store import SagaReads, Stored
from .forms import actor_for
from .reveals import Exposed
from .sheet import SeenContext
from .subject import Subject, character_read


@dataclass(frozen=True, slots=True, kw_only=True)
class JoinableLesson:
    """A lesson somebody is to give, as one who may join it sees it."""

    teacher_id: str
    teacher: str
    #: What the one who joins it does.
    activity: Activity
    #: What the one who joins it is to do, in a sentence: "Lessons in Magic Theory".
    doing: str
    #: Where it is; empty if its teacher said nowhere.
    place: str
    #: How many more can join. Once none can, it is listed all the same.
    places_left: int
    #: What it would give them, with all who are to come; empty for nothing, or
    #: if it is full.
    gains: str
    #: The same in figures.
    xp: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CouldGive:
    """A lesson somebody could give a character, if they planned it."""

    #: What the one who gave it would do, with the first Exposure open to them.
    gives: Activity
    #: The experience it would give the character, with whoever is left of one they
    #: gave before.
    xp: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CouldTeach:
    """Somebody who gives no lesson that season, and could."""

    teacher_id: str
    teacher: str
    #: Everything they could teach them.
    lessons: tuple[CouldGive, ...]
    #: What they are to do that season as it is; empty if nothing is planned.
    their_season: str
    #: Whether the viewer may plan for them too, and nothing is planned.
    is_open: bool

    @property
    def activities(self) -> tuple[Activity, ...]:
        """What the one they taught would do, for each of them."""
        return tuple(as_taken(each.gives) for each in self.lessons)


@dataclass(frozen=True, slots=True)
class _ToGive:
    """A lesson that is to be given, where its teacher and its Place are both the
    viewer's to know of."""

    plan: SeasonPlan
    lesson: Lesson
    teacher: str
    place: str


@dataclass(frozen=True, slots=True)
class Other:
    """Anyone else alive, as the viewer reads them: whoever might teach, or learn."""

    viewed: SeenContext
    version: int
    plans: Mapping[SeasonYear, Stored[SeasonPlan]]
    #: Where a new plan of theirs is if none is said.
    home_place: str | None

    @property
    def context(self) -> RuleContext:
        return self.viewed.rules

    @property
    def is_run(self) -> bool:
        """Whether the viewer may plan for them."""
        return self.viewed.standing != "anyone"

    def days_away(self, season: SeasonYear) -> int:
        plan = self.plans.get(season)
        return plan.record.days_away if plan else 0

    def lost(self, season: SeasonYear) -> TimeLost:
        return time_lost(self.context.character, season, self.days_away(season))

    def in_year(self, season: SeasonYear) -> RuleContext:
        """Them with what they study earlier in the year of `season`."""
        plans = (each.record for each in self.plans.values())
        return within_year(self.context, season, plans)

    def in_lesson(self, season: SeasonYear) -> InLesson:
        days = self.days_away(season)
        return InLesson(context=self.in_year(season), days_away=days)


@dataclass(frozen=True, slots=True, kw_only=True)
class Lessons:
    """Every lesson there is for one character, and everyone who could give them
    another, as one viewer may know of them. No saga is read for what is asked of
    it."""

    context: RuleContext
    #: Their covenant, if the viewer may know of it.
    home: Covenant | None
    plans: tuple[SeasonPlan, ...]
    #: How many days of each season they are away.
    days_away: Mapping[SeasonYear, int]
    given: tuple[_ToGive, ...]
    others: Mapping[str, Other]
    #: Whoever has a teacher already, one who gives them no lesson now included.
    students: Mapping[str, Students]
    #: The Players who know each hidden character by name, by their id.
    known_to: Mapping[str, frozenset[str]]

    def if_away(self, season: SeasonYear, days: int | None) -> Lessons:
        """As they would be if the character were away so much of that season; None
        for as much as they are."""
        if days is None:
            return self
        return replace(self, days_away={**self.days_away, season: days})

    def joinable(
        self, season: SeasonYear, subject: PlanSubject | None = None
    ) -> tuple[JoinableLesson, ...]:
        found = [
            (given.plan.place_id, row)
            for given in self.given
            if given.lesson.season == season
            and (
                subject is None or subject.key == given.lesson.activity.subjects[0].key
            )
            and (row := self._joinable(given))
        ]
        home = self.home.place_id if self.home else None
        found.sort(key=lambda one: (not home or one[0] != home, *_by_name(one[1])))
        return tuple(row for _, row in found)

    def could_teach(
        self, season: SeasonYear, subject: PlanSubject | None = None
    ) -> tuple[CouldTeach, ...]:
        found = [
            (teacher.context.character.covenant_id, row)
            for teacher in self.others.values()
            if (row := self._able(teacher, season, subject))
        ]
        home = self.home.id if self.home else None
        found.sort(key=lambda one: (not home or one[0] != home, *_by_name(one[1])))
        return tuple(row for _, row in found)

    def to_join(
        self, teacher_id: str, takes: Activity, season: SeasonYear
    ) -> Lesson | None:
        """The lesson that teacher gives that season, if it is that one and the
        viewer may know of it."""
        for each in self.given:
            lesson = each.lesson
            if (
                each.plan.character_id == teacher_id
                and lesson.season == season
                and lesson.activity.is_lesson_of(takes)
            ):
                return lesson
        return None

    def exposes(self, lesson: Lesson, *, anew: bool) -> Exposed:
        """Whose names it would tell that they come to it, or that it is given
        `anew` with them in it, leaving out whoever the viewer can't read."""
        me = self.context.character
        people = (each.context.character for each in (lesson.teacher, *lesson.students))
        others = [each for each in people if each.id != me.id]
        shown = {me.id, *self.others}
        now = tuple(
            each
            for each in revealed_among(self.known_to, me, others, anew=anew)
            if each.hidden.id in shown and each.shared_with.id in shown
        )
        students = {me.id, *(each.id for each in others)} - {
            lesson.teacher.context.character.id
        }
        if len(students) >= places_in(lesson.teacher.context, lesson.activity):
            return Exposed(now)
        told = {each.hidden.id for each in now}
        later = tuple(
            each
            for each in ((me, *others) if anew else (me,))
            if each.id in shown - told
            and not can_read(TABLE, each)
            and TROUPE not in self.known_to.get(each.id, ())
        )
        return Exposed(now, later, is_open=True)

    def to_plan(
        self,
        teacher_id: str,
        gives: Activity,
        season: SeasonYear,
        place_id: str | None,
    ) -> Lesson:
        """The lesson that teacher would give the character, were it planned. None
        is where they are if it isn't said."""
        teacher = self.others[teacher_id]
        place_id = place_id or teacher.home_place
        return self._planned(teacher.in_lesson(season), gives, season, place_id)

    def own(
        self,
        gives: Activity,
        season: SeasonYear,
        place_id: str | None,
        *,
        covers: bool,
    ) -> Lesson:
        """The lesson the character would give, were it planned."""
        days = self.days_away.get(season, 0)
        me = InLesson(context=self.context, days_away=days)
        return self._planned(me, gives, season, place_id, covers)

    def _planned(
        self,
        teacher: InLesson,
        gives: Activity,
        season: SeasonYear,
        place_id: str | None,
        covers: bool = True,
    ) -> Lesson:
        """A lesson nobody has saved, with whoever is left of one that teacher gave
        there before."""
        teacher_id = teacher.context.character.id
        plan = SeasonPlan(
            id="",
            character_id=teacher_id,
            year=season.year,
            season=season.season,
            activity=gives,
            place_id=place_id,
            parma_covers_students=covers,
        )
        students = self.students.get(teacher_id, ())
        made = lesson_among(plan, teacher, students, self.context.character.id)
        assert made is not None
        return made

    def could_learn(
        self, season: SeasonYear, lessons: Collection[Lesson]
    ) -> tuple[Other, ...]:
        """Whoever the viewer may plan for that has nothing planned then, and
        could join one of those lessons."""
        found = [
            each
            for each in self.others.values()
            if each.is_run
            and not is_incapacitated(each.context.character)
            and not ((held := each.plans.get(season)) and held.record.activity)
            and any(
                would_learn(
                    each.in_year(season), x, as_taken(x.activity), each.lost(season)
                )
                is not None
                for x in lessons
            )
        ]
        return tuple(sorted(found, key=_by_their_name))

    def other_to_plan(
        self, who_id: str, viewer: Viewer
    ) -> tuple[Subject, tuple[SeasonPlan, ...]]:
        """Them and their plans, as `viewer`, who may plan for them, read them."""
        other = self.others[who_id]
        plans = other.plans.values()
        read = {each.record.id: each.version for each in plans}
        who = Subject(
            viewed=other.viewed,
            read=RecordsRead({who_id: other.version} | read),
            actor=actor_for(viewer),
        )
        return who, tuple(each.record for each in plans)

    def _learns(self, lesson: Lesson, takes: Activity) -> tuple[PlanGain, ...] | None:
        days = self.days_away.get(lesson.season, 0)
        lost = time_lost(self.context.character, lesson.season, days)
        return would_learn(self._in_year(lesson.season), lesson, takes, lost)

    def _in_year(self, season: SeasonYear) -> RuleContext:
        return within_year(self.context, season, self.plans)

    def _finds_full(self, lesson: Lesson, takes: Activity) -> bool:
        """Whether they could have joined it if it weren't full."""
        there = replace(self._in_year(lesson.season), lesson=lesson)
        stops = season_hindrance(there, takes)
        empty = replace(lesson, students=())
        return stops == NO_PLACE_LEFT and self._learns(empty, takes) is not None

    def _joinable(self, given: _ToGive) -> JoinableLesson | None:
        """None for a lesson they can't join, unless it is only that it is full."""
        lesson = given.lesson
        activity = as_taken(lesson.activity)
        gains = self._learns(lesson, activity)
        if gains is None and not self._finds_full(lesson, activity):
            return None
        places = places_in(lesson.teacher.context, lesson.activity)
        return JoinableLesson(
            teacher_id=given.plan.character_id,
            teacher=given.teacher,
            activity=activity,
            doing=season_label(self.context, activity),
            place=given.place,
            places_left=max(0, places - len(lesson.students)),
            gains=gains_label(self.context, gains or ()),
            xp=sum(each.xp for each in gains or ()),
        )

    def _able(
        self, teacher: Other, season: SeasonYear, subject: PlanSubject | None
    ) -> CouldTeach | None:
        """None for one who can teach them nothing, or gives a lesson then
        already."""
        held = teacher.plans.get(season)
        theirs = held.record.activity if held else None
        context = teacher.context
        gives_one = theirs is not None and theirs.is_given
        if (held and held.record.applied) or gives_one:
            return None
        if is_incapacitated(context.character):
            return None
        found: dict[Activity, CouldGive] = {}
        for gives in could_give(context, subject):
            takes = as_taken(gives)
            if takes in found:
                continue
            lesson = self.to_plan(context.character.id, gives, season, None)
            gains = self._learns(lesson, takes)
            if gains is None and self._finds_full(lesson, takes):
                # It may be given elsewhere, where nobody is left over.
                gains = self._learns(replace(lesson, students=()), takes)
            if gains is not None:
                xp = sum(each.xp for each in gains)
                found[takes] = CouldGive(gives=gives, xp=xp)
        if not found:
            return None
        return CouldTeach(
            teacher_id=context.character.id,
            teacher=context.character.name or UNNAMED,
            lessons=tuple(found.values()),
            their_season=season_label(context, theirs) if theirs else "",
            is_open=teacher.is_run and theirs is None,
        )


def joinable_lessons(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    season: SeasonYear,
    subject: PlanSubject | None = None,
) -> tuple[JoinableLesson, ...] | None:
    """The lessons the character could join that season, of `subject` if one is
    asked about, those where their covenant stands first. None if there is no
    such character `viewer` may plan for."""
    found = read_lessons(saga, viewer, character_id, catalog)
    return found.joinable(season, subject) if found else None


def could_teach(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    season: SeasonYear,
    subject: PlanSubject | None = None,
) -> tuple[CouldTeach, ...] | None:
    """Everyone `viewer` may read who gives no lesson that season and could give
    the character one, those of their covenant first. None if there is no such
    character `viewer` may plan for."""
    found = read_lessons(saga, viewer, character_id, catalog)
    return found.could_teach(season, subject) if found else None


def read_lessons(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Lessons | None:
    """None if there is no such character `viewer` may plan for."""
    with saga.snapshot():
        found = character_read(saga, viewer, character_id, catalog)
        if found is None or found[0].standing == "anyone":
            return None
        context = found[0].rules
        plans: dict[str, dict[SeasonYear, Stored[SeasonPlan]]] = {}
        for stored in saga.season_plans():
            plan = stored.record
            plans.setdefault(plan.character_id, {})[when(plan)] = stored
        own = plans.pop(character_id, {})
        given = (
            _to_give(saga, viewer, context, stored.record)
            for theirs in plans.values()
            for stored in theirs.values()
        )
        home_id = context.character.covenant_id
        home = seen(viewer, saga, home_id) if home_id else None
        return Lessons(
            context=context,
            home=home.record if home and isinstance(home.record, Covenant) else None,
            plans=tuple(each.record for each in own.values()),
            days_away={at: each.record.days_away for at, each in own.items()},
            given=tuple(each for each in given if each),
            others={
                who.id: Other(
                    *read, plans.get(who.id, {}), home_place(viewer, saga, who)
                )
                for who in (stored.record for stored in saga.find(Character))
                if who.id != character_id
                and has_days(who)
                and (read := character_read(saga, viewer, who.id, catalog))
            },
            students=students_by_teacher(saga, context),
            known_to=known_to(saga),
        )


def _by_their_name(one: Other) -> tuple[str, str]:
    who = one.context.character
    return who.name.casefold(), who.id


def _by_name(row: JoinableLesson | CouldTeach) -> tuple[str, str]:
    return row.teacher.casefold(), row.teacher_id


def _to_give(
    saga: SagaReads, viewer: Viewer, context: RuleContext, given: SeasonPlan
) -> _ToGive | None:
    """None for what is no lesson to come, and for one whose teacher or Place the
    viewer can't read."""
    if given.applied or not (given.activity and given.activity.is_given):
        return None
    teacher = seen(viewer, saga, given.character_id)
    if teacher is None or not isinstance(teacher.record, Character):
        return None
    place = seen(viewer, saga, given.place_id) if given.place_id else None
    where = place.record if place else None
    if given.place_id and not isinstance(where, Place):
        return None
    lesson = lesson_of(saga, context, given)
    at = (where.name or UNNAMED) if isinstance(where, Place) else ""
    name = teacher.record.name or UNNAMED
    return _ToGive(given, lesson, name, at) if lesson else None


def as_taken(given: Activity) -> Activity:
    """What a student in that lesson does."""
    return Activity(name=LESSONS[given.name], subjects=given.subjects)


def would_learn(
    who: RuleContext, lesson: Lesson, takes: Activity, lost: TimeLost
) -> tuple[PlanGain, ...] | None:
    """What they would get from it; None for one who can't be in it."""
    there = replace(who, lesson=lesson)
    if season_hindrance(there, takes, lost):
        return None
    return season_gains(there, takes, lost)


def teaching_exposures(context: RuleContext) -> tuple[PlanSubject, ...]:
    """What giving a class may expose them to: Teaching, and any language they
    have, less whatever they are kept from."""
    teaching = context.catalog.teaching()
    every = (
        *((PlanSubject(ability_id=teaching.id),) if teaching else ()),
        *(
            PlanSubject(ability_id=each.id, detail=each.detail)
            for each in context.character.abilities
            if each.xp and is_language(context, each.id)
        ),
    )
    return tuple(each for each in every if not unexposed(context, (each,)))


def could_give(context: RuleContext, subject: PlanSubject | None) -> Iterator[Activity]:
    """Every lesson in what they know, or in `subject`, for the rules to judge."""
    exposures, teaching = teaching_exposures(context), context.catalog.teaching()
    if teaching and exposures and exposures[0].ability_id == teaching.id:
        # Any lesson may have that one. The languages are for those kept from it.
        exposures = exposures[:1]
    known = (
        *(
            PlanSubject(ability_id=each.id, detail=each.detail)
            for each in context.character.abilities
        ),
        *(PlanSubject(art=art) for art in ARTS),
    )
    for each in (subject,) if subject else known:
        for exposure in exposures:
            yield Activity(name="teaching", subjects=(each,), exposure=(exposure,))
        if each.art is None:
            # Whose subject it is can wait until they plan it: either answer will do.
            yield Activity(name="training", subjects=(each,), in_their_subject=False)
