"""The lessons a character can join in a season, and who could teach them in it.

Pattern: Ports and Adapters. Both lists start from what `viewer` may read, so a
teacher or a Place they may not know of is left out without a word. How many
places a lesson has left, and what it gives, count every student it has, since
both are what its teacher goes by."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from ..calendarium import SeasonYear
from ..catalog import Catalog
from ..commands import lesson_of
from ..records import (
    ARTS,
    LESSONS,
    UNNAMED,
    Activity,
    Character,
    Covenant,
    Place,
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
)
from ..seats import Viewer, seen
from ..store import SagaReads
from .subject import character_read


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


@dataclass(frozen=True, slots=True, kw_only=True)
class CouldTeach:
    """Somebody who gives no lesson that season, and could."""

    teacher_id: str
    teacher: str
    #: What the one they taught would do, for everything they could teach them.
    activities: tuple[Activity, ...]
    #: What they are to do that season as it is; empty if nothing is planned.
    their_season: str


@dataclass(frozen=True, slots=True)
class _Learner:
    """Whom the lists are for, as their viewer reads them."""

    context: RuleContext
    lost: TimeLost
    #: Their covenant, if the viewer may know of it.
    home: Covenant | None

    def is_kept_from(self, lesson: Lesson, activity: Activity) -> bool:
        return season_hindrance(self._in(lesson), activity, self.lost) is not None

    def finds_full(self, lesson: Lesson, activity: Activity) -> bool:
        """Whether they could have joined it if it weren't full."""
        return season_hindrance(
            self._in(lesson), activity
        ) == NO_PLACE_LEFT and not self.is_kept_from(
            replace(lesson, students=()), activity
        )

    def gains(self, lesson: Lesson, activity: Activity) -> str:
        context = self._in(lesson)
        return gains_label(context, season_gains(context, activity, self.lost))

    def _in(self, lesson: Lesson) -> RuleContext:
        return replace(self.context, lesson=lesson)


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
    with saga.snapshot():
        who = _learner(saga, viewer, character_id, catalog, season)
        if who is None:
            return None
        given_then = saga.season_plans(in_season=(season.year, season.season))
        found = [
            (given.place_id, row)
            for stored in given_then
            if (given := stored.record).activity
            and given.activity.is_given
            and not given.applied
            and given.character_id != character_id
            and (subject is None or subject.key == given.activity.subjects[0].key)
            and (row := _joinable(saga, viewer, who, given))
        ]
    home = who.home.place_id if who.home else None
    found.sort(key=lambda one: (not home or one[0] != home, *_by_name(one[1])))
    return tuple(row for _, row in found)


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
    with saga.snapshot():
        who = _learner(saga, viewer, character_id, catalog, season)
        if who is None:
            return None
        found = [
            (teacher.covenant_id, row)
            for stored in saga.find(Character)
            if (teacher := stored.record).id != character_id
            and has_days(teacher)
            and (row := _able(saga, viewer, who, teacher.id, season, subject))
        ]
    home = who.home.id if who.home else None
    found.sort(key=lambda one: (not home or one[0] != home, *_by_name(one[1])))
    return tuple(row for _, row in found)


def _by_name(row: JoinableLesson | CouldTeach) -> tuple[str, str]:
    return row.teacher.casefold(), row.teacher_id


def _learner(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    season: SeasonYear,
) -> _Learner | None:
    found = character_read(saga, viewer, character_id, catalog)
    if found is None or found[0].standing == "anyone":
        return None
    context = found[0].rules
    plan = _plan_of(saga, character_id, season)
    home_id = context.character.covenant_id
    home = seen(viewer, saga, home_id) if home_id else None
    return _Learner(
        context=context,
        lost=time_lost(context.character, season, plan.days_away if plan else 0),
        home=home.record if home and isinstance(home.record, Covenant) else None,
    )


def _plan_of(
    saga: SagaReads, character_id: str, season: SeasonYear
) -> SeasonPlan | None:
    found = saga.season_plans(
        character_id=character_id, in_season=(season.year, season.season)
    )
    return found[0].record if found else None


def _joinable(
    saga: SagaReads, viewer: Viewer, who: _Learner, given: SeasonPlan
) -> JoinableLesson | None:
    """None for a lesson they can't join, unless it is only that it is full."""
    teacher = seen(viewer, saga, given.character_id)
    place = seen(viewer, saga, given.place_id) if given.place_id else None
    if teacher is None or not isinstance(teacher.record, Character):
        return None
    where = place.record if place else None
    if given.place_id and not isinstance(where, Place):
        return None
    lesson = lesson_of(saga, who.context, given)
    if lesson is None:
        return None
    activity = _taken(lesson.activity)
    if who.is_kept_from(lesson, activity) and not who.finds_full(lesson, activity):
        return None
    left = places_in(lesson.teacher.context, lesson.activity) - len(lesson.students)
    return JoinableLesson(
        teacher_id=given.character_id,
        teacher=teacher.record.name or UNNAMED,
        activity=activity,
        doing=season_label(who.context, activity),
        place=(where.name or UNNAMED) if isinstance(where, Place) else "",
        places_left=max(0, left),
        gains=who.gains(lesson, activity) if left > 0 else "",
    )


def _taken(given: Activity) -> Activity:
    return Activity(name=LESSONS[given.name], subjects=given.subjects)


def _able(
    saga: SagaReads,
    viewer: Viewer,
    who: _Learner,
    teacher_id: str,
    season: SeasonYear,
    subject: PlanSubject | None,
) -> CouldTeach | None:
    """None for one the viewer can't read, and for one who can teach them
    nothing, or gives a lesson then already."""
    found = character_read(saga, viewer, teacher_id, who.context.catalog)
    plan = _plan_of(saga, teacher_id, season)
    theirs = plan.activity if plan else None
    if found is None or (plan and plan.applied) or (theirs and theirs.is_given):
        return None
    context = found[0].rules
    if is_incapacitated(context.character):
        return None
    teacher = InLesson(context=context, days_away=plan.days_away if plan else 0)

    def could_join(given: Activity) -> bool:
        lesson = Lesson(
            season=season,
            teacher=teacher,
            activity=given,
            parma_covers_students=True,
            students=(),
        )
        return not who.is_kept_from(lesson, _taken(given))

    could_give = _could_give(context, subject)
    found_so = {_taken(given): None for given in could_give if could_join(given)}
    activities = tuple(found_so)
    if not activities:
        return None
    return CouldTeach(
        teacher_id=teacher_id,
        teacher=context.character.name or UNNAMED,
        activities=activities,
        their_season=season_label(context, theirs) if theirs else "",
    )


def _could_give(
    context: RuleContext, subject: PlanSubject | None
) -> Iterator[Activity]:
    """Every lesson in what they know, or in `subject`, for the rules to judge."""
    teaching = context.catalog.teaching()
    exposures = [PlanSubject(ability_id=teaching.id)] if teaching else []
    if exposures and unexposed(context, tuple(exposures)):
        # Kept from that, they may still teach and be exposed to a language.
        exposures = [
            PlanSubject(ability_id=each.id, detail=each.detail)
            for each in context.character.abilities
            if is_language(context, each.id)
        ]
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
