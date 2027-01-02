"""What an apprenticeship planned season by season has of its master: a season of
each year (DE p. 270), and less of all of them from a weak one (DE p. 152).

That what a weak parens costs is shared out by the year is our reading.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear, order_of
from ..records import Activity, PlanGain, SeasonPlan, TypedTeacher
from .apprenticeship import spells_taught
from .breakdown import Line
from .context import FewerLevels, Lesson, RuleContext
from .experience import apprenticeship_stage
from .stage_years import given_once, is_by_seasons

#: What teaches them nothing that a weak parens could take from.
_TEACHES_NO_XP: Final = ("opening_the_arts", "learning_spells_from_teacher")


def is_master(context: RuleContext, doing: Activity, typed: TypedTeacher) -> bool:
    """Whether a typed teacher is the one who trains them: whoever opens their Arts,
    or has the name of their parens. Any is, while nobody has said who that is."""
    parens = context.character.parens_name
    return doing.name == "opening_the_arts" or (
        not parens or typed.name.casefold() == parens.casefold()
    )


def is_from_master(activity: Activity | None, lesson: Lesson | None) -> bool:
    if activity is None or activity.name == "lab_help":
        return activity is not None
    return activity.is_taken and lesson is not None and lesson.by_master


@dataclass(slots=True, kw_only=True)
class WeakYears:
    """What their apprenticeship gives less of, as its seasons go by: so much a year,
    and what one year had too little to give, another does."""

    because: str
    xp: int
    levels: int
    begins: int
    years: int
    #: Experience that the last years can't give, which the first then do.
    ahead: int = 0
    _xp_taken: int = 0
    _levels_taken: int = 0

    def _by(self, year: int, of: int) -> int:
        """How much of it is owed by the time `year` begins."""
        return of * min(max(year - self.begins, 0), self.years) // self.years

    def _has(self, season: SeasonYear) -> bool:
        return self.begins <= season.year < self.begins + self.years

    def fewer_levels(self, season: SeasonYear) -> FewerLevels | None:
        due = self._by(season.year + 1, self.levels) - self._levels_taken
        if due <= 0 or not self._has(season):
            return None
        return FewerLevels(due, self.because)

    def taught_spells(self, context: RuleContext, activity: Activity) -> None:
        if context.lesson and context.fewer_levels:
            had = spells_taught(context, context.lesson, activity)
            self._levels_taken += had.highest - had.most

    def less(
        self, season: SeasonYear, gains: tuple[PlanGain, ...], *, waits: bool
    ) -> tuple[PlanGain, ...]:
        """What is left of a season's `gains`. One that `waits` for their master's
        lesson later in the year gives only what other years couldn't."""
        if not self._has(season):
            return gains
        owed = self._by(season.year + (not waits), self.xp) + self.ahead
        left: list[PlanGain] = []
        for each in gains:
            takes = min(each.xp, max(min(owed, self.xp) - self._xp_taken, 0))
            self._xp_taken += takes
            if each.xp > takes or not each.xp:
                left.append(replace(each, xp=each.xp - takes))
        return tuple(left)

    def short(self, now: int) -> int:
        """How much experience the years before `now` were too few to give."""
        return self._by(now, self.xp) - self._xp_taken

    def again(self, ahead: int) -> WeakYears:
        return replace(self, ahead=ahead, _xp_taken=0, _levels_taken=0)


def weak_years(context: RuleContext) -> WeakYears | None:
    """None for one whose apprenticeship gives no less than is usual."""
    stage, who = apprenticeship_stage(context), context.character
    if (
        stage is None
        or not stage.years
        or who.year_of_birth is None
        or who.apprenticed_at is None
        or not is_by_seasons(context, stage)
    ):
        return None
    xp = _taken_off(given_once(context, stage))
    levels = [
        line
        for each in context.catalog.creation_stages
        if each.during == stage.id
        for line in _taken_off(given_once(context, each))
    ]
    if not xp and not levels:
        return None
    return WeakYears(
        because=(*xp, *levels)[0].label,
        xp=-sum(each.amount for each in xp),
        levels=-sum(each.amount for each in levels),
        begins=who.year_of_birth + who.apprenticed_at,
        years=stage.years,
    )


def _taken_off(lines: Iterable[Line]) -> list[Line]:
    return [each for each in lines if each.amount < 0]


def waits_for_lesson(season: SeasonYear, plans: Iterable[SeasonPlan]) -> bool:
    """Whether a lesson that gives experience comes later in that season's year."""
    return any(
        each.year == season.year
        and order_of(SeasonYear(each.season, each.year)) > order_of(season)
        and each.activity is not None
        and (each.activity.is_taken or each.activity.name == "lab_help")
        and each.activity.name not in _TEACHES_NO_XP
        for each in plans
    )
