"""The lessons of a saga, put together from everyone's Season plans.

What these give is of the whole saga, so whoever shows any of it leaves out what
its reader may not know.
"""

from __future__ import annotations

from dataclasses import replace

from ..calendarium import SeasonYear
from ..records import Character, SeasonPlan
from ..rules import (
    NO_AURA,
    InLesson,
    Lesson,
    RuleContext,
    has_days,
    improves_once_a_year,
    within_year,
)
from ..store import SagaReads


def in_their_year(
    saga: SagaReads, context: RuleContext, season: SeasonYear
) -> RuleContext:
    """`context` with what its character studies earlier in the year of `season`,
    where that bears on what they can."""
    if not improves_once_a_year(context):
        return context
    plans = saga.season_plans(character_id=context.character.id)
    return within_year(context, season, (each.record for each in plans))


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
    return [
        each.record
        for each in found
        if not each.record.applied
        and each.record.activity
        and lesson.is_lesson_of(each.record.activity)
        and each.record.place_id == given.place_id
    ]


def lesson_of(
    saga: SagaReads, context: RuleContext, given: SeasonPlan
) -> Lesson | None:
    """What is `given`, with everyone in it but the character of `context`.
    None if it gives none."""
    lesson = given.activity
    if lesson is None:
        return None
    left_out = (given.character_id, context.character.id)
    students = (
        _in_lesson(saga, context, each)
        for each in students_of(saga, given)
        if each.character_id not in left_out
    )
    return Lesson(
        season=SeasonYear(given.season, given.year),
        teacher=_in_lesson(saga, context, given),
        activity=lesson,
        parma_covers_students=given.parma_covers_students,
        students=tuple(each for each in students if has_days(each.context.character)),
    )


def _in_lesson(saga: SagaReads, context: RuleContext, plan: SeasonPlan) -> InLesson:
    """Whoever `plan` is for, in the saga `context` is of, with what they study
    earlier in its year."""
    who = saga.get(Character, plan.character_id).record
    theirs = RuleContext(
        saga=context.saga, character=who, aura=NO_AURA, catalog=context.catalog
    )
    theirs = in_their_year(saga, theirs, SeasonYear(plan.season, plan.year))
    return InLesson(context=theirs, days_away=plan.days_away)
