"""What an apprenticeship planned season by season has of its master: a season of
each year (DE p. 270), and less of all of them from a weak one (DE p. 152).

That what a weak parens costs is shared out by the year is our reading.
"""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Final

from ..calendarium import SeasonYear, order_of
from ..records import (
    ARTS,
    Activity,
    ArtXp,
    Character,
    CreationSpend,
    PlanGain,
    PlanSubject,
    ScoresThen,
    SeasonPlan,
    TypedTeacher,
)
from .abilities import ability_held
from .apprenticeship import spells_taught
from .breakdown import Line
from .context import FewerLevels, Lesson, RuleContext
from .counted_xp import counted_art_xp
from .experience import apprenticeship_stage
from .stage_years import given_once, is_by_seasons
from .subjects import subject_score

#: What teaches them nothing that a weak parens could take from.
_TEACHES_NO_XP: Final = ("opening_the_arts", "learning_spells_from_teacher")


def is_master(context: RuleContext, doing: Activity, typed: TypedTeacher) -> bool:
    """Whether a typed teacher is the one who trains them: whoever opens their Arts,
    or has the name of their parens. Any is, while nobody has said who that is."""
    parens = context.character.parens_name
    return doing.name == "opening_the_arts" or (
        not parens or typed.name.casefold() == parens.casefold()
    )


def is_from_master(
    plan: SeasonPlan | None, activity: Activity | None, lesson: Lesson | None
) -> bool:
    if activity is None or activity.name == "lab_help":
        return activity is not None
    if plan is not None and plan.gains_kept is not None:
        return True
    return activity.is_taken and lesson is not None and lesson.by_master


def as_lowered(context: RuleContext, then: ScoresThen) -> Character:
    """Whoever is in `context` as they were with no score above those of `then`."""
    who = context.character
    if any(each.subject and each.subject.art for each in then.scores):
        who = _with_arts_apart(context)
    for each in then.scores:
        if each.subject is None:
            who = replace(who, communication=min(who.communication, each.score))
        else:
            who = _no_higher(replace(context, character=who), each.subject, each.score)
    return who


def _with_arts_apart(context: RuleContext) -> Character:
    """They with what each Art's experience counts for saved in it alone, so that
    none shares another's and lowering one leaves the rest as they are."""
    who = context.character
    arts = (ArtXp(art=art, xp=counted_art_xp(context, art)) for art in ARTS)
    ledger = (
        line
        for line in who.creation_ledger
        if not (isinstance(line, CreationSpend) and line.buys == "arts")
    )
    return replace(
        who, arts=tuple(each for each in arts if each.xp), creation_ledger=(*ledger,)
    )


def _no_higher(context: RuleContext, subject: PlanSubject, most: int) -> Character:
    """They with the most experience in it that gives no score above `most`, whatever
    they hold that has it count for more. A score of 0 is of something they had yet
    to learn, and has none."""
    who = context.character

    def having(xp: int) -> Character:
        if subject.art is not None:
            arts = (each for each in who.arts if each.art != subject.art)
            return replace(who, arts=(*arts, ArtXp(art=subject.art, xp=xp)))
        others = (each for each in who.abilities if each.key != subject.key)
        kept = replace(held, xp=xp, granted_xp=0, grants=())
        return replace(who, abilities=(*others, kept))

    def score(xp: int) -> int:
        return subject_score(replace(context, character=having(xp)), subject)

    if subject.art is None:
        assert subject.ability_id is not None
        held = ability_held(who, subject.ability_id, subject.detail)
        had = held.xp
    else:
        had = next((each.xp for each in who.arts if each.art == subject.art), 0)
    if subject_score(context, subject) <= most:
        return who
    if most == 0:
        return having(0)
    return having(max(bisect_right(range(had + 1), most, key=score) - 1, 0))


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
    #: How much of that the seasons of each year that wait for no lesson can give.
    room: Mapping[int, int] = field(default_factory=dict[int, int])
    _left: Counter[int] = field(default_factory=Counter[int])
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
        if not context.fewer_levels:
            return
        if context.lesson:
            had = spells_taught(context, context.lesson, activity)
            self._levels_taken += had.highest - had.most
        else:
            self._levels_taken += context.fewer_levels.levels

    def less(
        self, season: SeasonYear, gains: tuple[PlanGain, ...], *, waits: bool
    ) -> tuple[PlanGain, ...]:
        """What is left of a season's `gains`. One that `waits` for their master's
        lesson later in the year gives only what that and other years couldn't."""
        if not self._has(season):
            return gains
        ahead = max(self.ahead - waits * self.room.get(season.year, 0), 0)
        owed = self._by(season.year + (not waits), self.xp) + ahead
        left: list[PlanGain] = []
        for each in gains:
            takes = min(each.xp, max(min(owed, self.xp) - self._xp_taken, 0))
            self._xp_taken += takes
            if each.xp > takes or not each.xp:
                left.append(replace(each, xp=each.xp - takes))
        if not waits:
            self._left[season.year] += sum(each.xp for each in left)
        return tuple(left)

    def short(self, now: SeasonYear) -> int:
        """How much experience the years begun before `now` were too few to give."""
        ended = now.year + (now.season != "Spring")
        return self._by(ended, self.xp) - self._xp_taken

    def again(self, ahead: int) -> WeakYears:
        """The same years from the first, where they are to give `ahead` before it is
        owed."""
        return replace(
            self,
            ahead=ahead,
            room=self._left,
            _left=Counter[int](),
            _xp_taken=0,
            _levels_taken=0,
        )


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
