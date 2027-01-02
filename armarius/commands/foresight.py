"""What the seasons somebody has planned will have made of them by a later one.

What is foreseen is worked out for one viewer, by the auras that viewer may read,
and for a viewer who may plan for the character alone: a teacher they can't read
counts toward it."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

from ..calendarium import SeasonYear, order_of, season_of
from ..records import Activity, Art, Character, SeasonPlan, TeachingRequest, VisPawns
from ..rules import (
    NO_AURA,
    InLesson,
    RuleContext,
    pawns_to_study,
    season_gains,
    season_hindrance,
    time_lost,
    with_gains,
)
from ..seats import Viewer
from ..store import SagaReads
from .lessons import in_their_year, lesson_among, lessons_giving
from .making import in_their_season
from .place_auras import season_aura
from .request_status import asked_for, status_now
from .season_work import when


@dataclass(frozen=True, slots=True)
class ToCome:
    """One season they have planned, or have asked to be taught in."""

    season: SeasonYear
    activity: Activity
    #: The character as they are now, with what others bring to it.
    around: RuleContext
    days_away: int = 0

    def after(self, who: Character) -> Character:
        """`who`, as the seasons before it leave them, once it is over. What they
        couldn't do by then leaves them as they were."""
        there = replace(self.around, character=who)
        lost = time_lost(who, self.season, self.days_away)
        if season_hindrance(there, self.activity, lost):
            return who
        learned = with_gains(who, season_gains(there, self.activity, lost))
        return without_vis(learned, self.activity.vis)


def without_vis(who: Character, used: Iterable[VisPawns]) -> Character:
    """Them with that much less of each lot, as anyone who reads of them knows it:
    whatever taints it is left out."""
    pawns = {each.lot_id: each.pawns for each in used}
    left = tuple(
        replace(lot, pawns=kept)
        for lot in who.raw_vis
        if (kept := lot.pawns - pawns.get(lot.id, 0)) > 0
    )
    return replace(who, raw_vis=left)


def as_planned(
    saga: SagaReads, viewer: Viewer, context: RuleContext, plan: SeasonPlan
) -> RuleContext:
    """`context` as `in_their_season` has it, in the aura `viewer` may read where
    they study raw vis."""
    there = in_their_season(saga, context, plan)
    if plan.activity is None or not plan.activity.studies_vis:
        return there
    return replace(there, aura=season_aura(plan.place_id, saga, viewer))


def to_come(
    saga: SagaReads, viewer: Viewer, context: RuleContext
) -> tuple[ToCome, ...]:
    """Each season from now on that they have a plan for, or wait to hear whether
    they are to be taught in, the first first."""
    who, now = context.character, season_of(context.saga.date)
    with saga.snapshot():
        plans = {
            when(each.record): each.record
            for each in saga.season_plans(character_id=who.id)
            if not each.record.applied and order_of(when(each.record)) >= order_of(now)
        }
        found = {
            season: ToCome(
                season,
                plan.activity,
                as_planned(saga, viewer, context, plan),
                plan.days_away,
            )
            for season, plan in plans.items()
            if plan.activity
        }
        for stored in saga.teaching_requests(student_id=who.id):
            season = asked_for(stored.record)
            if season in found or status_now(saga, stored.record) != "waiting":
                continue
            held = plans.get(season)
            days = held.days_away if held else 0
            if there := _if_accepted(saga, context, stored.record):
                found[season] = ToCome(season, stored.record.activity, there, days)
    return tuple(found[each] for each in sorted(found, key=order_of))


def _if_accepted(
    saga: SagaReads, context: RuleContext, asks: TeachingRequest
) -> RuleContext | None:
    """`context` in the lesson `asks` is for, were its teacher to accept; None if
    there is no such lesson for them to give."""
    assert asks.teacher_id is not None
    season = asked_for(asks)
    teacher = RuleContext(
        saga=context.saga,
        character=saga.get(Character, asks.teacher_id).record,
        aura=NO_AURA,
        catalog=context.catalog,
    )
    gives = next(lessons_giving(teacher, asks.activity), None)
    given = SeasonPlan(
        id="",
        character_id=teacher.character.id,
        year=season.year,
        season=season.season,
        activity=gives,
    )
    plans = saga.season_plans(character_id=teacher.character.id)
    days = (x.record.days_away for x in plans if when(x.record) == season)
    gives_it = InLesson(
        context=in_their_year(saga, teacher, season), days_away=next(days, 0)
    )
    lesson = lesson_among(given, gives_it, (), asks.student_id)
    if lesson is None:
        return None
    return replace(in_their_year(saga, context, season), lesson=lesson)


def once_there(
    who: Character, coming: Iterable[ToCome], season: SeasonYear
) -> Character:
    """`who` as they are to be when `season` begins."""
    for each in coming:
        if order_of(each.season) < order_of(season):
            who = each.after(who)
    return who


def most_pawns(
    context: RuleContext, coming: Iterable[ToCome], season: SeasonYear, art: Art
) -> int:
    """How many pawns a study of `art` in `season` is to take them by then."""
    then = once_there(context.character, coming, season)
    return pawns_to_study(replace(context, character=then), art).total
