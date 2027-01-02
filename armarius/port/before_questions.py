"""What each thing a season before play may go to asks of whoever plans it (DE
p. 55).

Pattern: Strategy, the dict of `season_questions` again. A season before play asks
what one in play does, except for who taught and what was read: either may be one
the saga has no record of, and is typed then.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear, season_of
from ..commands import SourcesBefore
from ..commands.creation_replay import is_others_to_plan
from ..records import (
    UNNAMED,
    Activity,
    ActivityName,
    BookKind,
    Character,
    PlanSubject,
    TypedBook,
    TypedTeacher,
)
from ..rules import (
    NO_AURA,
    RuleContext,
    as_taken,
    closed,
    could_give,
    has_days,
    is_incapacitated,
    teacher_hindrance,
)
from ..seats import Viewer, seen
from ..store import SagaReads
from .entry_choices import Asking
from .forms import Question
from .lesson_questions import LESSONS_OFFERED
from .season_questions import (
    SOLITARY,
    Asks,
    Began,
    Doing,
    Offered,
    Planner,
    Reads,
    in_presence,
    learnable,
    learnt_from,
    shelf_of,
    subject_key,
    subjects_listed,
    which_subject,
    with_insight,
)
from .shared_questions import SHARED_OFFERED
from .sheet import SectionView

#: The value of a teacher or a book that the saga has no record of.
TYPED: Final = "(typed)"
NOT_HERE: Final = "Not in this saga: type below"
_PARMA_NOTE: Final = (
    "It keeps the character's Gift, if they have it, from taking anything from the "
    "lesson."
)
#: What a typed teacher and a typed book start at.
_A_SCORE: Final = 2
_A_TEACHER: Final = TypedTeacher(name="-", score=_A_SCORE, communication=0, teaching=1)
_A_BOOK: Final = TypedBook(title="-", kind="tractatus", quality=6)
_A_LEVEL: Final = 5
_KINDS: Final[Mapping[BookKind, str]] = {"tractatus": "Tractatus", "summa": "Summa"}


@dataclass(frozen=True, slots=True)
class _Learns:
    """What there is to learn from one source, by what each is picked by."""

    subjects: Mapping[str, PlanSubject]
    listed: SectionView

    def asked(self, asking: Asking, source: str, was: str) -> PlanSubject | None:
        """Ask which. Each source has a question of its own, as what one teaches
        another may not."""
        what = "Ability" if all(e.art is None for e in self.subjects.values()) else ""
        label = what or "Subject"
        key = f"about:{source}"
        picked = asking.picked(
            Question(
                key=key,
                label=label,
                kind="pick",
                now=was if was in self.subjects else "",
                listing=self.listed,
                opens=f"Choose the {label}",
                example=f"(choose the {label}...)",
            )
        )
        return which_subject(asking, key, self.subjects.get(picked))


def _learns(context: RuleContext, subjects: Mapping[str, PlanSubject]) -> _Learns:
    return _Learns(subjects, subjects_listed(context, subjects))


def had_before(planner: Planner) -> SourcesBefore:
    assert planner.before is not None
    return planner.before


def _was(began: Began) -> tuple[tuple[PlanSubject, ...], str]:
    had = began.activity.subjects if began.activity else ()
    return had, subject_key(had[0]) if had else ""


# --- Taught and trained -----------------------------------------------------------


def _learning(name: ActivityName) -> Reads:
    def reads(saga: SagaReads, planner: Planner, began: Began) -> Asks:
        context = planner.found.context
        teachers = _teachers(saga, planner.viewer, context, had_before(planner), name)
        had, was = _was(began)
        anything = learnable(context, had, taught=True)
        if name == "trained":
            anything = {key: e for key, e in anything.items() if e.art is None}
        from_anyone = _learns(context, anything)
        named = {TYPED: NOT_HERE} | {id: who for id, (who, _) in teachers.items()}
        # One they can't be taught by any more is to be picked again.
        now = began.teacher_id or TYPED

        def asks(asking: Asking, _: SeasonYear) -> Doing:
            unmade = "(choose the teacher...)"
            picked = asking.pick("teacher", "Teacher", named, now, unmade=unmade)
            typed = None
            learns = teachers[picked][1] if picked in teachers else from_anyone
            if picked == TYPED:
                typed = _typed_teacher(asking, name, began.typed_teacher)
            elif not picked:
                return Doing()
            subject = learns.asked(asking, picked, was)
            if subject is None or (picked == TYPED and typed is None):
                return Doing()
            activity = Activity(name=name, subjects=(subject,))
            if activity.studies_art:
                activity = with_insight(
                    asking, asking.context, activity, began.activity
                )
            teacher_id = None if typed else picked
            return Doing(activity=activity, teacher_id=teacher_id, typed_teacher=typed)

        return asks

    return reads


def _teachers(
    saga: SagaReads,
    viewer: Viewer,
    context: RuleContext,
    sources: SourcesBefore,
    name: ActivityName,
) -> dict[str, tuple[str, _Learns]]:
    """Everyone the saga has who could have taught them something, by id, and what.
    Whoever asks has to know of them too. They teach as they are today, but for a
    parens."""
    found: dict[str, tuple[str, _Learns]] = {}
    for theirs in could_have_taught(saga, viewer, context, sources):
        subjects = {
            subject_key(lesson.subjects[0]): lesson.subjects[0]
            for lesson in could_give(theirs, None)
            if as_taken(lesson).name == name
            and teacher_hindrance(theirs, lesson) is None
            and closed(context, lesson.subjects[0], taught=True) is None
        }
        if subjects:
            who = theirs.character
            found[who.id] = who.name or UNNAMED, _learns(context, subjects)
    return dict(sorted(found.items(), key=lambda each: each[1][0].casefold()))


def could_have_taught(
    saga: SagaReads, viewer: Viewer, context: RuleContext, sources: SourcesBefore
) -> list[RuleContext]:
    """Everyone who was there to teach them something, as `_teachers` has them."""
    with saga.snapshot():
        return [
            RuleContext(
                saga=context.saga, character=each, aura=NO_AURA, catalog=context.catalog
            )
            for each in sources.people(season_of(context.saga.date))
            if has_days(each)
            and not is_incapacitated(each)
            and seen(viewer, saga, each.id) is not None
            and not is_others_to_plan(saga.get(Character, each.id).record, viewer)
        ]


def teacher_named(asking: Asking, held: TypedTeacher | None) -> str:
    first = held.name if held else ""
    return asking.words("teacher_name", "Teacher's name", first, "Say who taught them.")


def _typed_teacher(
    asking: Asking, name: ActivityName, held: TypedTeacher | None
) -> TypedTeacher | None:
    was = held or _A_TEACHER
    who = teacher_named(asking, held)
    score = asking.number("teacher_score", "Their score", was.score or _A_SCORE)
    communication = teaching = None
    if name == "taught":
        communication = asking.number(
            "communication", "Communication", was.communication or 0
        )
        first_teaching = 1 if was.teaching is None else was.teaching
        teaching = asking.number("teaching", "Teaching", first_teaching)
    has_parma = asking.yes(
        "parma", "Teacher has Parma Magica", _PARMA_NOTE, was.has_parma
    )
    if not who:
        return None
    try:
        return TypedTeacher(
            name=who,
            score=score,
            communication=communication,
            teaching=teaching,
            has_parma=has_parma,
        )
    except ValueError as error:
        asking.wrong(str(error))
        return None


# --- Reading ----------------------------------------------------------------------


def _reading(saga: SagaReads, planner: Planner, began: Began) -> Asks:
    viewer, found, sources = planner.viewer, planner.found, had_before(planner)
    shelf = shelf_of(saga, viewer, found)
    books = {id: each for id, each in shelf.books.items() if sources.has_book(id)}
    named = {TYPED: NOT_HERE, **replace(shelf, books=books).named()}
    had, was = _was(began)
    typed_about = _learns(found.context, learnable(found.context, had))
    now = began.book_id or TYPED

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        picked = asking.pick("book", "Book", named, now, unmade="(choose the book...)")
        if picked == TYPED:
            typed = _typed_book(asking, began.typed_book)
            subject = typed_about.asked(asking, picked, was)
            doing = Doing(typed_book=typed)
            if typed is None:
                return doing
        elif picked in books:
            doing = Doing(book=books[picked])
            subject = learnt_from(asking, books[picked].book, was)
        else:
            return Doing()
        if subject is None:
            return doing
        reads = Activity(name="reading", subjects=(subject,))
        if reads.studies_art:
            reads = with_insight(asking, asking.context, reads, began.activity)
            reads = in_presence(asking, reads, began.activity, "reading")
        return replace(doing, activity=reads)

    return asks


def _typed_book(asking: Asking, held: TypedBook | None) -> TypedBook | None:
    was = held or _A_BOOK
    first = held.title if held else ""
    title = asking.words("book_title", "Title", first, "Say what they read.")
    kinds = {str(each): called for each, called in _KINDS.items()}
    picked = asking.pick("book_kind", "Kind", kinds, was.kind)
    kind: BookKind = "summa" if picked == "summa" else "tractatus"
    level = None
    if kind == "summa":
        level = asking.number("book_level", "Level", was.level or _A_LEVEL)
    quality = asking.number("book_quality", "Quality", was.quality)
    if not title:
        return None
    try:
        return TypedBook(title=title, kind=kind, quality=quality, level=level)
    except ValueError as error:
        asking.wrong(str(error))
        return None


#: Each thing a season before play may go to, in the order they are offered.
BEFORE_OFFERED: Final[Mapping[ActivityName, Offered]] = {
    "exposure": SOLITARY["exposure"],
    "taught": replace(LESSONS_OFFERED["taught"], reads=_learning("taught")),
    "trained": replace(LESSONS_OFFERED["trained"], reads=_learning("trained")),
    "reading": replace(SOLITARY["reading"], reads=_reading),
    **SHARED_OFFERED,
}
