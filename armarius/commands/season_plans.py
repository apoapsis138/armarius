"""Planning what a character does with their seasons, as Commands.

Whoever reads a plan's character reads the plan, so no refusal or Diary line
here says anything of a Place, which some of them may not know of."""

from __future__ import annotations

import secrets
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace

from ..calendarium import SeasonYear, days_in, next_season, season_of
from ..records import (
    LAST_YEAR,
    MOST_GOAL,
    MOST_SEASONS_IN_RUN,
    MOST_YEARS_AHEAD,
    UNNAMED,
    Activity,
    Character,
    Covenant,
    Place,
    SeasonPlan,
)
from ..rules import (
    RuleContext,
    WorkShort,
    has_reached,
    is_dead,
    season_hindrance,
    season_label,
    seasons_until,
    time_lost,
    too_little_work,
)
from ..seats import seen
from .character_command import CharacterCommand, read_character
from .command import Change, Command, RecordsRead, Refusal
from .season_work import order_of, spent_in, when


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonRuling:
    """What a storyguide says of a season, both parts each time. Nobody else may
    say anything of it."""

    #: How many days of it they are away, apart from any they are badly hurt for.
    #: It is of the first season alone.
    days_away: int = 0
    #: Whether it, and all planned with it, count as seasons of work they owe.
    #: None leaves each as it was, unless they are to do something else.
    work_excused: bool | None = False


class TooLittleWork(Refusal):
    """A plan refused for the work it takes them from, which only a ruling of
    their storyguide's allows."""

    def __init__(self, short: WorkShort) -> None:
        super().__init__(short.words)
        #: How many more seasons of work it would take.
        self.seasons = short.seasons


