"""The forms for a character's Goals, which whoever plays or runs them writes: one
added, changed or removed."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from typing import Final

from ..catalog import Catalog
from ..commands import AddGoal, EditGoal, RemoveGoal
from ..records import Goal, PlanSubject
from ..rules import has_days
from ..seats import Viewer
from ..store import SagaReads
from .biography import whole_number
from .entry_choices import Asking, asks_through
from .forms import Act, Answer, Asked, FormRequest, Question
from .season_questions import learnable, subject_key, subjects_listed, which_subject
from .sheet import Entry, SectionView
from .study_path import StudyPathForm, why_no_path
from .subject import Subject, subject

_NO_SUBJECT: Final = Entry(key="none", cells=("(none)",))


def _whoever_writes(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Subject | None:
    return subject(saga, viewer, character_id, catalog, play_state=None)


def _held(found: Subject, goal_id: str) -> Goal | None:
    return next((each for each in found.character.goals if each.id == goal_id), None)


def _asks(found: Subject, was: Goal | None) -> Callable[[Asking], Goal | None]:
    """What asks for a Goal, starting from how it `was`, and gives the one the
    answers make; None while they make none."""
    began = (was.subject,) if was and was.subject else ()
    subjects: dict[str, PlanSubject] = learnable(found.context, began)
    listed = subjects_listed(found.context, subjects)
    listing = replace(listed, entries=(_NO_SUBJECT, *listed.entries))
    you = "you" if found.standing == "player" else "their player"

    def asks(asking: Asking) -> Goal | None:
        words = asking.words(
            "words", "Goal", was.words if was else "", "Say what the Goal is."
        )
        shared = asking.yes(
            "shared",
            "Share with the troupe",
            f"Unticked: only {you} and the storyguide read it.",
            now=was is not None and was.shared,
        )
        picked = asking.picked(
            Question(
                key="subject",
                label="Art or Ability",
                kind="pick",
                now=subject_key(began[0]) if began else _NO_SUBJECT.key,
                listing=listing,
                opens="Choose the Art or Ability",
            )
        )
        what = which_subject(asking, "subject", subjects.get(picked))
        score = whole_number(
            asking,
            "target_score",
            "Score to reach",
            was.target_score if was else None,
            note="Give both an Art or Ability and a score, or neither.",
        )
        year = whole_number(
            asking,
            "target_year",
            "By the end of",
            was.target_year if was else None,
            called="The year",
        )
        if asking.problem or asking.unmade:
            return None
        try:
            return Goal(
                id=was.id if was else "new",
                words=" ".join(words.split()),
                shared=shared,
                subject=what,
                target_score=score,
                target_year=year,
            )
        except ValueError as wrong:
            asking.wrong(str(wrong))
            return None

    return asks


@dataclass(frozen=True, slots=True, kw_only=True)
class GoalForm:
    character_id: str
    #: The one to change; empty for a new one.
    goal_id: str = ""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _whoever_writes(saga, viewer, self.character_id, catalog)
        was = _held(found, self.goal_id) if found else None
        if found is None or (self.goal_id and was is None):
            return None
        asks_for = _asks(found, was)
        saves = partial(EditGoal, goal_id=was.id) if was else AddGoal

        def build(answers: Mapping[str, Answer]) -> AddGoal | EditGoal:
            asking = Asking(found.context, answers)
            if (made := asks_for(asking)) is None:
                raise ValueError(asking.problem or "Say what the Goal is.")
            return saves(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                words=made.words,
                shared=made.shared,
                subject=made.subject,
                target_score=made.target_score,
                target_year=made.target_year,
            )

        return FormRequest(
            title="Edit Goal" if was else "Add Goal",
            asks=asks_through(found.context, asks_for),
            build=build,
            confirm="Save",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveGoalForm:
    character_id: str
    goal_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _whoever_writes(saga, viewer, self.character_id, catalog)
        gone = _held(found, self.goal_id) if found else None
        if found is None or gone is None:
            return None
        return FormRequest(
            title="Are you sure?",
            asks=lambda _: Asked(
                questions=(),
                says=f'Remove the Goal "{gone.words}"? Seasons planned stay planned.',
            ),
            build=lambda _: RemoveGoal(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                goal_id=gone.id,
            ),
            confirm="Remove",
        )


def with_goal_acts(found: Subject, listed: SectionView) -> SectionView:
    """Their Goals with what may be done with each, for whoever plays or runs
    them."""
    if found.standing == "anyone":
        return listed
    id, plans = found.character.id, has_days(found.character)

    def acts(goal_id: str) -> tuple[Act, ...]:
        edit = GoalForm(character_id=id, goal_id=goal_id)
        remove = RemoveGoalForm(character_id=id, goal_id=goal_id)
        does = (
            Act(label="Edit", form=edit),
            Act(label="Remove", form=remove, intent="take_off"),
        )
        goal = _held(found, goal_id)
        if goal is None or not plans:
            return does
        path = StudyPathForm(character_id=id, goal_id=goal_id)
        why_not = why_no_path(found.context, goal)
        return (*does, Act(label="Plan", form=path, why_not=why_not))

    return replace(
        listed,
        entries=tuple(replace(e, acts=acts(e.key)) for e in listed.entries),
        acts=(Act(label="Add Goal", form=GoalForm(character_id=id)),),
        entry_acts=("Edit", "Remove", *(["Plan"] if plans else [])),
    )
