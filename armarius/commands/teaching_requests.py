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
    AbilityKey,
    Activity,
    Character,
    RequestStatus,
    SeasonPlan,
    TeachingRequest,
    ordered,
)
from ..rules import NO_AURA, InLesson, Lesson, RuleContext, is_dead, season_label
from ..seats import TABLE, Viewer, can_read, seen
from ..store import SagaReads
from .command import Change, Command, Desk, RecordsRead, Refusal, refuse_unread
from .disclosing import Reveal, revealed_by_lesson
from .lessons import lesson_among, lesson_given, lesson_of, lessons_giving
from .season_plans import PlanSeason, home_place, plans_of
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
_TELLS_MORE: Final = (
    "Accepting would tell a player of someone hidden whom you weren't told of."
    " Look at the request again."
)


def asked_for(request: TeachingRequest) -> SeasonYear:
    return SeasonYear(request.season, request.year)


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
        new = TeachingRequest(
            id="",
            student_id=self.character_id,
            teacher_id=self.teacher_id,
            year=self.season.year,
            season=self.season.season,
            activity=self.activity,
        )
        _given_by(change.saga, student, teacher, new)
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


def _given_by(
    saga: SagaReads, student: RuleContext, teacher: RuleContext, asks: TeachingRequest
) -> Activity:
    """What the teacher would do to give the lesson `asks` is for, were they free
    to: the first thing the two could do as they now are. Refusal if there is none,
    for what stops the first."""
    season, who = asked_for(asks), teacher.character.id
    plans = plans_of(saga, asks.student_id)
    _refuse_planned(student, plans, season)
    held = plans_of(saga, who).get(season)
    teaches = InLesson(context=teacher, days_away=held.days_away if held else 0)
    stops: Refusal | None = None
    for gives in lessons_giving(teacher, asks.activity):
        given = SeasonPlan(
            id="",
            character_id=who,
            year=asks.year,
            season=asks.season,
            activity=gives,
        )
        lesson = lesson_among(given, teaches, (), asks.student_id)
        why = _why_not(asks, student, plans, lesson)
        if why is None:
            return gives
        stops = stops or why
    raise stops or Refusal(f"{_name(teacher)} can't teach that.")


def _why_not(
    asks: TeachingRequest,
    student: RuleContext,
    plans: Mapping[SeasonYear, SeasonPlan],
    lesson: Lesson | None,
) -> Refusal | None:
    """What keeps the student from `lesson`, as what `asks` is for."""
    joining = PlanSeason(
        actor=Desk(),
        read=RecordsRead({}),
        character_id=asks.student_id,
        season=asked_for(asks),
        activity=asks.activity,
        teacher_id=asks.teacher_id,
    )
    return joining.why_not(
        student, plans.values(), lambda _: replace(student, lesson=lesson)
    )


def _make_room(change: Change, name: str, new: TeachingRequest) -> None:
    """Refuse one that waits already, or one too many. What is over of the
    same is let go, and so are the others past as many again."""
    found = change.saga.teaching_requests(student_id=new.student_id)
    held = [(each.record, status_now(change.saga, each.record)) for each in found]
    waiting = [each for each, stands in held if stands == "waiting"]
    same = lesson_asked_for(new)
    if any(lesson_asked_for(each) == same for each in waiting):
        raise Refusal(f"{name} has already asked for that, and waits for an answer.")
    if len(waiting) >= MOST_REQUESTS:
        raise Refusal(f"{name} already has {MOST_REQUESTS} requests waiting.")
    over = [(each, stands) for each, stands in held if stands != "waiting"]
    others = [(each, stands) for each, stands in over if lesson_asked_for(each) != same]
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

    #: The hidden character and the Player who would know of them, by their ids, of
    #: each name that whoever accepts was told it tells.
    agreed: frozenset[tuple[str, str]] = frozenset()

    def done(
        self, change: Change, request: TeachingRequest, student: RuleContext
    ) -> str:
        assert request.teacher_id is not None
        season, saga = asked_for(request), change.saga
        _refuse_planned(student, plans_of(saga, request.student_id), season)
        _, teaches = _lesson(saga, change.catalog, request, student, change.viewer)
        told = revealed_by_accepting(saga, change.catalog, request, change.viewer)
        if not {each.told_to for each in told} <= self.agreed:
            raise Refusal(_TELLS_MORE)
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
    saga: SagaReads, catalog: Catalog, request: TeachingRequest, viewer: Viewer
) -> tuple[Reveal, ...]:
    """Whom accepting it would reveal to whom, of those `viewer` may know of; nobody
    if it can't be accepted."""
    if status_now(saga, request) != "waiting":
        return ()
    student = _context(saga, catalog, request.student_id)
    plans, season = plans_of(saga, request.student_id), asked_for(request)
    try:
        _refuse_planned(student, plans, season)
        joins, teaches = _lesson(saga, catalog, request, student, viewer)
    except Refusal:
        return ()
    given = teaches or lesson_given(saga, joins)
    assert given is not None
    if _why_not(request, student, plans, lesson_of(saga, student, given)):
        return ()
    held = plans_of(saga, given.character_id).get(season)
    if teaches and held and held.activity:
        return ()
    return tuple(
        each
        for each in revealed_by_lesson(saga, joins, teaches)
        if can_read(viewer, each.hidden) and can_read(viewer, each.shared_with)
    )


def _lesson(
    saga: SagaReads,
    catalog: Catalog,
    request: TeachingRequest,
    student: RuleContext,
    viewer: Viewer,
) -> tuple[SeasonPlan, SeasonPlan | None]:
    """The student's plan for what `request` asks, and the teacher's to give it
    where `viewer` would have it, which is None if they are to give it already.
    Refusal if they can't."""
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
    by = request.teacher_id
    teacher = _context(saga, catalog, by)
    gives = _given_by(saga, student, teacher, request)
    place_id = home_place(viewer, saga, teacher.character)
    given = replace(joins, character_id=by, activity=gives, place_id=place_id)
    return joins, replace(given, teacher_id=None)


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


def _said(student: RuleContext, request: TeachingRequest) -> str:
    return f"{season_label(student, request.activity)} in {asked_for(request)}"
