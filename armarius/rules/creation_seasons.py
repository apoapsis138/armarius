"""The seasons a character spent before play, worked out one by one (DE p. 55).

Each is worked out as a season in play is, by the same functions, for the character
the seasons before it made. Nothing of it is saved until creation ends.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import (
    SeasonYear,
    first_morning,
    next_season,
    order_of,
    season_of,
)
from ..catalog import DE_BOOK, Ability, Citation, CreationStage
from ..records import (
    FIRST_YEAR,
    HERMETIC_LESSONS,
    MOST_CHARACTERISTIC,
    UNNAMED,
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
from .apprenticeship import LEAST_TO_OPEN, OPENING_CITATION, deficiencies
from .context import (
    NO_AURA,
    ArtsOpening,
    BrokenSeason,
    InLesson,
    Lesson,
    Reading,
    RuleContext,
)
from .counted_xp import ability_score
from .creation import Check, Mark
from .experience import apprenticeship_stage
from .ledger import count, joined
from .lessons import NO_LESSON
from .parens_years import (
    WeakYears,
    is_from_master,
    is_master,
    weak_years,
)
from .reading import FLUENT, READING_CITATION, is_same_text, latin_hindrance
from .reading import unread_subjects as taught_unread
from .scores import ART_STEP, xp_for_score
from .season_study import insight_hindrance, within_year
from .seasons import (
    default_activity,
    season_gains,
    season_hindrance,
    unsettled,
    with_season,
)
from .seasons_of_work import WorkShort, too_little_work
from .stage_years import is_by_seasons, may_start_at, step_at
from .subjects import closed, is_language, subject_label
from .time_lost import time_lost
from .traditions import Hindrance

SEASON_BY_SEASON_CITATION: Final = Citation(book=DE_BOOK, page=55, verified=True)
#: The most years that are planned season by season. The book has no limit; this
#: bounds how long working them out takes, and what one seat can have saved.
MOST_YEARS_BEFORE: Final = 150
#: The most seasons a checklist names one by one.
MOST_TOLD: Final = 12

#: Puts a character in the lesson, or gives them the book, that a plan of theirs
#: takes from the saga.
type Placing = Callable[[RuleContext, SeasonPlan], RuleContext]
#: What a character has read, by `_work_of` each.
type _Read = dict[tuple[object, ...], list[Book]]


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
    #: What keeps them from doing as planned, which then gives them nothing.
    stops: Hindrance | WorkShort | None = None
    #: What their storyguide is still to say of it, and so far gives them nothing.
    awaits: Hindrance | None = None
    #: How much experience something they hold took from it, in a sentence; empty
    #: for none.
    fewer: str = ""

    @property
    def is_from_master(self) -> bool:
        """Whether their master gave them it, and something came of it."""
        return not self.is_wasted and is_from_master(
            self.plan, self.activity, self.context.lesson
        )

    @property
    def is_wasted(self) -> bool:
        """Whether nothing came of what was planned, or had come of it once it was
        lived."""
        plan = self.plan
        return bool(self.problem or (plan and plan.applied and plan.missed))

    @property
    def is_typed(self) -> bool:
        """Whether whoever reads the plan reads all they learnt from."""
        return self.plan is not None and bool(
            self.plan.typed_teacher or self.plan.typed_book
        )

    @property
    def problem(self) -> str:
        """Why it gave them nothing of what was planned, for whoever may read the
        teacher or the book they learn from; empty if it did."""
        found = self.stops or self.awaits
        return found.words if found else ""

    def told(self, *, knows_source: bool) -> str:
        """`problem` for somebody who may, or may not, read those."""
        found = self.stops or self.awaits
        if isinstance(found, Hindrance):
            return found.told(knows_source=knows_source)
        return self.problem

    def told_fewer(self, *, knows_source: bool) -> str:
        """`fewer` for somebody who may, or may not, read those. Nobody is told it of
        a lesson whose teacher is deleted, as who could read them isn't known."""
        kept = self.plan is not None and self.plan.gains_kept is not None
        return self.fewer if knows_source and not kept else ""


def broken_seasons(seasons: Iterable[SeasonBefore]) -> tuple[BrokenSeason, ...]:
    """Each that gives nothing of what was planned, in words for anyone who reads
    the character, whether or not they read the teacher or the book."""
    return tuple(
        BrokenSeason(each.season, each.told(knows_source=each.is_typed))
        for each in seasons
        if each.problem
    )


