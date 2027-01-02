"""The lessons of a saga, put together from everyone's Season plans.

What these give is of the whole saga, so whoever shows any of it leaves out what
its reader may not know.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import replace

from ..calendarium import SeasonYear
from ..records import HERMETIC_LESSONS, Activity, Character, SeasonPlan
from ..rules import (
    NO_AURA,
    InLesson,
    Lesson,
    RuleContext,
    asks_whose_subject,
    could_give,
    has_days,
    improves_once_a_year,
    teaching_exposures,
    within_year,
)
from ..store import SagaReads

#: Each student with the plan that makes them one.
type Students = tuple[tuple[SeasonPlan, InLesson], ...]


def in_their_year(
    saga: SagaReads, context: RuleContext, season: SeasonYear
) -> RuleContext:
    """`context` with what its character studies earlier in the year of `season`,
    where that bears on what they can."""
    if not improves_once_a_year(context):
        return context
    plans = saga.season_plans(character_id=context.character.id)
    return within_year(context, season, (each.record for each in plans))


def as_anyone_reads(plan: SeasonPlan) -> SeasonPlan:
    """`plan` without what its character's player alone may read: the work on a book
    that they are to do. What a season gave them, once it is over, anyone who reads
    them may know."""
    if plan.applied or plan.work is None:
        return plan
    return replace(plan, work=None, making_id=None, source_ids=())


def lesson_given(saga: SagaReads, plan: SeasonPlan) -> SeasonPlan | None:
    """Their teacher's plan to give the lesson they are a student in by `plan`;
    None if nobody is to give it, or it is over."""
    taken = plan.activity
    if taken is None or plan.teacher_id is None or plan.teacher_id == plan.character_id:
        return None
    found = saga.season_plans(
        character_id=plan.teacher_id, in_season=(plan.year, plan.season)
    )
    return next(
        (
            each.record
            for each in found
            if not each.record.applied
            and each.record.activity
            and each.record.activity.is_lesson_of(taken)
        ),
        None,
    )


def lessons_giving(teacher: RuleContext, taken: Activity) -> Iterator[Activity]:
    """Each thing `teacher` could do to give the lesson a student is `taken` in, one
    for each Exposure open to them. Training is said to be in another subject than
    the one they concentrate on, if they do on any of it."""
    if taken.name in HERMETIC_LESSONS:
        for exposure in teaching_exposures(teacher):
            yield replace(taken, exposure=(exposure,))
        return
    subject = taken.subjects[0]
    for each in could_give(teacher, subject):
        if not each.is_lesson_of(taken):
            continue
        said = each.in_their_subject
        if said is not None and not asks_whose_subject(teacher, subject):
            said = None
        yield replace(each, in_their_subject=said)


def in_their_lesson(
    saga: SagaReads, context: RuleContext, plan: SeasonPlan
) -> RuleContext:
    """`context` with the lesson its character gives or is a student in by
    `plan`. None if it isn't of a lesson, or its teacher doesn't give that one
    there now."""
    doing = plan.activity
    if doing and doing.is_given:
        given = plan
    else:
        given = lesson_given(saga, plan) if doing and doing.is_taken else None
        if given is None or given.place_id != plan.place_id:
            return replace(context, lesson=None)
    return replace(context, lesson=lesson_of(saga, context, given))


def students_of(saga: SagaReads, given: SeasonPlan) -> list[SeasonPlan]:
    """The plan of everyone who is a student in the lesson that `given`, saved or
    not, gives where it is."""
    lesson = given.activity
    if lesson is None:
        return []
    found = saga.season_plans(
        teacher_id=given.character_id, in_season=(given.year, given.season)
    )
    return [each.record for each in found if given.is_joined_by(each.record)]


def students_by_teacher(
    saga: SagaReads, context: RuleContext
) -> Mapping[str, Students]:
    """Everyone who is to be taught in any season to come, by who teaches them."""
    found: dict[str, Students] = {}
    for plan in (stored.record for stored in saga.season_plans()):
        if plan.teacher_id and plan.activity and not plan.applied:
            student = (plan, _in_lesson(saga, context, plan))
            found[plan.teacher_id] = (*found.get(plan.teacher_id, ()), student)
    return found


def lesson_of(
    saga: SagaReads, context: RuleContext, given: SeasonPlan
) -> Lesson | None:
    """What is `given`, with everyone in it but the character of `context`.
    None if it gives none."""
    students = ((x, _in_lesson(saga, context, x)) for x in students_of(saga, given))
    return lesson_among(
        given, _in_lesson(saga, context, given), students, context.character.id
    )


def lesson_among(
    given: SeasonPlan,
    teacher: InLesson,
    students: Iterable[tuple[SeasonPlan, InLesson]],
    character_id: str,
) -> Lesson | None:
    """As `lesson_of`, for the character with that id, of a `given` that may not be
    saved and whichever of its teacher's `students` are in it."""
    if given.activity is None:
        return None
    left_out = (given.character_id, character_id)
    return Lesson(
        season=SeasonYear(given.season, given.year),
        teacher=teacher,
        activity=given.activity,
        parma_covers_students=given.parma_covers_students,
        students=tuple(
            who
            for plan, who in students
            if given.is_joined_by(plan)
            and plan.character_id not in left_out
            and has_days(who.context.character)
        ),
    )


def _in_lesson(saga: SagaReads, context: RuleContext, plan: SeasonPlan) -> InLesson:
    """Whoever `plan` is for, in the saga `context` is of, with what they study
    earlier in its year, as far as the others in the lesson may know of it."""
    who = saga.get(Character, plan.character_id).record
    theirs = RuleContext(
        saga=context.saga, character=who, aura=NO_AURA, catalog=context.catalog
    )
    if improves_once_a_year(theirs):
        plans = saga.season_plans(character_id=who.id)
        known = (as_anyone_reads(each.record) for each in plans)
        theirs = within_year(theirs, SeasonYear(plan.season, plan.year), known)
    return InLesson(context=theirs, days_away=plan.days_away)
