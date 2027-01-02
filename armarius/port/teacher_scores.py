"""Lowering a finished parens's scores for a year they taught their apprentice before
play.

Pattern: Builder, as every form is.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ..calendarium import SeasonYear
from ..catalog import Catalog, Spell
from ..commands import Command, LowerTeacherScores
from ..commands.creation_seasons import score_today, why_not_lowered
from ..records import ARTS, Activity, PlanSubject, ScoreThen
from ..rules import RuleContext, subject_label
from ..seats import Viewer
from ..store import SagaReads
from .creation import called
from .entry_choices import Asking
from .forms import Act, Answer, Asked, FormRequest
from .plan_season import answered
from .subject import Subject, run_by

_COMMUNICATION = "communication"


@dataclass(frozen=True, slots=True, kw_only=True)
class LoweredBy:
    """A parens whose scores may be lowered by whoever plans the apprentice."""

    id: str
    name: str

    def act(self, context: RuleContext, lesson: Activity, year: int) -> Act:
        """What lowers the scores that the `lesson` turns on."""
        return Act(
            label=f"{self.name}'s scores in {year}…",
            form=TeacherScoresForm(
                character_id=self.id, year=year, uses=_used_in(context, lesson)
            ),
        )


def lowered_by(
    saga: SagaReads,
    viewer: Viewer,
    found: Subject,
    season: SeasonYear,
    catalog: Catalog,
) -> LoweredBy | None:
    """The parens of the character `found`, if `viewer` runs them and their scores may
    be lowered for a lesson in that season."""
    parens_id = found.character.parens_id
    with saga.snapshot():
        parens = run_by(saga, viewer, parens_id, catalog) if parens_id else None
        if parens is None or why_not_lowered(saga, parens.context, season):
            return None
    return LoweredBy(id=parens.character.id, name=called(parens.seen))


def _used_in(context: RuleContext, lesson: Activity) -> tuple[PlanSubject | None, ...]:
    """The scores of a teacher that the lesson turns on, where None is their
    Communication."""
    if lesson.name == "opening_the_arts":
        return tuple(PlanSubject(art=art) for art in ARTS)
    catalog = context.catalog
    if lesson.spells:
        spells = [catalog.get(each.id) for each in lesson.spells]
        arts = {
            art
            for each in spells
            if isinstance(each, Spell)
            for art in (each.technique, each.form, *each.requisites)
        }
        theory = dict.fromkeys(
            PlanSubject(ability_id=each.lab_ability)
            for each in catalog.creation_stages
            if each.lab_ability
        )
        return (*(PlanSubject(art=each) for each in ARTS if each in arts), *theory)
    teaching = catalog.teaching()
    if lesson.name != "taught" or teaching is None:
        return lesson.subjects
    both = (*lesson.subjects, PlanSubject(ability_id=teaching.id))
    return (*dict.fromkeys(both), None)


@dataclass(frozen=True, slots=True, kw_only=True)
class TeacherScoresForm:
    """How low the scores that a lesson turned on were that year."""

    character_id: str
    year: int
    uses: tuple[PlanSubject | None, ...]

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = run_by(saga, viewer, self.character_id, catalog)
            first = SeasonYear("Spring", self.year)
            if found is None or why_not_lowered(saga, found.context, first):
                return None
        name, context = called(found.seen), found.context
        then = {
            each.subject: each.score
            for had in found.character.scores_then
            if had.year == self.year
            for each in had.scores
        }

        def asks(given: Mapping[str, Answer]) -> tuple[Asked, Command | None]:
            asking, scores = Asking(context, given), list[ScoreThen]()
            asking.says.append(
                f"{name} is finished, so these start from today's scores. "
                "Lower what they had not yet learned."
            )
            for each in self.uses:
                today = score_today(context, each)
                key = str(each.key) if each else _COMMUNICATION
                label = subject_label(context, each) if each else "Communication"
                now = min(then.get(each, today), today)
                try:
                    score = asking.number(key, label, now)
                    scores.append(ScoreThen(subject=each, score=score))
                except ValueError as error:
                    asking.wrong(f"{label}: {error}")
            command = LowerTeacherScores(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                year=self.year,
                scores=tuple(scores),
            )
            if not asking.problem:
                try:
                    command.changed(context)
                except ValueError as error:
                    asking.wrong(str(error))
            return asking.asked(), command

        return FormRequest(
            title=f"{name} as a teacher in {self.year}",
            asks=lambda given: asks(given)[0],
            build=lambda given: answered(asks(given)[1]),
            confirm="Save",
        )