def with_spent(
    context: RuleContext,
    seasons: Iterable[SeasonBefore],
    knows: Callable[[SeasonBefore], bool] = lambda each: each.is_typed,
) -> RuleContext:
    """`context` with what a check of their creation says of their `seasons`, to
    someone who `knows` the teacher of those and of no others."""
    seasons = [*seasons]
    context = replace(context, broken_seasons=broken_seasons(seasons))
    lived = any(each.plan and each.plan.applied for each in seasons)
    if lived or not seasons or not _is_unopened(context):
        return context
    opens = next((each for each in seasons if _opens_arts(each)), None)
    opening = ArtsOpening(master=None)
    if opens is not None:
        opening, lesson = ArtsOpening(master=""), opens.context.lesson
        if lesson is not None and knows(opens):
            master = lesson.teacher.context.character.name or UNNAMED
            opening = ArtsOpening(master, deficiencies(context, lesson))
    return replace(context, arts_opening=opening)


def _opens_arts(done: SeasonBefore) -> bool:
    doing = done.activity
    return bool(
        doing
        and doing.name == "opening_the_arts"
        and doing.is_taken
        and not done.is_wasted
    )


def check_opening(context: RuleContext) -> Check | None:
    """That no season opens their Arts, or the Deficiencies that opening them leaves
    and they don't hold yet (DE p. 270)."""
    opening, stage = context.arts_opening, apprenticeship_stage(context)
    if opening is None or stage is None:
        return None
    mark: Mark = "✘"
    words = "No season opens their Arts."
    if opening.master is not None:
        low = [each.capitalize() for each in opening.below_five]
        if not low:
            return None
        mark = "☞"
        words = (
            f"{opening.master} was below {LEAST_TO_OPEN} in {joined(low)} when "
            f"{context.character.name or UNNAMED}'s Arts were opened: "
            f"{', '.join(f'Deficient {each}' for each in low)}."
        )
    return Check(
        step=stage.label(),
        mark=mark,
        words=words,
        citation=OPENING_CITATION,
        stage=stage.id,
    )


def check_seasons(context: RuleContext) -> tuple[Check, ...]:
    """What stands in the way of the seasons they spend before play; nothing if they
    are all spent as planned, or none is planned one by one."""
    start, born = context.character.seasons_start_age, context.character.year_of_birth
    if start is None:
        return ()
    if wrong := uncountable_before(context):
        return (_wrong(wrong),)
    if born is None:
        return (_wrong("Their year of birth says which seasons they have."),)
    checks: list[Check] = []
    if not may_start_at(context, start):
        checks.append(_wrong(f"No step of their life begins at age {start} now."))
    for each in context.broken_seasons[:MOST_TOLD]:
        when = f"{each.season.year} {each.season.season}"
        stage = step_at(context, each.season.year - born)
        checks.append(_wrong(f"{when}: {each.words}", stage))
    more = len(context.broken_seasons[MOST_TOLD:])
    if more:
        checks.append(_wrong(f"{count(more, 'more season')} can't be spent so."))
    return tuple(checks)


def _wrong(words: str, stage: CreationStage | None = None) -> Check:
    return Check(
        step=stage.label() if stage else "Season by season",
        mark="✘",
        words=words,
        citation=SEASON_BY_SEASON_CITATION,
        stage=stage.id if stage else "",
    )


def seasons_begin(context: RuleContext) -> SeasonYear | None:
    """The first season planned before play; None if none is, or their year of birth
    isn't known."""
    who = context.character
    if who.seasons_start_age is None or who.year_of_birth is None:
        return None
    return SeasonYear("Spring", who.year_of_birth + who.seasons_start_age)


