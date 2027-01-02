"""The seasons a character spent before play, worked out one by one (DE p. 55).

Each is worked out as a season in play is, by the same functions, for the character
the seasons before it made. Nothing of it is saved until creation ends.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import (
    SeasonYear,
    first_morning,
    next_season,
    order_of,
    season_of,
)
from ..catalog import DE_BOOK, Citation
from ..records import (
    FIRST_YEAR,
    MOST_CHARACTERISTIC,
    SEASONS,
    AbilityKey,
    AbilityXp,
    Activity,
    ActivityName,
    ArtXp,
    Book,
    Character,
    PlanGain,
    PlanSubject,
    SeasonPlan,
    TypedBook,
    TypedTeacher,
)
from .abilities import ABILITY_STEP
from .context import NO_AURA, InLesson, Lesson, Reading, RuleContext
from .counted_xp import ability_score
from .reading import FLUENT, READING_CITATION, is_same_text, latin_hindrance
from .reading import unread_subjects as taught_unread
from .scores import ART_STEP, xp_for_score
from .season_study import insight_hindrance, within_year
from .seasons import (
    default_activity,
    season_gains,
    season_hindrance,
    unsettled,
    with_gains,
)
from .seasons_of_work import too_little_work
from .subjects import closed, is_language, subject_label
from .time_lost import time_lost
from .traditions import Hindrance

SEASON_BY_SEASON_CITATION: Final = Citation(book=DE_BOOK, page=55, verified=True)
#: The most years that are planned season by season. The book has no limit; this
#: bounds how long working them out takes, and what one seat can have saved.
MOST_YEARS_BEFORE: Final = 150

#: Puts a character in the lesson, or gives them the book, that a plan of theirs
#: takes from the saga.
type Placing = Callable[[RuleContext, SeasonPlan], RuleContext]


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonBefore:
    """What came of one season before play."""

    season: SeasonYear
    #: The character as it began, with what the plan gives them to learn from.
    context: RuleContext
    #: None where nobody planned it.
    plan: SeasonPlan | None
    #: What they did or were to do; None if they could do nothing at all.
    activity: Activity | None
    gains: tuple[PlanGain, ...] = ()
    #: Why they couldn't do as planned, which then gave them nothing.
    problem: str = ""


def seasons_begin(context: RuleContext) -> SeasonYear | None:
    """The first season planned before play; None if none is, or their year of birth
    isn't known."""
    who = context.character
    if who.seasons_start_age is None or who.year_of_birth is None:
        return None
    return SeasonYear(SEASONS[0], who.year_of_birth + who.seasons_start_age)


def too_long_before(context: RuleContext) -> str:
    """Why their seasons can't be worked out one by one; empty if they can."""
    first = seasons_begin(context)
    if first is None:
        return ""
    if first.year < FIRST_YEAR:
        return f"No season before {FIRST_YEAR} can be planned."
    if context.year - first.year > MOST_YEARS_BEFORE:
        return f"At most {MOST_YEARS_BEFORE} years can be planned season by season."
    return ""


def seasons_before(
    context: RuleContext, plans: Iterable[SeasonPlan], placing: Placing
) -> Iterator[SeasonBefore]:
    """Each season from the one they begin with to the last before the saga's, as
    the character in `context` spends them by `plans`."""
    season, now = seasons_begin(context), season_of(context.saga.date)
    if season is None or too_long_before(context):
        return
    planned = {SeasonYear(each.season, each.year): each for each in plans}
    character = replace(context.character, play_state="In Play")
    spent: list[SeasonPlan] = []
    read: list[Book] = []
    while order_of(season) < order_of(now):
        if spent and spent[0].year != season.year:
            spent = []
        then = replace(
            context,
            saga=replace(context.saga, date=first_morning(season)),
            character=character,
            aura=NO_AURA,
        )
        then = within_year(then, season, spent)
        plan = planned.get(season)
        done = _spent(then, season, plan, placing, spent, read)
        yield done
        book = done.context.reading.book if done.context.reading else None
        if book and not done.problem:
            read.append(book)
        if done.activity:
            spent.append(as_history(done, character.id))
        character = with_gains(character, done.gains)
        season = next_season(season)


def as_history(done: SeasonBefore, character_id: str) -> SeasonPlan:
    """The plan of a season that is over, as the end of a season in play leaves
    it."""
    assert done.activity is not None
    plan = done.plan or SeasonPlan(
        id="",
        character_id=character_id,
        year=done.season.year,
        season=done.season.season,
        activity=done.activity,
        # What they do by default counts as work, whatever it is.
        work_excused=True,
    )
    return replace(plan, applied=True, missed=bool(done.problem), gains=done.gains)


def _spent(
    context: RuleContext,
    season: SeasonYear,
    plan: SeasonPlan | None,
    placing: Placing,
    spent: list[SeasonPlan],
    read: list[Book],
) -> SeasonBefore:
    doing = plan.activity if plan else None
    if plan is None or doing is None:
        doing = default_activity(context)
        gains = season_gains(context, doing) if doing else ()
        return SeasonBefore(
            season=season, context=context, plan=None, activity=doing, gains=gains
        )
    context = with_source(context, plan, placing, read)
    lost = time_lost(context.character, season, plan.days_away)
    stops = (
        typed_book_hindrance(context, plan)
        or insight_hindrance(context, doing)
        or season_hindrance(context, doing, lost)
        or unsettled(context, doing)
    )
    # Whoever reads them may read the teacher or the book that `placing` gives.
    problem = stops.words if stops else ""
    if not problem and not plan.work_excused:
        others = [
            each.activity
            for each in spent
            if each.activity and not each.missed and not each.work_excused
        ]
        short = too_little_work(context, season.year, doing, others=others)
        problem = short.words if short else ""
    return SeasonBefore(
        season=season,
        context=context,
        plan=plan,
        activity=doing,
        gains=() if problem else season_gains(context, doing, lost),
        problem=problem,
    )


