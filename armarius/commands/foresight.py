"""What the seasons somebody has planned will have made of them by a later one.

It is worked out for one viewer, who may plan for the character: by the auras that
viewer may read, and by what the character's plans tell them each season gives."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import groupby

from ..calendarium import SeasonYear, order_of, season_of
from ..records import (
    Activity,
    Art,
    Character,
    PlanGain,
    PlanSubject,
    SeasonPlan,
    TeachingRequest,
    VisPawns,
)
from ..rules import (
    NO_AURA,
    RuleContext,
    is_incapacitated,
    pawns_to_study,
    season_gains,
    season_hindrance,
    studied_twice,
    time_lost,
    with_gains,
    within_year,
)
from ..seats import Viewer
from ..store import SagaReads
from .lessons import lesson_given, lesson_of, lessons_giving
from .making import in_their_season
from .place_auras import season_aura
from .request_status import as_joined, asked_for, status_now
from .season_work import when


@dataclass(frozen=True, slots=True)
class ToCome:
    """One season they have planned, or have asked to be taught in."""

    #: Theirs, as it is saved, or as it would be were it accepted.
    plan: SeasonPlan
    activity: Activity
    #: The character as they are now, with what others bring to it.
    around: RuleContext

    @property
    def season(self) -> SeasonYear:
        return when(self.plan)

    @property
    def is_asked_for(self) -> bool:
        return not self.plan.id

    def gains(self, who: Character) -> tuple[PlanGain, ...] | None:
        """What it gives `who`, as the seasons before it leave them; None if they
        couldn't do it by then."""
        there = replace(self.around, character=who)
        lost = time_lost(who, self.season, self.plan.days_away)
        now = season_of(there.saga.date)
        if self.season == now and is_incapacitated(who):
            return None
        if season_hindrance(there, self.activity, lost):
            return None
        return season_gains(there, self.activity, lost)

    def after(self, who: Character) -> Character:
        """`who` once it is over. What they couldn't do leaves them as they were."""
        gains = self.gains(who)
        if gains is None:
            return who
        return without_vis(with_gains(who, gains), self.activity.vis)


@dataclass(frozen=True, slots=True)
class Ahead:
    """Every season from now on that is spoken for."""

    who: Character
    plans: tuple[SeasonPlan, ...] = ()
    planned: tuple[ToCome, ...] = ()
    #: Each lesson they wait to hear about, for a season with nothing planned. There
    #: may be several for one.
    asked: tuple[ToCome, ...] = ()

    def toward(self, subject: PlanSubject) -> tuple[ToCome, ...]:
        """One for each of those seasons, the first first. Of the lessons asked for
        in one, only one can be had, so it is the one that gives most in `subject`
        as the seasons before it leave them."""
        who, plans, found = self.who, self.plans, list[ToCome]()

        def taught(each: ToCome) -> int:
            gains = each.gains(who) or ()
            return sum(one.xp for one in gains if one.subject.key == subject.key)

        every = sorted((*self.planned, *self.asked), key=lambda x: order_of(x.season))
        for season, several in groupby(every, key=lambda each: each.season):
            there = (
                replace(each, around=within_year(each.around, season, plans))
                for each in several
            )
            best = max(there, key=taught)
            found.append(best)
            plans = (*plans, best.plan)
            who = best.after(who)
        return tuple(found)


def without_vis(who: Character, used: Iterable[VisPawns]) -> Character:
    """Them with that much less of each lot."""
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


def seasons_ahead(saga: SagaReads, viewer: Viewer, context: RuleContext) -> Ahead:
    """What they have planned from now on, and which lessons they wait to hear
    about: those their teachers could still give, and that nothing else they have
    planned for the same year rules out."""
    who, now = context.character, order_of(season_of(context.saga.date))
    with saga.snapshot():
        plans = tuple(each.record for each in saga.season_plans(character_id=who.id))
        held = {
            when(each): each
            for each in plans
            if not each.applied and order_of(when(each)) >= now
        }
        planned = tuple(
            ToCome(plan, plan.activity, as_planned(saga, viewer, context, plan))
            for plan in held.values()
            if plan.activity
        )
        asked: list[ToCome] = []
        for request in (x.record for x in saga.teaching_requests(student_id=who.id)):
            plan = held.get(asked_for(request))
            if plan and plan.activity or status_now(saga, request) != "waiting":
                continue
            joins = as_joined(request, plan.days_away if plan else 0)
            if studied_twice(context, [joins], plans):
                continue
            asked += _if_accepted(saga, context, request, joins)
    asked.sort(key=lambda each: order_of(each.season))
    return Ahead(who, plans, planned, tuple(asked))


def _if_accepted(
    saga: SagaReads, context: RuleContext, asks: TeachingRequest, joins: SeasonPlan
) -> Iterator[ToCome]:
    """The season that `asks` is for, were its teacher to accept: nothing if they
    have something else to do in it, or no lesson the character could follow."""
    for given in _givings(saga, context, asks, joins):
        lesson = lesson_of(saga, context, given)
        there = ToCome(joins, asks.activity, replace(context, lesson=lesson))
        if there.gains(context.character) is not None:
            yield there
            return


def _givings(
    saga: SagaReads, context: RuleContext, asks: TeachingRequest, joins: SeasonPlan
) -> Iterator[SeasonPlan]:
    """Each plan by which the one asked could give that lesson: the one they have,
    or else any they could make."""
    assert asks.teacher_id is not None
    if given := lesson_given(saga, joins):
        yield given
        return
    theirs = saga.season_plans(
        character_id=asks.teacher_id, in_season=(asks.year, asks.season)
    )
    held = next((each.record for each in theirs), None)
    if held and held.activity:
        return
    teacher = RuleContext(
        saga=context.saga,
        character=saga.get(Character, asks.teacher_id).record,
        aura=NO_AURA,
        catalog=context.catalog,
    )
    for gives in lessons_giving(teacher, asks.activity):
        yield replace(
            joins,
            character_id=asks.teacher_id,
            teacher_id=None,
            activity=gives,
            days_away=held.days_away if held else 0,
        )


def once_there(
    who: Character, coming: Iterable[ToCome], season: SeasonYear
) -> Character:
    """`who` as they are to be when `season` begins."""
    for each in coming:
        if order_of(each.season) < order_of(season):
            who = each.after(who)
    return who


def most_pawns(context: RuleContext, ahead: Ahead, season: SeasonYear, art: Art) -> int:
    """How many pawns a study of `art` in `season` is to take them by then."""
    coming = ahead.toward(PlanSubject(art=art))
    then = once_there(context.character, coming, season)
    return pawns_to_study(replace(context, character=then), art).total