def uncountable_before(context: RuleContext) -> str:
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
    the character in `context` spends them by `plans`. Once those are lived, it is
    each they had, and what it gave them."""
    plans = [*plans]
    if any(each.applied for each in plans):
        yield from _lived(context, plans)
        return
    season, now = seasons_begin(context), season_of(context.saga.date)
    if season is None or uncountable_before(context):
        return
    planned = {SeasonYear(each.season, each.year): each for each in plans}
    usual = _spend(context, planned, placing, season, None)
    if (weak := weak_years(context)) is None:
        yield from usual
        return
    gave = (e for e in usual if e.is_from_master and any(gain.xp for gain in e.gains))
    weak = replace(weak, lessons=frozenset(each.season for each in gave))
    done = [*_spend(context, planned, placing, season, weak)]
    if (short := weak.short(now)) > 0:
        done = [*_spend(context, planned, placing, season, weak.again(short))]
    yield from done


def _spend(
    context: RuleContext,
    planned: Mapping[SeasonYear, SeasonPlan],
    placing: Placing,
    season: SeasonYear,
    weak: WeakYears | None,
) -> Iterator[SeasonBefore]:
    now = season_of(context.saga.date)
    character = replace(context.character, play_state="In Play")
    unopened = _is_unopened(context)
    spent: list[SeasonPlan] = []
    read: _Read = {}
    while order_of(season) < order_of(now):
        if spent and spent[0].year != season.year:
            spent = []
        then = replace(
            context,
            saga=replace(context.saga, date=first_morning(season)),
            character=character,
            aura=NO_AURA,
            arts_unopened=unopened,
            fewer_levels=weak.fewer_levels(season) if weak else None,
        )
        then = within_year(then, season, spent)
        plan = planned.get(season)
        done = _spent(then, season, plan, placing, spent, read)
        if weak:
            done = _with_less(done, weak)
        yield done
        book = done.context.reading.book if done.context.reading else None
        if book and not done.problem:
            read.setdefault(_work_of(book), []).append(book)
        if done.activity:
            over = as_history(done, character.id)
            spent.append(over)
            character = with_season(character, over)
            unopened = unopened and not _opens_arts(done)
        season = next_season(season)


def _with_less(done: SeasonBefore, weak: WeakYears) -> SeasonBefore:
    """`done` without what a weak parens takes from it."""
    if done.activity is None or done.problem:
        return done
    if done.activity.spells and done.activity.is_taken:
        weak.taught_spells(done.context, done.activity)
        return done
    left = weak.less(done.season, done.gains)
    fewer = sum(each.xp for each in done.gains) - sum(each.xp for each in left)
    words = f"{weak.because}: {fewer} less experience." if fewer else ""
    return replace(done, gains=left, fewer=words)


def _is_unopened(context: RuleContext) -> bool:
    """Whether they begin their seasons as an apprentice whose Arts are to be opened
    in one of them (DE p. 270)."""
    stage = apprenticeship_stage(context)
    magus = context.character.type == "magus"
    return magus and stage is not None and is_by_seasons(context, stage)


def _lived(context: RuleContext, plans: Iterable[SeasonPlan]) -> Iterator[SeasonBefore]:
    over = (
        (SeasonYear(each.season, each.year), each) for each in plans if each.applied
    )
    for season, plan in sorted(over, key=lambda each: order_of(each[0])):
        then = replace(context.saga, date=first_morning(season))
        yield SeasonBefore(
            season=season,
            context=replace(context, saga=then, aura=NO_AURA),
            plan=plan,
            activity=plan.activity,
            gains=plan.gains,
        )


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
    return replace(
        plan,
        applied=True,
        missed=bool(done.problem),
        gains=done.gains,
        gains_kept=None,
    )


def _spent(
    context: RuleContext,
    season: SeasonYear,
    plan: SeasonPlan | None,
    placing: Placing,
    spent: list[SeasonPlan],
    read: _Read,
) -> SeasonBefore:
    doing = plan.activity if plan else None
    if plan is None or doing is None:
        doing = default_activity(_before_any_master(context))
        gains = season_gains(context, doing) if doing else ()
        return SeasonBefore(
            season=season, context=context, plan=None, activity=doing, gains=gains
        )
    context = _with_source(context, plan, placing, read)
    lost = time_lost(context.character, season, plan.days_away)
    stops = (
        typed_book_hindrance(context, plan)
        or insight_hindrance(context, doing)
        or season_hindrance(context, doing, lost)
    )
    if plan.gains_kept is not None and stops is NO_LESSON:
        stops = None
    if stops is None and not plan.work_excused:
        others = [
            each.activity
            for each in spent
            if each.activity and not each.missed and not each.work_excused
        ]
        stops = too_little_work(context, season.year, doing, others=others)
    awaits = None if stops else unsettled(context, doing)
    gains = plan.gains_kept
    if gains is None or stops or awaits:
        gains = () if stops or awaits else season_gains(context, doing, lost)
    return SeasonBefore(
        season=season,
        context=context,
        plan=plan,
        activity=doing,
        gains=gains,
        stops=stops,
        awaits=awaits,
    )


def _before_any_master(context: RuleContext) -> RuleContext:
    """One who is no apprentice yet does by default what anyone else would."""
    who, begun = context.character, context.character.apprenticed_at
    if who.type != "magus" or who.year_of_birth is None or begun is None:
        return context
    if context.year >= who.year_of_birth + begun:
        return context
    return replace(context, character=replace(who, type="companion"))


def _with_source(
    context: RuleContext, plan: SeasonPlan, placing: Placing, read: _Read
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
    alike = read.get(_work_of(reading.book), ())
    before = any(is_same_work(each, reading.book) for each in alike)
    return replace(context, reading=replace(reading, read_before=before))


def is_same_work(one: Book, other: Book) -> bool:
    """As `is_same_text`, where a typed book, which has no id, is known by its
    title alone: nobody says who wrote it."""
    if one.id and other.id:
        return is_same_text(one, other)
    return _work_of(one) == _work_of(other)


def _work_of(book: Book) -> tuple[object, ...]:
    """What every copy of one work has the same, typed or not."""
    return book.kind, book.title.casefold()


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
    hermetic = doing.name in HERMETIC_LESSONS
    given: ActivityName = "teaching" if doing.name == "taught" else "training"
    teaching = context.catalog.teaching()
    exposed: tuple[PlanSubject, ...] = ()
    if (hermetic or given == "teaching") and teaching is not None:
        exposed = (PlanSubject(ability_id=teaching.id),)
    who = context.character if hermetic else _typed_person(context, doing, typed)
    teacher = replace(
        context,
        # Of one who opened Arts or taught spells, all that counts is typed.
        character=replace(who, name=typed.name) if hermetic else who,
        improved_this_year=frozenset(),
        season_quality=None,
        limit_lifted=False,
        lacks_parma=not typed.has_parma,
    )
    return Lesson(
        season=SeasonYear(plan.season, plan.year),
        teacher=InLesson(context=teacher),
        activity=replace(doing, exposure=exposed)
        if hermetic
        else Activity(name=given, subjects=doing.subjects, exposure=exposed),
        parma_covers_students=True,
        students=(),
        great_communication=max((typed.communication or 0) - MOST_CHARACTERISTIC, 0),
        typed=typed,
        by_master=is_master(context, doing, typed),
    )


def is_odd_teaching(
    context: RuleContext, doing: Activity, typed: TypedTeacher | None
) -> bool:
    """Whether a typed teacher of Teaching itself has two scores in it."""
    teaching = context.catalog.teaching()
    if typed is None or typed.teaching is None or teaching is None:
        return False
    taught = {each.ability_id for each in doing.subjects}
    return teaching.id in taught and typed.teaching != typed.score


def _typed_person(
    context: RuleContext, doing: Activity, typed: TypedTeacher
) -> Character:
    subject, score = doing.subjects[0], typed.score or 0
    scores = {
        held.key: 1
        for held in context.character.abilities
        if held.xp and is_language(context, held.id)
    }
    teaching = context.catalog.teaching()
    if teaching is not None and typed.teaching is not None:
        scores[AbilityKey(teaching.id, "")] = typed.teaching
    arts: tuple[ArtXp, ...] = ()
    if subject.art is not None:
        arts = (ArtXp(art=subject.art, xp=xp_for_score(score, ART_STEP)),)
    if typed.has_parma:
        scores |= {
            AbilityKey(each.id, ""): 1
            for each in context.catalog.entries.values()
            if isinstance(each, Ability) and each.protects_from_the_gift
        }
    if subject.ability_id is not None:
        scores[AbilityKey(subject.ability_id, subject.detail)] = score
    return Character(
        id="",
        name=typed.name,
        play_state="In Play",
        communication=min(typed.communication or 0, MOST_CHARACTERISTIC),
        arts=arts,
        abilities=tuple(
            AbilityXp(
                id=each.ability_id,
                detail=each.detail,
                xp=xp_for_score(has, ABILITY_STEP),
            )
            for each, has in scores.items()
        ),
    )