def with_source(
    context: RuleContext, plan: SeasonPlan, placing: Placing, read: Iterable[Book] = ()
) -> RuleContext:
    """`context` with whatever its character learns from by `plan`, typed or of the
    saga's, after they `read` those books."""
    doing = plan.activity
    if doing is None:
        return context
    if plan.typed_teacher is not None:
        context = replace(context, limit_lifted=plan.limit_lifted)
        return replace(context, lesson=_typed_lesson(context, plan, plan.typed_teacher))
    if plan.typed_book is not None:
        book = typed_as_book(context, doing.subjects[0], plan.typed_book)
        context = replace(
            context, limit_lifted=plan.limit_lifted, reading=Reading(book=book)
        )
    else:
        context = placing(context, plan)
    if (reading := context.reading) is None:
        return context
    before = any(is_same_work(each, reading.book) for each in read)
    return replace(context, reading=replace(reading, read_before=before))


def is_same_work(one: Book, other: Book) -> bool:
    """As `is_same_text`, where a typed book, which has no id, is known by its
    title alone: nobody says who wrote it."""
    if one.id and other.id:
        return is_same_text(one, other)
    return (
        one.kind == other.kind
        and one.subject.key == other.subject.key
        and one.title.casefold() == other.title.casefold()
    )


def typed_as_book(context: RuleContext, subject: PlanSubject, typed: TypedBook) -> Book:
    """A typed book as its reader had it: in the language they read best."""
    return Book(
        id="",
        title=typed.title,
        kind=typed.kind,
        subject=subject,
        quality=typed.quality,
        level=typed.level,
        language=_best_language(context),
        character_id=context.character.id,
    )


def _best_language(context: RuleContext) -> str:
    """The one they have the highest score in of those they may read."""
    known = [
        (ability_score(context, held), held.detail)
        for held in context.character.abilities
        if held.detail
        and is_language(context, held.id)
        and latin_hindrance(context, held.detail) is None
    ]
    # Nobody has a score in a language with no name, so nobody reads it.
    return max(known, key=lambda each: each[0], default=(0, "none"))[1]


def typed_book_hindrance(context: RuleContext, plan: SeasonPlan) -> Hindrance | None:
    """That they read no language well enough for the book they typed. Which it is
    in, nobody said."""
    reading, doing = context.reading, plan.activity
    if plan.typed_book is None or reading is None or doing is None:
        return None
    subject = doing.subjects[0]
    scores = (
        ability_score(context, held)
        for held in context.character.abilities
        if is_language(context, held.id)
        and latin_hindrance(context, held.detail) is None
    )
    if (
        closed(context, subject)
        or max(scores, default=0) >= FLUENT
        or taught_unread(context, reading.book)
    ):
        return None
    words = f"Reading {subject_label(context, subject)} needs a language at {FLUENT}."
    return Hindrance(words=words, citation=READING_CITATION)


def _typed_lesson(
    context: RuleContext, plan: SeasonPlan, typed: TypedTeacher
) -> Lesson:
    """A lesson with them alone in it, from a teacher with no more to them than what
    was typed, who speaks every language they do."""
    doing = plan.activity
    assert doing is not None
    given: ActivityName = "teaching" if doing.name == "taught" else "training"
    teaching = context.catalog.teaching()
    exposed: tuple[PlanSubject, ...] = ()
    if given == "teaching" and teaching is not None:
        exposed = (PlanSubject(ability_id=teaching.id),)
    teacher = replace(
        context,
        character=_typed_person(context, doing.subjects[0], typed),
        improved_this_year=frozenset(),
        season_quality=None,
        limit_lifted=False,
    )
    return Lesson(
        season=SeasonYear(plan.season, plan.year),
        teacher=InLesson(context=teacher),
        activity=Activity(name=given, subjects=doing.subjects, exposure=exposed),
        parma_covers_students=True,
        students=(),
    )


def _typed_person(
    context: RuleContext, subject: PlanSubject, typed: TypedTeacher
) -> Character:
    scores = {
        held.key: 1
        for held in context.character.abilities
        if held.xp and is_language(context, held.id)
    }
    communication = typed.communication or 0
    teaching = context.catalog.teaching()
    if teaching is not None and typed.teaching is not None:
        # What a Great Characteristic adds counts the same from Teaching: only the
        # two together are part of the Source Quality (DE p. 378).
        over = max(communication - MOST_CHARACTERISTIC, 0)
        scores[AbilityKey(teaching.id, "")] = typed.teaching + over
        communication -= over
    arts: tuple[ArtXp, ...] = ()
    if subject.art is not None:
        arts = (ArtXp(art=subject.art, xp=xp_for_score(typed.score, ART_STEP)),)
    elif subject.ability_id is not None:
        scores[AbilityKey(subject.ability_id, subject.detail)] = typed.score
    return Character(
        id="",
        name=typed.name,
        play_state="In Play",
        communication=communication,
        arts=arts,
        abilities=tuple(
            AbilityXp(
                id=each.ability_id,
                detail=each.detail,
                xp=xp_for_score(score, ABILITY_STEP),
            )
            for each, score in scores.items()
        ),
    )
