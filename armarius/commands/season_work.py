"""What a season's end makes of what everyone was to do with it (DE p. 376)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from ..calendarium import SeasonYear, next_season, season_of
from ..catalog import Catalog
from ..records import (
    LAST_YEAR,
    SEASONS,
    UNNAMED,
    Activity,
    Character,
    PlanGain,
    SeasonPlan,
)
from ..rules import (
    NO_AURA,
    RuleContext,
    default_activity,
    gains_label,
    has_days,
    has_reached,
    is_incapacitated,
    season_gains,
    season_hindrance,
    season_label,
    with_gains,
)
from ..seats import Viewer, can_read
from ..store import SagaReads
from .due import SeasonWorking


def when(plan: SeasonPlan) -> SeasonYear:
    return SeasonYear(plan.season, plan.year)


def order_of(season: SeasonYear) -> tuple[int, int]:
    return season.year, SEASONS.index(season.season)


@dataclass(frozen=True, slots=True)
class _Spending:
    """Somebody the season is still to end for, and what they planned for it."""

    context: RuleContext
    plan: SeasonPlan | None
    #: Why the plan can't be carried out; empty if it can, or if there is none.
    problem: str

    @property
    def who(self) -> Character:
        return self.context.character

    @property
    def is_waited_for(self) -> bool:
        """Whether the season can't end before they have a plan they can carry
        out: a player's magus or companion, unless they can do nothing at all."""
        return (
            self.who.owner != ""
            and self.who.type != "grog"
            and not is_incapacitated(self.who)
        )


def _spending(saga: SagaReads, catalog: Catalog) -> list[_Spending]:
    """All whose season now ending is still to be worked out. A season that was
    worked out is over for them, whatever date the saga is put back to."""
    with saga.snapshot():
        info = saga.info()
        now = season_of(info.date)
        planned = {
            each.record.character_id: each.record
            for each in saga.season_plans(in_season=(now.year, now.season))
        }
        people = [stored.record for stored in saga.find(Character)]
    found: list[_Spending] = []
    for who in people:
        plan = planned.get(who.id)
        if not has_days(who) or (plan and plan.applied):
            continue
        context = RuleContext(saga=info, character=who, aura=NO_AURA, catalog=catalog)
        stops = season_hindrance(context, plan.activity) if plan else None
        found.append(_Spending(context, plan, stops.words if stops else ""))
    return found


@dataclass(frozen=True, slots=True)
class LacksPlan:
    """Somebody a season can't end for yet, as one viewer may be told of them."""

    #: None, with "Someone" for a name, for one the viewer may not know of.
    character_id: str | None
    name: str
    #: What stops them doing as planned; empty if nothing is planned, or for one
    #: the viewer may not know of.
    problem: str

    @property
    def words(self) -> str:
        if self.problem:
            return f"{self.name} can't do what is planned for it: {self.problem}"
        return f"{self.name} has no plan for it."


def lacking_plans(
    saga: SagaReads, catalog: Catalog, viewer: Viewer
) -> tuple[LacksPlan, ...]:
    """Each the season that is now ending waits for, by name."""
    lacking: list[LacksPlan] = []
    for each in _spending(saga, catalog):
        if not each.is_waited_for or (each.plan and not each.problem):
            continue
        if can_read(viewer, each.who):
            name = each.who.name or UNNAMED
            lacking.append(LacksPlan(each.who.id, name, each.problem))
        else:
            lacking.append(LacksPlan(None, "Someone", ""))
    return tuple(sorted(lacking, key=lambda each: each.name.casefold()))


def unready(saga: SagaReads, catalog: Catalog, viewer: Viewer) -> str:
    """Why the season can't end, in words that name only who `viewer` may know
    of. Empty if it can."""
    if not (lacking := lacking_plans(saga, catalog, viewer)):
        return ""
    ending = season_of(saga.info().date)
    return " ".join((f"{ending} can't end yet.", *(each.words for each in lacking)))


def spend_season(working: SeasonWorking) -> None:
    """Give everyone what their season gave them. What each did is worked out
    from the saga as it stood before any of it is saved, so their order changes
    nothing. Whoever has no plan they can carry out does as they do by default,
    unless they can do nothing."""
    done: list[Callable[[], None]] = []
    for each in _spending(working.saga, working.catalog):
        plan, activity = each.plan, None
        if plan is not None and not each.problem:
            activity = plan.activity
        elif not is_incapacitated(each.who):
            activity = default_activity(each.context)
        if activity is not None:
            done.append(_outcome(working, each, activity))
    for save in done:
        save()


def _outcome(
    working: SeasonWorking, spending: _Spending, activity: Activity
) -> Callable[[], None]:
    """What saves the season and tells of it, all of it worked out."""
    context, who = spending.context, spending.who
    now = season_of(context.saga.date)
    gains = season_gains(context, activity)
    after = with_gains(who, gains)
    plan = None if spending.problem else spending.plan
    # Nothing else of a plan they couldn't carry out is true of what they did.
    spent = replace(
        plan
        or SeasonPlan(
            id=spending.plan.id if spending.plan else "",
            character_id=who.id,
            year=now.year,
            season=now.season,
            activity=activity,
        ),
        applied=True,
        gains=gains,
    )
    words = _told(spending, activity, gains, now)

    def save() -> None:
        working.put(after)
        if spending.plan is None:
            working.plan(spent)
        else:
            working.put(spent)
        if not spending.problem:
            more = _carry_on(working, replace(context, character=after), spent)
        else:
            more = ""
        working.tell(f"{words}{more}", (who.id,))

    return save


def _told(
    spending: _Spending,
    activity: Activity,
    gains: tuple[PlanGain, ...],
    now: SeasonYear,
) -> str:
    """The Diary's line. It is for whoever reads their lines, who may not know of
    the Place they were at or who was with them, so it names neither."""
    context, name = spending.context, spending.who.name or UNNAMED
    did = season_label(context, activity)
    if spending.plan and not spending.problem:
        begins = f"{name} spent {now} in {did}"
    elif spending.plan:
        begins = f"{name} couldn't do what was planned for {now}, and spent it in {did}"
    else:
        begins = f"{name} had no plan for {now}, and spent it in {did}"
    return f"{begins}. They gained {gains_label(context, gains)}."


def _carry_on(working: SeasonWorking, context: RuleContext, spent: SeasonPlan) -> str:
    """Plan another season of a run made "until done" if it isn't and none is to
    come, and drop what is left of one that is. What the Diary adds of it."""
    if spent.goal is None:
        return ""
    plans = [
        stored.record
        for stored in working.saga.season_plans(character_id=spent.character_id)
    ]
    left = [
        each
        for each in plans
        if each.run_id == spent.run_id
        and not each.applied
        and order_of(when(each)) > order_of(when(spent))
    ]
    if has_reached(context, spent.activity, spent.goal):
        for each in left:
            working.drop(each)
        return " That is as far as they meant to go."
    if left:
        return ""
    taken = {when(each) for each in plans}
    season = next_season(when(spent))
    while season in taken:
        season = next_season(season)
    if season.year > LAST_YEAR:
        return ""
    more = replace(
        spent, id="", year=season.year, season=season.season, applied=False, gains=()
    )
    working.plan(more)
    return f" They are to go on with it in {season}."
