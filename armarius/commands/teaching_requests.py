"""Asking somebody to teach a character, and answering, as Commands.

A request is read by whoever runs or plays its student, and by whoever does its
teacher and may know of the student. Its Diary lines are about the student alone
and never name the teacher, whom some who read them may not know of.

Pattern: Command, one for each thing done to a request. How one stands is a saved
field and `status_now`, with no class for each state."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import ClassVar, Final, Literal, final

from ..calendarium import SeasonYear, season_of
from ..catalog import Catalog
from ..records import (
    MOST_REQUESTS,
    UNNAMED,
    Activity,
    Character,
    RequestStatus,
    SeasonPlan,
    TeachingRequest,
    ordered,
)
from ..rules import NO_AURA, InLesson, RuleContext, is_dead, season_label
from ..seats import TABLE, Viewer, can_read, seen
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_unread
from .disclosing import Reveal, revealed_by_lesson
from .lessons import lesson_among, lesson_given, lesson_giving
from .season_plans import PlanSeason, plans_of
from .season_work import order_of

#: How a request stands as anyone is shown it: as it is saved, `lapsed` once its
#: season is over and nobody answered, or `closed` while one of the two is dead,
#: deleted or no longer known to the other.
ShownStatus = RequestStatus | Literal["lapsed", "closed"]

#: What is let go first of the requests a character has too many of: what nobody is
#: shown, and last what may yet wait again.
_LET_GO: Final = ordered(
    ShownStatus,
    ("withdrawn", "accepted", "declined", "lapsed", "closed", "waiting"),
)

#: What is said of a teacher who isn't there, or whom those who ask may not know of.
_NO_SUCH_TEACHER: Final = "There is no such teacher for them to ask."


def asked_for(request: TeachingRequest) -> SeasonYear:
    return SeasonYear(request.season, request.year)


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
    if order_of(asked_for(request)) < order_of(now):
        return "lapsed"
    if student is None or teacher is None or is_dead(student) or is_dead(teacher):
        return "closed"
    return "waiting" if may_ask(student, teacher) else "closed"


def may_ask(student: Character, teacher: Character) -> bool:
    """Whether each may know of the other, as one who asks and one who is asked
    have to. Both are whole, as `status_between` has them."""
    return can_read(TABLE, student) and _may_know_of(student, teacher)


def _may_know_of(student: Character, teacher: Character) -> bool:
    """Whether those who ask for `student` can read `teacher`."""
    asks = TABLE if student.owner else Viewer(student.storyguide_id, "storyguide")
    return can_read(asks, teacher)


@dataclass(frozen=True, slots=True, kw_only=True)
class AskForLesson(Command):
    """Ask a teacher to give a character one lesson in one season. It plans
    nothing."""

    #: Nothing, since it changes no record that was there.
    read: RecordsRead = field(init=False, default=RecordsRead({}))
    #: Who is to be taught.
    character_id: str
    teacher_id: str
    season: SeasonYear
    #: What they would do, as on the request.
    activity: Activity

    def apply(self, change: Change) -> str:
        student = _context(change.saga, change.catalog, self.character_id)
        name = _name(student)
        if not can_read(TABLE, student.character):
            raise Refusal(f"The players don't know of {name}, so nobody can be asked.")
        teacher = self._teacher(change, student.character)
        if not self.activity.is_taken:
            raise Refusal("Only a lesson is asked for.")
        self._refuse_impossible(change.saga, student, teacher)
        new = TeachingRequest(
            id="",
            student_id=self.character_id,
            teacher_id=self.teacher_id,
            year=self.season.year,
            season=self.season.season,
            activity=self.activity,
        )
        _make_room(change, name, new)
        change.write.create(new)
        return f"{name} asked for {_said(student, new)}."

    def _teacher(self, change: Change, student: Character) -> RuleContext:
        found = seen(change.viewer, change.saga, self.teacher_id)
        if (
            found is None
            or not isinstance(found.record, Character)
            or found.record.id == student.id
            or not _may_know_of(student, found.record)
        ):
            raise Refusal(_NO_SUCH_TEACHER)
        return _context(change.saga, change.catalog, self.teacher_id)

    def _refuse_impossible(
        self, saga: SagaReads, student: RuleContext, teacher: RuleContext
    ) -> None:
        """Refuse a lesson the two couldn't have as they now are, were the teacher
        free to give it."""
        plans = plans_of(saga, self.character_id)
        _refuse_planned(student, plans, self.season)
        gives = lesson_giving(teacher, self.activity)
        if gives is None:
            raise Refusal(f"{_name(teacher)} can't teach that.")
        held = plans_of(saga, self.teacher_id).get(self.season)
        given = SeasonPlan(
            id="",
            character_id=self.teacher_id,
            year=self.season.year,
            season=self.season.season,
            activity=gives,
        )
        teaches = InLesson(context=teacher, days_away=held.days_away if held else 0)
        lesson = lesson_among(given, teaches, (), self.character_id)
        PlanSeason(
            actor=self.actor,
            read=self.read,
            character_id=self.character_id,
            season=self.season,
            activity=self.activity,
            teacher_id=self.teacher_id,
        ).would_plan(student, plans.values(), lambda _: replace(student, lesson=lesson))


def _make_room(change: Change, name: str, new: TeachingRequest) -> None:
    """Refuse one that waits already, or one too many. What is over of the
    same is let go, and so are the others past as many again."""
    found = change.saga.teaching_requests(student_id=new.student_id)
    held = [(each.record, status_now(change.saga, each.record)) for each in found]
    waiting = [each for each, stands in held if stands == "waiting"]
    if any(_is_same(each, new) for each in waiting):
        raise Refusal(f"{name} has already asked for that, and waits for an answer.")
    if len(waiting) >= MOST_REQUESTS:
        raise Refusal(f"{name} already has {MOST_REQUESTS} requests waiting.")
    over = [(each, stands) for each, stands in held if stands != "waiting"]
    others = [(each, stands) for each, stands in over if not _is_same(each, new)]
    others.sort(key=lambda each: _LET_GO.index(each[1]))
    for each in over:
        if each not in others[-MOST_REQUESTS:]:
            change.write.delete(TeachingRequest, each[0].id)


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestCommand(Command):
    """What is done to one request that waits, which alone is read.

    Pattern: Template Method, for what each of them refuses in the same order."""

    becomes: ClassVar[RequestStatus]

    read: RecordsRead
    lesson_request_id: str

    @final
    def apply(self, change: Change) -> str:
        refuse_unread(self.lesson_request_id, self.read)
        if len(self.read.versions) > 1:
            raise Refusal("A request's change reads that request and nothing else.")
        request = change.saga.get(TeachingRequest, self.lesson_request_id).record
        if status_now(change.saga, request) != "waiting":
            raise Refusal("That request no longer waits for an answer.")
        student = _context(change.saga, change.catalog, request.student_id)
        words = self.done(change, request, student)
        change.write.put(replace(request, status=self.becomes))
        return words

    @abstractmethod
    def done(
        self, change: Change, request: TeachingRequest, student: RuleContext
    ) -> str:
        """Anything more it does, and the Diary's words, about the student."""


