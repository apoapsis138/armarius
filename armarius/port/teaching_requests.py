"""Requests to be taught: those a character has made, as their sheet lists them, and
what answers or withdraws one.

Each is answered at once, with nothing to ask, unless accepting it would have a
player know a hidden character by name.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final, Literal

from ..calendarium import SeasonYear, next_season, season_of
from ..catalog import Catalog
from ..commands import (
    AcceptRequest,
    AskForLesson,
    DeclineRequest,
    RecordsRead,
    ShownStatus,
    WithdrawRequest,
    agreed_names,
    asked_for,
    revealed_by_accepting,
    status_now,
)
from ..commands.season_work import order_of
from ..records import Activity, Character, TeachingRequest
from ..rules import RuleContext, subject_label
from ..seats import Viewer, seen
from ..store import SagaReads
from .entry_choices import Asking
from .forms import Act, Answer, Asked, FormRequest, actor_for
from .reveals import reveal_told
from .season_plans import name_of
from .season_questions import with_insight
from .sheet import Entry, SectionView, SeenContext
from .subject import subject

_Answer = Literal["Accept", "Decline", "Withdraw"]
_Command = type[AcceptRequest | DeclineRequest | WithdrawRequest]
_COMMANDS: Final[dict[_Answer, _Command]] = {
    "Accept": AcceptRequest,
    "Decline": DeclineRequest,
    "Withdraw": WithdrawRequest,
}
_ANSWERS: Final[dict[ShownStatus, str]] = {
    "waiting": "Waiting",
    "declined": "✘ Declined",
    "lapsed": "Lapsed",
    "closed": "Closed",
}
WAITING: Final = _ANSWERS["waiting"]
_BLOCKED: Final = "☞ Your own plan blocks it"
_NOBODY: Final = "—"


@dataclass(frozen=True, slots=True, kw_only=True)
class AskForLessonForm:
    """Ask a teacher for one lesson in one season. It asks nothing but which Arts
    they pick beside the one they study, of one who has to."""

    character_id: str
    teacher_id: str
    season: SeasonYear
    #: What the student would do.
    activity: Activity

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            student = subject(saga, viewer, self.character_id, catalog, "In Play")
            teacher = seen(viewer, saga, self.teacher_id)
        if student is None or teacher is None:
            return None
        context = student.context

        def picked(given: Mapping[str, Answer]) -> tuple[Asking, Activity]:
            asking, doing = Asking(context, given), self.activity
            if doing.studies_art:
                doing = with_insight(asking, context, doing, None)
            return asking, doing

        def build(given: Mapping[str, Answer]) -> AskForLesson:
            return AskForLesson(
                actor=student.actor,
                character_id=self.character_id,
                teacher_id=self.teacher_id,
                season=self.season,
                activity=picked(given)[1],
            )

        return FormRequest(
            title="Ask for a Lesson",
            asks=lambda given: picked(given)[0].asked(),
            build=build,
            confirm="Ask",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class LessonRequestForm:
    """One answer to a request, or its asker taking it back."""

    lesson_request_id: str
    answer: _Answer

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            stored = seen(viewer, saga, self.lesson_request_id)
            if stored is None or not isinstance(stored.record, TeachingRequest):
                return None
            reveals = (
                revealed_by_accepting(saga, catalog, stored.record, viewer)
                if self.answer == "Accept"
                else ()
            )
        told = tuple(dict.fromkeys(map(reveal_told, reveals)))
        command = _COMMANDS[self.answer](
            actor=actor_for(viewer),
            read=RecordsRead({stored.record.id: stored.version}),
            lesson_request_id=stored.record.id,
        )
        if isinstance(command, AcceptRequest):
            command = replace(command, agreed=agreed_names(reveals))
        return FormRequest(
            title=f"{self.answer} a Teaching Request",
            asks=lambda _: Asked(questions=(), advice="\n".join(told)),
            build=lambda _: command,
            confirm="Accept and Reveal" if told else self.answer,
        )


def request_act(request: TeachingRequest, answer: _Answer, in_full: str) -> Act:
    form = LessonRequestForm(lesson_request_id=request.id, answer=answer)
    return Act(label=answer, form=form, in_full=in_full)


def to_teach(student: RuleContext, activity: Activity) -> str:
    """What is asked for, which is by Teaching unless it says so."""
    about = subject_label(student, activity.subjects[0])
    return f"{about} (Training)" if activity.name == "trained" else about


@dataclass(frozen=True, slots=True, kw_only=True)
class ShownRequest:
    """One that a character has made, as whoever plays or runs them is shown it."""

    request: TeachingRequest
    season: SeasonYear
    status: ShownStatus
    #: Empty for one they may not know of.
    teacher: str
    subject: str


def requests_made(
    saga: SagaReads, viewer: Viewer, viewed: SeenContext
) -> tuple[ShownRequest, ...]:
    """Those the character waits on, and those that came to nothing until the season
    each was for is over, or for one nobody answered until the next one is. The first
    season comes first. None to anyone who doesn't play or run them."""
    if viewed.standing == "anyone":
        return ()
    now = order_of(season_of(viewed.saga.date))
    with saga.snapshot():
        found = [
            each.record
            for each in saga.teaching_requests(student_id=viewed.character.id)
            if order_of(next_season(asked_for(each.record))) >= now
        ]
        return tuple(
            ShownRequest(
                request=each,
                season=asked_for(each),
                status=status,
                teacher=name_of(saga, viewer, each.teacher_id, Character),
                subject=to_teach(viewed.rules, each.activity),
            )
            for each in found
            if (status := status_now(saga, each)) in ("lapsed", "closed")
            or (status in _ANSWERS and order_of(asked_for(each)) >= now)
        )


def requests_listed(
    made: tuple[ShownRequest, ...], planned: frozenset[SeasonYear]
) -> tuple[SectionView, ...]:
    """Their section of the sheet, where `planned` are the seasons the character has
    a plan for; none if they made no request."""
    if not made:
        return ()

    def row(each: ShownRequest) -> Entry:
        waits = each.status == "waiting"
        answer = _ANSWERS[each.status]
        in_full = f"Withdraw: {each.teacher}, {each.subject}, {each.season}"
        return Entry(
            key=each.request.id,
            cells=(
                str(each.season),
                each.teacher or _NOBODY,
                each.subject,
                _BLOCKED if waits and each.season in planned else answer,
            ),
            acts=(request_act(each.request, "Withdraw", in_full),) if waits else (),
        )

    return (
        SectionView(
            key="teaching_requests",
            title="Your Teaching Requests",
            columns=("Season", "Asked of", "To teach", "Answer"),
            entries=tuple(map(row, made)),
        ),
    )
