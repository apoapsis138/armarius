"""What a lesson asks of whoever plans a season in one: which lesson there is to
join, or who could teach them if it were planned (DE pp. 377-378).

Pattern: Strategy, as `season_questions` has it: one pair of questions for each
side of a lesson."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import cache
from typing import Final

from ..calendarium import SeasonYear
from ..commands import in_their_lesson
from ..commands.season_work import may_go_on_with, when
from ..records import (
    UNNAMED,
    Activity,
    ActivityName,
    Character,
    PlanSubject,
    SeasonPlan,
    is_same_activity,
)
from ..rules import Lesson, as_taken, asks_whose_subject, subject_label
from ..seats import Viewer, known_by_name, seen
from ..store import SagaReads
from .entry_choices import Asking
from .forms import Act
from .lessons import CouldGive, CouldTeach, JoinableLesson, Lessons
from .reveals import Exposed
from .season_questions import (
    KEPT,
    Asks,
    Began,
    Doing,
    Offered,
    Partner,
    Planner,
    Reads,
    days_said,
    subject_key,
    with_insight,
)
from .sheet import Entry, SectionView
from .teaching_questions import TEACHING_OFFERED, asked_whose_subject
from .teaching_requests import WAITING, AskForLessonForm

#: The value of whatever there is to learn.
_ANY: Final = "any"
#: The question that either table answers.
_LESSON: Final = "lesson"
_JOIN_COLUMNS: Final = ("Teacher", "Subject", "Would gain", "Places left", "Where")
#: The last is for how a request stands, or the button that plans or asks.
_TEACHER_COLUMNS: Final = ("Teacher", "Subject", "Would gain", "Their season", "")
_NUMBERS: Final = ("Would gain", "Places left")


@dataclass(frozen=True, slots=True, kw_only=True)
class _Row:
    """One thing either table lists, and what picking it comes to."""

    subject: PlanSubject
    entry: Entry
    #: None for what can't be picked.
    picked: Callable[[Asking], Doing] | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Kept:
    """The lessons they are in by the plans being changed."""

    plans: Mapping[SeasonYear, SeasonPlan]
    lessons: Mapping[SeasonYear, Lesson | None]
    #: Whoever teaches them, to one who may not read that or where it is; empty for
    #: one who may.
    hidden: str

    def is_in(self, lesson: Lesson, teacher_id: str) -> bool:
        """Whether they are in that one already."""
        plan = self.plans.get(lesson.season)
        return (
            plan is not None
            and plan.teacher_id == teacher_id
            and self.lessons[lesson.season] is not None
            and is_same_activity(plan.activity, as_taken(lesson.activity))
        )


def _kept(saga: SagaReads, planner: Planner, began: Began) -> _Kept:
    viewer = planner.viewer
    plans = {when(each): each for each in began.changes}
    hidden = ""
    if began.keeps and began.teacher_id:
        who = seen(viewer, saga, began.teacher_id)
        named = who.record if who and isinstance(who.record, Character) else None
        # Each season of a run is where its teacher is then.
        places = {each.place_id for each in began.changes if each.place_id}
        if named is None or any(seen(viewer, saga, each) is None for each in places):
            hidden = (
                named.name or UNNAMED
                if named
                else known_by_name(viewer, saga, began.teacher_id)
            ) or "The one they have already"
    return _Kept(
        plans=plans,
        lessons={
            season: in_their_lesson(saga, planner.found.context, plan).lesson
            for season, plan in plans.items()
        },
        hidden=hidden,
    )


@dataclass(frozen=True, slots=True)
class _Rows:
    """Both tables of one kind of lesson, for any season."""

    planner: Planner
    lessons: Lessons
    began: Began
    kept: _Kept
    name: ActivityName
    #: The teachers whose lessons may be planned until done.
    lasting: frozenset[str]

    def listed(self, season: SeasonYear) -> tuple[tuple[_Row, ...], tuple[_Row, ...]]:
        """What they can join that season, and what they could be taught."""
        joins = tuple(
            self._to_join(each)
            for each in self.lessons.joinable(season)
            if each.activity.name == self.name
        )
        if self.kept.hidden and self.began.activity:
            joins = (self._to_keep(self.began.activity), *joins)
        could = tuple(
            self._to_plan(each, gives, season)
            for each in self.lessons.could_teach(season)
            for gives in each.lessons
            if as_taken(gives.gives).name == self.name
        )
        return joins, could

    def starts(self, joins: tuple[_Row, ...], could: tuple[_Row, ...]) -> str:
        """The key of the row to start from: the lesson they are in, or for the
        same again that of the same teacher, in the same subject."""
        was, teacher_id = self.began.activity, self.began.teacher_id
        if self.kept.hidden:
            return KEPT
        if was is None or teacher_id is None:
            return ""
        about = was.subjects[0]
        same = (
            self._key("join", teacher_id, about),
            self._key("plan", teacher_id, about),
        )
        return next(
            (
                row.entry.key
                for row in (*joins, *could)
                if row.picked and row.entry.key in same
            ),
            "",
        )

    def _key(self, does: str, teacher_id: str, subject: PlanSubject) -> str:
        """Of one lesson of one teacher's, so that what was picked never comes to
        mean another when the season or the activity changes."""
        return f"{does} {self.name} {teacher_id} {subject_key(subject)}"

    def _label(self, subject: PlanSubject) -> str:
        return subject_label(self.planner.found.context, subject)

    def _to_keep(self, activity: Activity) -> _Row:
        doing = Doing(
            activity=activity,
            knows_source=False,
            may_last=False,
            lesson=lambda season, _: self.kept.lessons.get(season),
            where="",
        )
        return _Row(
            subject=activity.subjects[0],
            entry=Entry(key=KEPT, cells=(self.kept.hidden,)),
            picked=lambda _: doing,
        )

    def _to_join(self, found: JoinableLesson) -> _Row:
        teacher_id, takes = found.teacher_id, found.activity
        began, is_full = self.began, not found.places_left
        # Said as the one they have already, it holds for the rest of a run, some of
        # which may be where the asker can't read.
        stays = (
            began.keeps
            and began.teacher_id == teacher_id
            and is_same_activity(began.activity, takes)
        )

        def lesson(season: SeasonYear, _: str | None) -> Lesson | None:
            there = self.lessons.to_join(teacher_id, takes, season)
            return there or (self.kept.lessons.get(season) if stays else None)

        def exposes(season: SeasonYear, _: str | None) -> Exposed:
            there = self.lessons.to_join(teacher_id, takes, season)
            if there is None or self.kept.is_in(there, teacher_id):
                return Exposed()
            return self.lessons.exposes(there, anew=False)

        doing = Doing(
            activity=takes,
            teacher_id=None if stays else teacher_id,
            may_last=teacher_id in self.lasting,
            lesson=lesson,
            where=found.place,
            exposes=exposes,
        )
        left = f"{found.places_left}{' ✘ full' if is_full else ''}"
        key = self._key("join", teacher_id, takes.subjects[0])
        return _Row(
            subject=takes.subjects[0],
            entry=Entry(
                key=f"full {key}" if is_full else key,
                cells=(
                    found.teacher,
                    self._label(takes.subjects[0]),
                    "" if is_full else f"+{found.xp} xp",
                    left,
                    found.place or "Not said",
                ),
            ),
            picked=None if is_full else lambda _: doing,
        )

    def _to_plan(self, found: CouldTeach, could: CouldGive, season: SeasonYear) -> _Row:
        gives = could.gives
        subject, teacher_id = gives.subjects[0], found.teacher_id
        key = self._key("plan", teacher_id, subject)
        # One of the rest of a run can't be planned with its teacher.
        is_open = found.is_open and len(self.began.changes) < 2
        waits = could.waits and not is_open
        ask = Act(
            label="Ask",
            form=AskForLessonForm(
                character_id=self.planner.found.character.id,
                teacher_id=teacher_id,
                season=season,
                activity=as_taken(gives),
            ),
            in_full=f"Ask: {found.teacher}, {self._label(subject)}",
        )
        return _Row(
            subject=subject,
            entry=Entry(
                key=key if is_open else f"able {key}",
                cells=(
                    found.teacher,
                    self._label(subject),
                    f"+{could.xp} xp",
                    found.their_season or "Nothing planned",
                    *([WAITING] if waits else []),
                ),
                acts=(ask,) if found.may_be_asked and not waits else (),
            ),
            picked=(lambda asking: self._planned(asking, teacher_id, gives))
            if is_open
            else None,
        )

    def _planned(self, asking: Asking, teacher_id: str, gives: Activity) -> Doing:
        """They and the teacher planned at once."""
        teacher, about = self.lessons.others[teacher_id].context, gives.subjects[0]
        if gives.name == "training" and asks_whose_subject(teacher, about):
            theirs = asked_whose_subject(asking, teacher, about, now=False)
            gives = replace(gives, in_their_subject=theirs)
        return planned_for_both(self.lessons, self.planner.viewer, teacher_id, gives)


def planned_for_both(
    lessons: Lessons,
    viewer: Viewer,
    teacher_id: str,
    gives: Activity,
    first: tuple[SeasonPlan, ...] = (),
) -> Doing:
    """What they and a teacher `viewer` plans for too would do, were the teacher
    planned to give it, and to do `first` what comes before."""
    who, plans = lessons.other_to_plan(teacher_id, viewer)
    if not asks_whose_subject(who.context, gives.subjects[0]):
        gives = replace(gives, in_their_subject=None)

    def lesson(season: SeasonYear, place_id: str | None) -> Lesson:
        return lessons.to_plan(teacher_id, gives, season, place_id)

    def exposes(season: SeasonYear, place_id: str | None) -> Exposed:
        return lessons.exposes(lesson(season, place_id), anew=True)

    return Doing(
        activity=as_taken(gives),
        teacher_id=teacher_id,
        teaches=gives,
        lesson=lesson,
        partner=Partner(who=who, plans=(*plans, *first), lesson=lesson),
        exposes=exposes,
    )


def _learning(name: ActivityName) -> Reads:
    """What a student is asked, in lessons of that kind."""

    def reads(saga: SagaReads, planner: Planner, began: Began) -> Asks:
        lessons, kept = planner.lessons, _kept(saga, planner, began)
        assert lessons is not None
        teachers = {each.plan.character_id for each in lessons.given}
        me = planner.found.character
        lasting = frozenset(t for t in teachers if may_go_on_with(saga, me, t))
        rows = _Rows(planner, lessons, began, kept, name, lasting)

        @cache
        def listed(
            season: SeasonYear, days: int | None
        ) -> tuple[tuple[_Row, ...], tuple[_Row, ...]]:
            return replace(rows, lessons=lessons.if_away(season, days)).listed(season)

        def asks(asking: Asking, season: SeasonYear) -> Doing:
            joins, could = listed(season, days_said(asking))
            doing = _learnt(asking, joins, could, rows.starts(joins, could))
            takes = doing.activity
            if takes is None or not takes.studies_art:
                return doing
            picked = with_insight(asking, asking.context, takes, began.activity)
            return replace(doing, activity=picked)

        return asks

    return reads


def _learnt(
    asking: Asking, joins: tuple[_Row, ...], could: tuple[_Row, ...], start: str
) -> Doing:
    """What the one row picked from either table comes to."""
    subjects = {
        subject_key(each.subject): subject_label(asking.context, each.subject)
        for each in (*joins, *could)
    }
    by_name = sorted(subjects.items(), key=lambda each: each[1].casefold())
    named = {_ANY: "(any subject)", **dict(by_name)}
    if asking.given.get("about", _ANY) not in named:
        # One that nobody teaches in another season narrows nothing.
        asking.given = {**asking.given, "about": _ANY}
    about = asking.pick("about", "Subject", named, _ANY, note="Narrows both tables.")
    joins, could = (
        tuple(each for each in rows if about in (_ANY, subject_key(each.subject)))
        for rows in (joins, could)
    )
    open_to_them = {e.entry.key: e for e in (*joins, *could) if e.picked}
    picked = asking.pick(
        _LESSON,
        "Lesson",
        {key: " ".join(each.entry.cells) for key, each in open_to_them.items()},
        start,
    )
    tables = (
        _table(
            "lessons",
            "Lessons you can join",
            _JOIN_COLUMNS,
            joins,
            picked,
            empty="You know of no lesson they could join.",
        ),
        _table(
            "could_teach",
            "Could teach you",
            _TEACHER_COLUMNS,
            could,
            picked,
            empty="You know of nobody who could teach them.",
            chosen_by="Plan",
        ),
    )
    if not open_to_them:
        asking.wrong("There is no lesson here for them to join or for you to plan.")
    row = open_to_them.get(picked)
    doing = row.picked(asking) if row and row.picked else Doing(where="")
    return replace(doing, tables=tables)


def _table(
    key: str,
    title: str,
    columns: tuple[str, ...],
    rows: tuple[_Row, ...],
    picked: str,
    *,
    empty: str,
    chosen_by: str = "",
) -> SectionView:
    entries = tuple(each.entry for each in rows)
    return SectionView(
        key=key,
        title=title,
        columns=columns,
        numeric_columns=tuple(each for each in columns if each in _NUMBERS),
        entries=entries,
        empty=empty,
        answers=_LESSON,
        chosen_by=chosen_by,
        chosen=picked if picked in {each.key for each in entries} else "",
    )


LESSONS_OFFERED: Final[Mapping[ActivityName, Offered]] = {
    **TEACHING_OFFERED,
    "taught": Offered(
        about="A season as a student of somebody who teaches an Art or an Ability "
        "they know better. It gives as much experience as the teacher's "
        "Communication and Teaching, and more in a small class.",
        reads=_learning("taught"),
    ),
    "trained": Offered(
        about="A season with a master who earns a living with an Ability they "
        "know better. It gives as much experience as the master's score, and 3 more.",
        reads=_learning("trained"),
    ),
}
