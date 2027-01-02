"""Study Path: a run of seasons that would take a character to one of their Goals,
each at the best there is to learn from, for whoever plays or runs them to change
and then save as plans.

Pattern: Builder. The answers so far settle each season in turn, and what each is
spent at settles what there is for those after it. Nothing of it is saved but the
plans and requests it comes to.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear, next_season, order_of, season_of
from ..catalog import Ability, Catalog
from ..commands import PlanPath
from ..commands.foresight import ToCome, seasons_ahead
from ..records import (
    LAST_YEAR,
    MOST_SEASONS_IN_RUN,
    MOST_YEARS_AHEAD,
    Character,
    Goal,
    PlanSubject,
)
from ..rules import (
    RuleContext,
    goal_met,
    is_incapacitated,
    subject_label,
    subject_score,
    subject_xp,
    xp_for_score,
)
from ..rules.abilities import ABILITY_STEP
from ..rules.scores import ART_STEP
from ..seats import Viewer
from ..store import SagaReads
from .forms import Answer, Asked, Choice, FormRequest, Question
from .plan_season import planner
from .reveals import told_by_lessons
from .sheet import Entry, SectionView
from .study_sources import InSeason, Learner, Source, read_learner, sources_in

_COLUMNS: Final = ("Season", "Source", "Of", "Gain", "Score after", "")
_FIGURES: Final = ("Gain", "Score after")
_NO_AIM: Final = "Plan needs a Goal with an Art or Ability and a score."
_COUNTED: Final = ("No", "One", "Two", "Three", "Four", "Five", "Six")


def why_no_path(context: RuleContext, goal: Goal) -> str:
    """Why there is nothing to plan toward that Goal; empty if there is."""
    if goal.subject is None or goal.target_score is None:
        return _NO_AIM
    id = goal.subject.ability_id
    if id is not None and not isinstance(context.catalog.get(id), Ability):
        return "No book in this saga has the Ability this Goal is for."
    if goal_met(context, goal):
        return "This Goal is met already."
    now = season_of(context.saga.date)
    if goal.target_year is not None and goal.target_year < now.year:
        return f"The year this Goal is for, {goal.target_year}, is over."
    return ""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Step:
    """A season to plan: what there is for it, and what it is to be."""

    season: SeasonYear
    offered: tuple[Source, ...]
    picked: Source
    #: They, once it is over.
    after: RuleContext

    @property
    def key(self) -> str:
        return f"source {self.season.year} {self.season.season}"


@dataclass(frozen=True, slots=True, kw_only=True)
class _Path:
    """All that Study Path starts from, read in one snapshot."""

    learner: Learner
    subject: PlanSubject
    target: int
    #: None for as soon as may be.
    by_year: int | None
    #: What they have planned already, or wait to be taught.
    coming: tuple[ToCome, ...]

    def steps(
        self, given: Mapping[str, Answer]
    ) -> tuple[tuple[_Step, ...], RuleContext]:
        """Each season to plan, and they once the last is over, until they come so
        far or the time is up. One nothing can be learned in is passed over."""
        context = self.learner.found.context
        planned = {each.season: each for each in self.coming}
        now = season_of(context.saga.date)
        last = min(now.year + MOST_YEARS_AHEAD, LAST_YEAR, self.by_year or LAST_YEAR)
        steps, season = list[_Step](), now
        while (
            season.year <= last
            and len(steps) < MOST_SEASONS_IN_RUN
            and subject_score(context, self.subject) < self.target
        ):
            if there := planned.get(season):
                context = _as(context, there.after(context.character))
            elif (season != now or not is_incapacitated(context.character)) and (
                step := self._step(season, context, steps, given)
            ):
                steps.append(step)
                context = step.after
            season = next_season(season)
        return tuple(steps), context

    def _step(
        self,
        season: SeasonYear,
        context: RuleContext,
        before: list[_Step],
        given: Mapping[str, Answer],
    ) -> _Step | None:
        later = (e for e in self.coming if order_of(e.season) > order_of(season))
        offered = sources_in(
            InSeason(
                learner=self.learner,
                season=season,
                context=context,
                before=tuple(each.picked for each in before),
                kept=tuple(vis for each in later for vis in each.activity.vis),
            )
        )
        if not offered:
            return None
        step = _Step(season=season, offered=offered, picked=offered[0], after=context)
        asked = given.get(step.key)
        picked = next((each for each in offered if each.key == asked), offered[0])
        after = _as(context, picked.coming.after(context.character))
        return replace(step, picked=picked, after=after)

    def asked(self, given: Mapping[str, Answer]) -> Asked:
        steps, then = self.steps(given)
        aim, missed = self._aim(steps, then)
        told = told_by_lessons(each.picked.exposes for each in steps)
        return Asked(
            questions=tuple(self._question(each) for each in steps),
            tables=(self._table(steps, (aim, *missed)),),
            problem="" if steps else self._nothing(then),
            advice="\n".join((*told, *self._picks(steps))),
            confirm="Save and Reveal"
            if any(each.picked.exposes.now for each in steps)
            else "",
        )

    def _score(self, who: RuleContext) -> str:
        return (
            f"{subject_score(who, self.subject)} ({subject_xp(who, self.subject)} xp)"
        )

    def _aim(
        self, steps: tuple[_Step, ...], then: RuleContext
    ) -> tuple[str, tuple[str, ...]]:
        """What the path is for, and that it doesn't get there if it doesn't."""
        context = self.learner.found.context
        step = ART_STEP if self.subject.art else ABILITY_STEP
        needed = xp_for_score(self.target, step)
        by = f" by the end of {self.by_year}" if self.by_year else ""
        aim = (
            f"{subject_label(context, self.subject)}, from {self._score(context)} to "
            f"{self.target} ({needed} xp){by}."
        )
        reached = subject_score(then, self.subject) >= self.target
        if reached or not (steps or self.coming):
            return aim, ()
        these = "this season reaches"
        if not steps:
            these = "the seasons planned already reach"
        elif len(steps) > 1:
            these = f"these {len(steps)} seasons reach"
        by_then = " by then" if self.by_year else ""
        return aim, (f"✘ Not reachable{by_then}: {these} {self._score(then)}.",)

    def _nothing(self, then: RuleContext) -> str:
        """Why there is no season to plan, where what is planned takes them so far."""
        if subject_score(then, self.subject) >= self.target:
            return "The seasons planned already reach this Goal."
        about = subject_label(self.learner.found.context, self.subject)
        return f"There is nothing to learn {about} from in a season that is free."

    def _question(self, step: _Step) -> Question:
        return Question(
            key=step.key,
            label="Source",
            kind="pick",
            now=step.picked.key,
            choices=tuple(
                Choice(value=each.key, label=f"{each.label} (+{each.xp} xp)")
                for each in step.offered
            ),
            opens=f"Change {step.season}",
            note="The seasons after it are worked out again.",
        )

    def _table(self, steps: tuple[_Step, ...], advice: tuple[str, ...]) -> SectionView:
        sent = sum(each.picked.is_asked for each in steps)
        notes = (
            "Changing a season reworks the ones after it. Seasons already planned stay."
        )
        if sent:
            many = _COUNTED[sent] if sent < len(_COUNTED) else str(sent)
            requests = "request is" if sent == 1 else "requests are"
            notes += f" {many} teaching {requests} sent on saving."
        return SectionView(
            key="seasons_to_plan",
            title=f"Seasons to Plan ({len(steps)})",
            columns=_COLUMNS,
            numeric_columns=_FIGURES,
            entries=tuple(
                Entry(
                    key=each.key,
                    cells=(
                        str(each.season),
                        f"{'☞ ' * each.picked.is_asked}{each.picked.label}",
                        each.picked.of,
                        f"+{each.picked.xp} xp",
                        self._score(each.after),
                    ),
                )
                for each in steps
            ),
            empty="None.",
            advice=advice,
            notes=(notes,) if steps else (),
            chosen_by="Change",
        )

    def _picks(self, steps: tuple[_Step, ...]) -> tuple[str, ...]:
        """Which other Arts are picked beside theirs where nobody chose them."""
        arts = {
            each.picked.coming.activity.secondary_insight_arts
            for each in steps
            if each.picked.picks_arts
        }
        return tuple(
            f"☞ {' and '.join(each.capitalize() for each in picks)} gain from it too. "
            "Edit a season once it is saved to pick others."
            for picks in sorted(arts)
        )

    def command(self, given: Mapping[str, Answer]) -> PlanPath:
        found = self.learner.found
        return PlanPath(
            actor=found.actor,
            character_id=found.character.id,
            parts=tuple(each.picked.command for each in self.steps(given)[0]),
        )


def _as(context: RuleContext, who: Character) -> RuleContext:
    return replace(context, character=who)


@dataclass(frozen=True, slots=True, kw_only=True)
class StudyPathForm:
    character_id: str
    goal_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            read = planner(saga, viewer, self.character_id, catalog)
            if read is None:
                return None
            found, plans = read
            goals = (g for g in found.character.goals if g.id == self.goal_id)
            goal = next(goals, None)
            if goal is None or why_no_path(found.context, goal):
                return None
            assert goal.subject is not None
            assert goal.target_score is not None
            ahead = seasons_ahead(saga, viewer, found.context)
            coming = ahead.toward(goal.subject)
            plans += tuple(each.plan for each in coming if each.is_asked_for)
            path = _Path(
                learner=read_learner(saga, viewer, catalog, found, plans, goal.subject),
                subject=goal.subject,
                target=goal.target_score,
                by_year=goal.target_year,
                coming=coming,
            )
        return FormRequest(
            title="Study Path",
            asks=path.asked,
            build=path.command,
            confirm="Save Plans",
            repicks=True,
        )
