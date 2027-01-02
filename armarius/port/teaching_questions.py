"""What a lesson asks of whoever plans the season of the one who gives it: what of,
what it exposes them to, and whom it is given to (DE pp. 377-378).

Pattern: Strategy, as `season_questions` has it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear
from ..records import (
    ARTS,
    UNNAMED,
    Activity,
    ActivityName,
    PlanSubject,
    is_same_activity,
)
from ..rules import (
    Lesson,
    RuleContext,
    asks_whose_subject,
    people_covered,
    places_in,
    specialty_in_use,
    subject_label,
    subject_score,
    teacher_hindrance,
)
from ..seats import known_by_name
from ..store import SagaReads
from .entry_choices import NOBODY, Asking
from .forms import Question
from .lessons import (
    Lessons,
    as_taken,
    could_give,
    teaching_exposures,
    would_learn,
)
from .reveals import Exposed
from .season_questions import (
    Asks,
    Began,
    Doing,
    Offered,
    Partner,
    Planner,
    Reads,
    asked_exposure,
    days_said,
    subject_key,
    subjects_listed,
    with_insight,
)
from .sheet import Entry, SectionView

#: What the teacher's own questions of each kind of lesson are called.
_LABELS: Final[Mapping[ActivityName, tuple[str, str]]] = {
    "teaching": ("Teach", "Teach What"),
    "training": ("Train in", "Train In"),
}


def _giving(name: ActivityName) -> Reads:
    """What a teacher is asked, in lessons of that kind."""

    def reads(saga: SagaReads, planner: Planner, began: Began) -> Asks:
        lessons = planner.lessons
        assert lessons is not None
        me = planner.found.character.id
        names = {
            plan.character_id: known_by_name(planner.viewer, saga, plan.character_id)
            for plan, _ in lessons.students.get(me, ())
            if plan.character_id not in lessons.others
        }
        gives = _Gives(
            planner=planner, lessons=lessons, began=began, name=name, told=names
        )

        def asks(asking: Asking, season: SeasonYear) -> Doing:
            there = lessons.if_away(season, days_said(asking))
            return replace(gives, lessons=there).asked(asking, season)

        return asks

    return reads


@dataclass(frozen=True, slots=True, kw_only=True)
class _Gives:
    """A lesson somebody may give, for any season."""

    planner: Planner
    lessons: Lessons
    began: Began
    name: ActivityName
    #: What each of their students whom the asker can't read is known to them by,
    #: by id; empty for nothing.
    told: Mapping[str, str]

    @property
    def context(self) -> RuleContext:
        return self.lessons.context

    def asked(self, asking: Asking, season: SeasonYear) -> Doing:
        subject = self._subject(asking)
        if subject is None:
            return Doing()
        theirs = self._whose_subject(asking, subject)
        student_id = self._student(asking, subject, season)
        exposure = self._exposure(asking, subject) if self.name == "teaching" else ()
        if exposure is None:
            return Doing()
        activity = Activity(
            name=self.name,
            subjects=(subject,),
            exposure=exposure,
            in_their_subject=theirs,
            with_specialty=self._with_specialty(asking),
        )
        changes, home = self.began.changes, self.lessons.home
        stays = changes and changes[0].activity and not changes[0].activity.is_taken
        lesson = _InIt(
            lessons=self.lessons,
            activity=activity,
            unsaid=home.place_id if home and not stays else None,
            covers=self._covers(asking),
            student_id=student_id,
        )
        partner = None
        if student_id:
            who, plans = self.lessons.other_to_plan(student_id, self.planner.viewer)
            takes = as_taken(activity)
            if takes.studies_art:
                takes = with_insight(asking, who.context, takes, None)
            partner = Partner(
                who=who,
                plans=plans,
                lesson=lambda at, place_id: lesson.without(student_id, at, place_id),
                takes=takes,
            )

        def exposes(at: SeasonYear, place_id: str | None) -> Exposed:
            if self._gives_already(activity, at, place_id):
                return Exposed()
            return self.lessons.exposes(lesson.whole(at, place_id), anew=True)

        return Doing(
            activity=activity,
            covers=lesson.covers,
            lesson=lesson.whole,
            partner=partner,
            exposes=exposes,
            people=lambda at, place_id: self._students(lesson, at, place_id),
        )

    def _was(self) -> Activity | None:
        return self.began.activity

    def _gives_already(
        self, activity: Activity, season: SeasonYear, place_id: str | None
    ) -> bool:
        return any(
            (each.year, each.season, each.place_id)
            == (season.year, season.season, place_id)
            and is_same_activity(each.activity, activity)
            for each in self.began.changes
        )

    def _subject(self, asking: Asking) -> PlanSubject | None:
        """What they give it in, of all they know well enough."""
        context, was = self.context, self._was()
        known = [
            PlanSubject(ability_id=each.id, detail=each.detail)
            for each in context.character.abilities
        ]
        if self.name == "teaching":
            known += [PlanSubject(art=each) for each in ARTS]
        able = [each for each in known if self._could_give(each)]
        subjects = {subject_key(e): e for e in (*(was.subjects if was else ()), *able)}
        label, opens = _LABELS[self.name]
        words = "teach" if self.name == "teaching" else "train anyone in"
        if not subjects:
            asking.wrong(f"They know nothing well enough to {words}.")
            return None
        who = context.character.name or UNNAMED
        note = (
            ""
            if self.name == "teaching"
            else f"{who} earns a living with it this season."
        )
        picked = asking.picked(
            Question(
                key="subject",
                label=label,
                kind="pick",
                now=subject_key(was.subjects[0]) if was else "",
                listing=subjects_listed(context, subjects),
                opens=opens,
                note=note,
                example="(choose the subject...)",
            )
        )
        return subjects.get(picked)

    def _could_give(self, subject: PlanSubject) -> tuple[Activity, ...]:
        """Each lesson in it that they may give, the one to start from first."""
        return tuple(
            each
            for each in could_give(self.context, subject)
            if each.name == self.name and not teacher_hindrance(self.context, each)
        )

    def _whose_subject(self, asking: Asking, subject: PlanSubject) -> bool | None:
        if self.name != "training" or not asks_whose_subject(self.context, subject):
            return None
        was = self._was()
        return asked_whose_subject(
            asking, self.context, subject, now=bool(was and was.in_their_subject)
        )

    def _exposure(
        self, asking: Asking, subject: PlanSubject
    ) -> tuple[PlanSubject, ...] | None:
        was = self._was()
        starts = (was,) if was else self._could_give(subject)
        had = starts[0].exposure if starts else ()
        every = (*had, *teaching_exposures(self.context))
        subjects = {subject_key(each): each for each in every}
        return asked_exposure(
            asking,
            had,
            subjects,
            subjects_listed(self.context, subjects),
            "Your Exposure in",
        )

    def _with_specialty(self, asking: Asking) -> bool:
        teaching = self.context.catalog.teaching()
        held = self.context.character.abilities if teaching else ()
        named = next(
            (
                said
                for each in held
                if teaching
                and each.id == teaching.id
                and (said := specialty_in_use(self.context, each))
            ),
            "",
        )
        was = self._was()
        if self.name != "teaching" or not named:
            return False
        return asking.yes(
            "with_specialty",
            "Their specialty applies",
            f"{named.capitalize()}, in Teaching.",
            bool(was and was.with_specialty),
        )

    def _covers(self, asking: Asking) -> bool | None:
        if not people_covered(self.context):
            return None
        return asking.yes(
            "covers",
            "Parma Magica protects students",
            "One student for each point of their score in it.",
            self.began.covers,
        )

    def _student(
        self, asking: Asking, subject: PlanSubject, season: SeasonYear
    ) -> str | None:
        """Whoever else they run, if one is to be planned as a student with them;
        asked only for a season with nothing planned that there is somebody for."""
        if self.began.changes:
            return None
        whole = (
            _InIt(lessons=self.lessons, activity=each).whole(season, None)
            for each in self._could_give(subject)
        )
        # Whether there is room is said once it is known where the lesson is.
        alone = [replace(each, students=()) for each in whole]
        could = {
            each.context.character.id: each.context.character.name or UNNAMED
            for each in self.lessons.could_learn(season, alone)
        }
        if not could:
            return None
        picked = asking.pick(
            "student",
            "Student you also run",
            {NOBODY: "(nobody)", **could},
            NOBODY,
            note="Both seasons are planned at once.",
        )
        return picked if picked in could else None

    def _students(
        self, lesson: _InIt, season: SeasonYear, place_id: str | None
    ) -> tuple[SectionView, ...]:
        """Everyone who is to come to it that the asker knows of."""
        people = lesson.whole(season, place_id).students
        subject, takes = lesson.activity.subjects[0], as_taken(lesson.activity)
        try:
            places = places_in(self.context, lesson.activity)
        except ValueError:
            return ()
        named: list[tuple[str, str, str, bool]] = []
        for each in people:
            who = each.context.character
            read = self.lessons.others.get(who.id)
            name = (read and read.context.character.name) or self.told.get(who.id, "")
            if read and not name:
                name = UNNAMED
            if not name:
                continue
            score = xp = ""
            if read and read.is_run:
                there = lesson.without(who.id, season, place_id)
                gains = would_learn(
                    read.in_year(season), there, takes, read.lost(season)
                )
                xp = "✘" if gains is None else f"+{sum(x.xp for x in gains)} xp"
                score = str(subject_score(read.context, subject))
            named.append((name, score, xp, read is not None))
        entries = tuple(
            Entry(
                key=f"student {nth}",
                # Of one they can't read, nothing but the name is said.
                cells=(name, score, xp, f"{nth} of {places}" if reads else ""),
            )
            for nth, (name, score, xp, reads) in enumerate(
                sorted(named, key=lambda each: each[0].casefold()), 1
            )
        )
        more = len(people) - len(entries)
        columns = (
            "Name",
            "Score now"
            if lesson.activity.name == "training"
            else f"{subject_label(self.context, subject)} now",
            "Would gain",
            "Places",
        )
        return (
            SectionView(
                key="students",
                title="Students",
                columns=columns,
                numeric_columns=columns[1:],
                entries=entries,
                empty="Nobody you know of." if more else "Nobody has joined it.",
                notes=(f"{len(people)} of its {places} places are taken.",)
                if more
                else (),
            ),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _InIt:
    """The lesson as it is to be, with everyone who would be in it."""

    lessons: Lessons
    activity: Activity
    #: None to leave it as it is where nothing is asked.
    covers: bool | None = None
    #: Who is to be planned in it too, if anyone.
    student_id: str | None = None
    #: Where it is if no Place is said.
    unsaid: str | None = None

    def whole(self, season: SeasonYear, place_id: str | None) -> Lesson:
        made = self.lessons.own(
            self.activity,
            season,
            place_id or self.unsaid,
            covers=self.covers is not False,
        )
        there = {each.context.character.id for each in made.students}
        if self.student_id is None or self.student_id in there:
            return made
        joins = self.lessons.others[self.student_id].in_lesson(season)
        return replace(made, students=(*made.students, joins))

    def without(
        self, student_id: str, season: SeasonYear, place_id: str | None
    ) -> Lesson:
        """As that student is in it: with everyone else."""
        whole = self.whole(season, place_id)
        return replace(
            whole,
            students=tuple(
                each
                for each in whole.students
                if each.context.character.id != student_id
            ),
        )


def asked_whose_subject(
    asking: Asking,
    teacher: RuleContext,
    subject: PlanSubject,
    *,
    does: str = "trains",
    now: bool,
) -> bool:
    """Whether a lesson, or the book they write, is in the subject its teacher
    concentrates on."""
    return asking.yes(
        # An answer given of one lesson says nothing of another.
        f"their_subject {teacher.character.id} {subject_key(subject)}",
        "In the subject they concentrate on",
        f"{teacher.character.name or UNNAMED} {does} best in that.",
        now,
    )


TEACHING_OFFERED: Final[Mapping[ActivityName, Offered]] = {
    "teaching": Offered(
        about="A season teaching an Art or an Ability to one student or a class. "
        "It gives the teacher Exposure in Teaching or the language of instruction.",
        reads=_giving("teaching"),
    ),
    "training": Offered(
        about="A season training one student in an Ability while earning a living "
        "with it. It gives the teacher Exposure in that Ability.",
        reads=_giving("training"),
    ),
}
