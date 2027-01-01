"""What a character is to do with their seasons, what each of those gave them,
what another would give, and who the season now ending waits for."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ..calendarium import SeasonYear
from ..catalog import Catalog
from ..commands import LacksPlan, lacking_plans
from ..commands.season_work import known_home, when
from ..records import UNNAMED, Activity, Character, Place, PlanGain, SeasonPlan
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
)
from ..seats import Viewer, seen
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
    first; None if there is no such character `viewer` may read."""
    with saga.snapshot():
        found = character_read(saga, viewer, character_id, catalog)
        if found is None:
            return None
        read = read_plans(saga, viewer, found[0].character)
    return tuple(drawn(found[0], read, each) for each in read.plans)


@dataclass(frozen=True, slots=True)
class PlansRead:
    """A character's plans with the Places in them, as one viewer may have them."""

    plans: tuple[Stored[SeasonPlan], ...]
    #: What each Place is called, by its id; empty for one they may not know of.
    places: Mapping[str | None, str]
    #: Where they spend a season nobody planned; empty as above.
    home: str


def read_plans(saga: SagaReads, viewer: Viewer, character: Character) -> PlansRead:
    """`character` is as `viewer` may read them."""
    with saga.snapshot():
        plans = tuple(saga.season_plans(character_id=character.id))
        home = known_home(saga, character)
        named = {home, *(each.record.place_id for each in plans)}
        places = {each: _place_name(saga, viewer, each) for each in named}
    return PlansRead(plans=plans, places=places, home=places[home])


def drawn(
    seen_context: SeenContext, read: PlansRead, stored: Stored[SeasonPlan]
) -> PlannedSeason:
    plan, context = stored.record, seen_context.rules
    problem, gains = "They couldn't do it." if plan.missed else "", plan.gains
    season, lost = when(plan), NO_TIME_LOST
    if not plan.applied and seen_context.standing != "anyone":
        lost = time_lost(context.character, season, plan.days_away)
        stops = season_hindrance(context, plan.activity, lost)
        problem = stops.words if stops else ""
        gains = () if stops else season_gains(context, plan.activity, lost)
    return PlannedSeason(
        plan_id=plan.id,
        version=stored.version,
        season=season,
        activity=plan.activity,
        doing=season_label(context, plan.activity),
        place=read.places.get(plan.place_id, ""),
        applied=plan.applied,
        gains=gains_label(context, gains),
        gained=gains,
        problem=problem,
        run_id=plan.run_id,
        goal=plan.goal,
        days_away=plan.days_away,
        work_excused=plan.work_excused,
        lost=lost.words,
    )


def _place_name(saga: SagaReads, viewer: Viewer, place_id: str | None) -> str:
    stored = seen(viewer, saga, place_id) if place_id else None
    if stored is None or not isinstance(stored.record, Place):
        return ""
    return stored.record.name or UNNAMED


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
