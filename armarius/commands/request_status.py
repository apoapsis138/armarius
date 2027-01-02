"""How a request for a lesson stands, and who may make one of whom."""

from __future__ import annotations

from typing import Literal

from ..calendarium import SeasonYear, order_of, season_of
from ..records import (
    AbilityKey,
    Character,
    RequestStatus,
    SeasonPlan,
    TeachingRequest,
)
from ..rules import is_dead
from ..seats import TABLE, Viewer, can_read
from ..store import SagaReads

#: How a request stands as anyone is shown it: as it is saved, `lapsed` once its
#: season is over and nobody answered, or `closed` while one of the two is dead,
#: deleted or no longer known to the other.
ShownStatus = RequestStatus | Literal["lapsed", "closed"]


def asked_for(request: TeachingRequest) -> SeasonYear:
    return SeasonYear(request.season, request.year)


def as_joined(request: TeachingRequest, days_away: int = 0) -> SeasonPlan:
    """The student's plan for what `request` asks, wherever it is."""
    return SeasonPlan(
        id="",
        character_id=request.student_id,
        year=request.year,
        season=request.season,
        activity=request.activity,
        teacher_id=request.teacher_id,
        days_away=days_away,
    )


def lesson_asked_for(
    request: TeachingRequest,
) -> tuple[str | None, SeasonYear, AbilityKey | str]:
    """Of whom, when and in what: one student's requests are the same if these are,
    whether they are to be taught or trained."""
    subject = request.activity.subjects[0]
    return request.teacher_id, asked_for(request), subject.key


def status_now(saga: SagaReads, request: TeachingRequest) -> ShownStatus:
    """How it stands. Nothing is saved when it lapses or closes, so it waits again
    once what ended it is undone, and a teacher's death looks the same as their
    being hidden."""
    if request.status != "waiting":
        return request.status
    asks, asked = (
        saga.get(Character, each).record if each else None
        for each in (request.student_id, request.teacher_id)
    )
    return status_between(request, season_of(saga.info().date), asks, asked)


def status_between(
    request: TeachingRequest,
    now: SeasonYear,
    student: Character | None,
    teacher: Character | None,
) -> ShownStatus:
    """As `status_now`, where the two characters have been read already, whole: a
    viewer's copy may leave out whether the players know of one."""
    if request.status != "waiting":
        return request.status
    if student is None or teacher is None or is_dead(student) or is_dead(teacher):
        return "closed"
    if not may_ask(student, teacher):
        return "closed"
    return "lapsed" if order_of(asked_for(request)) < order_of(now) else "waiting"


def may_ask(student: Character, teacher: Character) -> bool:
    """Whether each may know of the other, as one who asks and one who is asked
    have to. Both are whole, as `status_between` has them."""
    return can_read(TABLE, student) and may_know_of(student, teacher)


def may_know_of(student: Character, teacher: Character) -> bool:
    """Whether those who ask for `student` can read `teacher`."""
    asks = TABLE if student.owner else Viewer(student.storyguide_id, "storyguide")
    return can_read(asks, teacher)