@dataclass(frozen=True, slots=True, kw_only=True)
class WithdrawRequest(RequestCommand):
    """Ask no longer, for the student."""

    becomes: ClassVar[RequestStatus] = "withdrawn"

    def done(
        self, change: Change, request: TeachingRequest, student: RuleContext
    ) -> str:
        return f"{_name(student)} no longer asks for {_said(student, request)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class DeclineRequest(RequestCommand):
    """Say no, for the teacher."""

    becomes: ClassVar[RequestStatus] = "declined"

    def done(
        self, change: Change, request: TeachingRequest, student: RuleContext
    ) -> str:
        return f"{_name(student)} was declined {_said(student, request)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class AcceptRequest(RequestCommand):
    """Say yes, for the teacher: the lesson is planned for both, or the student
    joins it if the teacher is to give it already. Of the student it plans only
    what the request names, whoever plays them, and only while it waits."""

    becomes: ClassVar[RequestStatus] = "accepted"

    def done(
        self, change: Change, request: TeachingRequest, student: RuleContext
    ) -> str:
        assert request.teacher_id is not None
        season, saga = asked_for(request), change.saga
        _refuse_planned(student, plans_of(saga, request.student_id), season)
        _, teaches = _lesson(saga, change.catalog, request)
        return PlanSeason(
            actor=self.actor,
            read=RecordsRead(saga.versions([request.student_id, request.teacher_id])),
            character_id=request.student_id,
            season=season,
            activity=request.activity,
            teacher_id=request.teacher_id,
            teaches=teaches.activity if teaches else None,
            let_in=True,
        ).apply(change)


def revealed_by_accepting(
    saga: SagaReads, catalog: Catalog, request: TeachingRequest
) -> tuple[Reveal, ...]:
    """Whom accepting it would reveal to whom; nobody if it can't be accepted.
    Whoever shows any of it leaves out who its reader may not know of."""
    if status_now(saga, request) != "waiting":
        return ()
    try:
        joins, teaches = _lesson(saga, catalog, request)
    except Refusal:
        return ()
    return revealed_by_lesson(saga, joins, teaches)


def _lesson(
    saga: SagaReads, catalog: Catalog, request: TeachingRequest
) -> tuple[SeasonPlan, SeasonPlan | None]:
    """The student's plan for what `request` asks, and the teacher's to give it,
    which is None if they are to give it already. Refusal if they can't."""
    joins = SeasonPlan(
        id="",
        character_id=request.student_id,
        year=request.year,
        season=request.season,
        activity=request.activity,
        teacher_id=request.teacher_id,
    )
    if request.teacher_id is None or lesson_given(saga, joins):
        return joins, None
    teacher = _context(saga, catalog, request.teacher_id)
    gives = lesson_giving(teacher, request.activity)
    if gives is None:
        raise Refusal(f"{_name(teacher)} can't teach that.")
    by = request.teacher_id
    return joins, replace(joins, character_id=by, activity=gives, teacher_id=None)


def _context(saga: SagaReads, catalog: Catalog, character_id: str) -> RuleContext:
    return RuleContext(
        saga=saga.info(),
        character=saga.get(Character, character_id).record,
        aura=NO_AURA,
        catalog=catalog,
    )


def _name(context: RuleContext) -> str:
    return context.character.name or UNNAMED


def _refuse_planned(
    student: RuleContext, plans: Mapping[SeasonYear, SeasonPlan], season: SeasonYear
) -> None:
    if (held := plans.get(season)) and held.activity:
        raise Refusal(f"{_name(student)} already has a plan for {season}.")


def _is_same(one: TeachingRequest, other: TeachingRequest) -> bool:
    """Whether the student they share asks the same teacher for the same subject in
    the same season."""
    return (
        one.teacher_id == other.teacher_id
        and asked_for(one) == asked_for(other)
        and one.activity.subjects[0].key == other.activity.subjects[0].key
    )


def _said(student: RuleContext, request: TeachingRequest) -> str:
    return f"{season_label(student, request.activity)} in {asked_for(request)}"