@dataclass(frozen=True, slots=True)
class _Checked:
    """What a plan is for, once the character, their seasons and the work they owe
    allow it. Its Place and who asks are still to be checked."""

    #: What is planned for its first season already.
    held: SeasonPlan | None
    changing: list[SeasonPlan]
    #: All it is for; none for a drop, or for a run that stays as long as it is.
    seasons: list[SeasonYear] = field(default_factory=list[SeasonYear])


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanSeason(Command):
    """Say what a character is to do with a season, and if `times` or `until`
    says so, with those after it. `read` holds every plan it changes."""

    read: RecordsRead
    character_id: str
    season: SeasonYear
    #: None to drop the plan.
    activity: Activity | None
    #: None to leave a plan where it is, and to put a new one at their
    #: covenant's Place, if the asker is shown the covenant. They may not be shown
    #: the Place.
    place_id: str | None = None
    times: int = 1
    #: The score, in every subject, that a run made "until done" goes on to. None
    #: leaves the rest of a run its own, if it is still of the same activity.
    until: int | None = None
    #: Whether what is planned for the rest of the season's run changes too.
    later: bool = False
    #: None leaves what was ruled of a plan there is already as it is, unless they
    #: are to do something else, which ends its excuse.
    ruling: SeasonRuling | None = None

    def apply(self, change: Change) -> str:
        context = read_character(
            change.saga,
            change.catalog,
            self.read,
            self.character_id,
            before="their season was planned",
        )
        who = context.character
        found = change.saga.season_plans(character_id=who.id)
        checked = self._checked(context, [stored.record for stored in found])
        held, changing = checked.held, checked.changing
        name = who.name or UNNAMED
        if self.activity is None:
            self._refuse_drop(change, who, changing)
            return self._drop(change, name, changing)
        place_id = self._place(change, who)
        said = season_label(context, self.activity)
        if self.later:
            return self._change_rest(change, name, changing, place_id, said)
        seasons = checked.seasons
        run_id = _run_id(len(seasons), self.until)
        made = self._made(who, self.activity, place_id, run_id)
        for season in seasons:
            new = replace(made, year=season.year, season=season.season)
            if season == self.season:
                excused = self._is_excused(held)
                away = self._days_away(held)
                new = replace(new, days_away=away, work_excused=excused)
            if held is not None and season == self.season:
                at = place_id if self.place_id else held.place_id
                change.write.put(replace(new, id=held.id, place_id=at))
            else:
                change.write.create(new)
        return f"{name} is to spend {self._span(seasons)} in {said}{_aim(self.until)}.{self._ruled()}"

    def why_not(
        self, context: RuleContext, plans: Iterable[SeasonPlan]
    ) -> Refusal | None:
        """Why it would be refused for the character in `context`, whose plans
        are `plans`, apart from what a Place or who asks could add; None if
        nothing would stop it."""
        try:
            self._checked(context, plans)
        except Refusal as refusal:
            return refusal
        return None

    def _checked(self, context: RuleContext, found: Iterable[SeasonPlan]) -> _Checked:
        """What it is for and the plans it changes. Refusal if they can't spend
        it so, whoever asks."""
        self._refuse_outright(context)
        who, plans = context.character, {when(each): each for each in found}
        held = plans.get(self.season)
        if held is not None and held.applied:
            raise Refusal(f"What they did with {self.season} is already worked out.")
        changing = self._changing(held, plans)
        for each in changing:
            if each.id not in self.read.versions:
                raise Refusal(
                    f"A plan was made for {when(each)} since this was read.",
                    reason="stale",
                )
        if self.activity is None:
            return _Checked(held, changing)
        days_away = self._days_away(held)
        away = {when(each): each.days_away for each in changing}
        for season, days in (away | {self.season: days_away}).items():
            lost = time_lost(who, season, days)
            if stops := season_hindrance(context, self.activity, lost):
                raise Refusal(stops.words)
        if self.until and has_reached(context, self.activity, self.until):
            raise Refusal("They have already come that far.")
        if self.later:
            owing = [when(each) for each in changing if not self._is_excused(each)]
            self._refuse_too_little_work(context, plans, owing)
            return _Checked(held, changing)
        seasons = self._seasons(context)
        for season in seasons[1:]:
            if season in plans:
                raise Refusal(f"{who.name or UNNAMED} already has a plan for {season}.")
        owing = [] if self._is_excused(held) else [self.season]
        owing += [] if self._is_excused(None) else seasons[1:]
        self._refuse_too_little_work(context, plans, owing)
        return _Checked(held, changing, seasons)

    def _refuse_outright(self, context: RuleContext) -> None:
        """Refuse a season that can't be planned for the character, and a run of
        no such length."""
        who = context.character
        if who.play_state == "In Creation":
            raise Refusal("A character In Creation has no seasons to plan yet.")
        if is_dead(who):
            raise Refusal("The dead have no seasons to plan.")
        now = season_of(context.saga.date)
        if order_of(self.season) < order_of(now):
            raise Refusal(f"{self.season} is over, so nothing can be planned for it.")
        if self.activity is not None:
            self._refuse_too_far(self.season, now)
        if not 1 <= self.times <= MOST_SEASONS_IN_RUN:
            raise Refusal(f"A run is of 1 to {MOST_SEASONS_IN_RUN} seasons.")
        if self.until is not None and not 1 <= self.until <= MOST_GOAL:
            raise Refusal(f"A run goes on to a score from 1 to {MOST_GOAL}.")
        if self.times > 1 and (self.until is not None or self.later):
            raise Refusal("A run is of so many seasons, or until done, or as it was.")

    def _refuse_too_far(self, season: SeasonYear, now: SeasonYear) -> None:
        if season.year > min(now.year + MOST_YEARS_AHEAD, LAST_YEAR):
            raise Refusal(
                f"A season is planned at most {MOST_YEARS_AHEAD} years ahead."
            )

    def _days_away(self, held: SeasonPlan | None) -> int:
        """Of the first season it is for."""
        if self.ruling is None:
            return held.days_away if held else 0
        days = self.ruling.days_away
        if not 0 <= days <= days_in(self.season):
            raise Refusal(f"{self.season} has {days_in(self.season)} days.")
        return days

    def _is_excused(self, held: SeasonPlan | None) -> bool:
        """Whether a season that was planned as `held` counts as work they owe,
        whatever they do with it."""
        if self.ruling is not None and self.ruling.work_excused is not None:
            return self.ruling.work_excused
        if held is None or self.activity is None:
            return False
        return held.work_excused and _is_same(held.activity, self.activity)

    def _ruled(self) -> str:
        """What the Diary adds of a storyguide's ruling."""
        if self.ruling is None:
            return ""
        days = self.ruling.days_away
        away = f" They are away for {days} day{'s' * (days != 1)} of {self.season}."
        excused = " It counts as work they owe."
        return away * (days > 0) + excused * bool(self.ruling.work_excused)

    def _refuse_drop(
        self, change: Change, who: Character, plans: list[SeasonPlan]
    ) -> None:
        """Only their storyguide drops a plan that says they are away."""
        if self.ruling is not None:
            raise Refusal("There is no plan for that to be said of.")
        if any(each.days_away for each in plans) and not change.viewer.runs(who):
            raise Refusal(
                "Their storyguide has said that they are away, so only the "
                "storyguide can drop that plan. You can still change it."
            )

    def _refuse_too_little_work(
        self,
        context: RuleContext,
        plans: dict[SeasonYear, SeasonPlan],
        seasons: list[SeasonYear],
    ) -> None:
        """Refuse what takes them from work they owe in any year of `seasons`."""
        assert self.activity is not None
        others = [each for season, each in plans.items() if season not in seasons]
        for year, count in Counter(each.year for each in seasons).items():
            spent = spent_in(year, others)
            if short := too_little_work(context, year, self.activity, count, spent):
                raise TooLittleWork(short)

    def _changing(
        self, held: SeasonPlan | None, plans: dict[SeasonYear, SeasonPlan]
    ) -> list[SeasonPlan]:
        """The plans there are already that this changes."""
        if held is None:
            if self.activity is None or self.later:
                raise Refusal(f"Nothing is planned for {self.season}.")
            return []
        if not self.later or not held.run_id:
            return [held]
        return [
            each
            for season, each in plans.items()
            if each.run_id == held.run_id
            and not each.applied
            and order_of(season) >= order_of(self.season)
        ]

    def _drop(self, change: Change, name: str, plans: list[SeasonPlan]) -> str:
        for each in plans:
            change.write.delete(SeasonPlan, each.id)
        return f"{name} has no plan for {self._span([when(e) for e in plans])} now."

    def _change_rest(
        self,
        change: Change,
        name: str,
        plans: list[SeasonPlan],
        place_id: str | None,
        said: str,
    ) -> str:
        assert self.activity is not None
        goal = self.until
        if goal is None and _is_same(plans[0].activity, self.activity):
            goal = plans[0].goal
        # A new id, as a run that gets to its goal drops all that is left of it.
        run_id = _run_id(len(plans), goal)
        for each in plans:
            at = place_id if self.place_id else each.place_id
            first = when(each) == self.season
            change.write.put(
                replace(
                    each,
                    activity=self.activity,
                    place_id=at,
                    run_id=run_id,
                    goal=goal,
                    days_away=self._days_away(each) if first else each.days_away,
                    work_excused=self._is_excused(each),
                )
            )
        span = self._span([when(each) for each in plans])
        return f"{name} is now to spend {span} in {said}{_aim(goal)}.{self._ruled()}"

    def _place(self, change: Change, who: Character) -> str | None:
        """Refuse a Place the asker can't read, one that isn't there and any other
        kind of record in the same words."""
        if self.place_id is not None:
            stored = seen(change.viewer, change.saga, self.place_id)
            if stored is None or not isinstance(stored.record, Place):
                raise Refusal("There is no such Place to spend a season at.")
            return self.place_id
        if who.covenant_id is None:
            return None
        # Its Place would tell them of a covenant they aren't shown.
        home = seen(change.viewer, change.saga, who.covenant_id)
        if home is None or not isinstance(home.record, Covenant):
            return None
        return home.record.place_id

    def _seasons(self, context: RuleContext) -> list[SeasonYear]:
        """The seasons it is for, the first first."""
        assert self.activity is not None
        now = season_of(context.saga.date)
        if self.until is None:
            seasons = list(_from(self.season, self.times))
            self._refuse_too_far(seasons[-1], now)
            return seasons
        takes = seasons_until(context, self.activity, self.until, MOST_SEASONS_IN_RUN)
        seasons = _from(self.season, takes or MOST_SEASONS_IN_RUN)
        last = min(now.year + MOST_YEARS_AHEAD, LAST_YEAR)
        return [each for each in seasons if each.year <= last]

    def _made(
        self, who: Character, activity: Activity, place_id: str | None, run_id: str
    ) -> SeasonPlan:
        return SeasonPlan(
            id="",
            character_id=who.id,
            year=self.season.year,
            season=self.season.season,
            activity=activity,
            place_id=place_id,
            run_id=run_id,
            goal=self.until,
            work_excused=self._is_excused(None),
        )

    def _span(self, seasons: list[SeasonYear]) -> str:
        first, last = seasons[0], seasons[-1]
        if first == last:
            return str(first)
        return f"{len(seasons)} seasons from {first} to {last}"


def _is_same(one: Activity, other: Activity) -> bool:
    """Whether the two are spent alike. Subjects share a season evenly, so their
    order is nothing."""
    return one.name == other.name and set(one.subjects) == set(other.subjects)


def _aim(goal: int | None) -> str:
    return f", until they have a score of {goal}" if goal else ""


def _run_id(seasons: int, until: int | None) -> str:
    return secrets.token_hex(12) if seasons > 1 or until else ""


def _from(season: SeasonYear, count: int) -> Iterator[SeasonYear]:
    for _ in range(count):
        yield season
        season = next_season(season)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDefaultPlan(CharacterCommand):
    """Say what a character does with each season nobody planned, or None for what
    the rule says."""

    called = "A default's change"
    activity: Activity | None

    def changed(self, context: RuleContext) -> Character:
        if self.activity and (stops := season_hindrance(context, self.activity)):
            raise ValueError(stops.words)
        return replace(context.character, default_plan=self.activity)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        name = after.character.name or UNNAMED
        if self.activity is None:
            return f"{name} spends a season nobody planned as the rules say."
        did = season_label(after, self.activity)
        return f"{name} spends a season nobody planned in {did}."
