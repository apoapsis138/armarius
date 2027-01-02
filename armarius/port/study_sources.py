"""All that somebody could learn one Art or Ability from in a season, the best
first (DE pp. 376-378).

Pattern: Strategy. Each function in `_SOURCES` offers one sort of source, and a
season asks them all. What each offers is what Plan Season would save, judged as
that is, and is read from no more than whoever plans may read.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear
from ..catalog import Catalog
from ..commands import (
    AskForLesson,
    OpenBook,
    PlanSeason,
    Refusal,
    books_had,
    opened,
    season_aura,
)
from ..commands.foresight import ToCome
from ..commands.season_plans import home_place
from ..commands.season_work import when
from ..records import (
    FORMS,
    MOST_REQUESTS,
    TECHNIQUES,
    Activity,
    Book,
    Place,
    PlanSubject,
    SeasonPlan,
    VisLot,
    VisPawns,
)
from ..rules import (
    LIKELY,
    ActingAura,
    Lesson,
    RuleContext,
    as_taken,
    insight_picks,
    is_same_text,
    pawns_in_words,
    pawns_to_study,
    practice_quality,
    season_gains,
    time_lost,
    vis_in_order,
)
from ..rules.auras import aura_on_magic
from ..seats import Viewer, seen
from ..store import SagaReads
from .lesson_questions import planned_for_both
from .lessons import CouldGive, CouldTeach, JoinableLesson, Lessons, read_lessons
from .reveals import Exposed, agreed_by_lessons
from .season_questions import Doing, as_planned
from .subject import Subject


@dataclass(frozen=True, slots=True, kw_only=True)
class Learner:
    """Whoever is to learn something, and all they may learn it from as whoever
    plans for them may read it. No saga is read for what is asked of it."""

    viewer: Viewer
    found: Subject
    subject: PlanSubject
    #: All of theirs, and one for each lesson they wait to hear about.
    plans: tuple[SeasonPlan, ...]
    lessons: Lessons
    books: tuple[OpenBook, ...]
    #: Where a new plan of theirs is, and the aura of each Place there is.
    home: str | None
    auras: Mapping[str, ActingAura]

    @property
    def insight(self) -> Activity | None:
        """What they last picked other Arts beside, or are to."""
        return next(
            (
                each.activity
                for each in reversed(self.plans)
                if each.activity
                and each.activity.secondary_insight_arts
                and each.activity.subjects[0].key == self.subject.key
            ),
            None,
        )


def read_learner(
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    found: Subject,
    plans: tuple[SeasonPlan, ...],
    subject: PlanSubject,
) -> Learner:
    who = found.character
    with saga.snapshot():
        lessons = read_lessons(saga, viewer, who.id, catalog)
        assert lessons is not None
        had = [
            each
            for each in books_had(saga, who.id)
            if each.subject.key == subject.key and seen(viewer, saga, each.id)
        ]
        had.sort(key=lambda each: (each.title.casefold(), each.id))
        return Learner(
            viewer=viewer,
            found=found,
            subject=subject,
            plans=plans,
            lessons=lessons,
            books=opened(saga, found.context, had),
            home=home_place(viewer, saga, who),
            auras={
                each.record.id: season_aura(each.record.id, saga, viewer)
                for each in saga.find(Place)
            },
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Source:
    """What one source would give them in one season."""

    #: The same for the same source in any season.
    key: str
    label: str
    #: What is said of it beside its name: "Summa, Level 14".
    of: str
    #: The experience in what they are to learn, never none.
    xp: int
    command: PlanSeason | AskForLesson
    #: The season as it would be saved, and as it leaves them.
    plan: SeasonPlan
    coming: ToCome
    exposes: Exposed
    #: What its teacher is to be planned to give, if they are planned too.
    teaches: SeasonPlan | None = None
    #: Whether it picks Arts for them that nobody has chosen yet.
    picks_arts: bool = False

    @property
    def is_asked(self) -> bool:
        return isinstance(self.command, AskForLesson)


@dataclass(frozen=True, slots=True, kw_only=True)
class InSeason:
    """A season with nothing planned, and its learner as those before it leave
    them."""

    learner: Learner
    season: SeasonYear
    context: RuleContext
    #: What is to be planned for the seasons before it.
    before: tuple[Source, ...]
    #: The raw vis that seasons planned already after it are to use.
    kept: tuple[VisPawns, ...] = ()

    @property
    def plans(self) -> tuple[SeasonPlan, ...]:
        return (*self.learner.plans, *(each.plan for each in self.before))

    @property
    def lessons(self) -> Lessons:
        return replace(self.learner.lessons, context=self.context, plans=self.plans)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Offer:
    """One source, before it is judged."""

    key: str
    label: str
    of: Callable[[RuleContext], str]
    doing: Doing
    #: Whether its teacher is only to be asked for it.
    asks: bool = False


def sources_in(at: InSeason) -> tuple[Source, ...]:
    """Everything they could learn it from that season, the most experience first
    and then in the order of `_SOURCES`."""
    found = [
        made
        for offers in _SOURCES
        for each in offers(at)
        if (made := _judged(at, each))
    ]
    return tuple(sorted(found, key=lambda each: -each.xp))


def _judged(at: InSeason, offer: _Offer) -> Source | None:
    """It as a source for that season; None if that couldn't be planned, or would
    teach them none of what they are to learn."""
    learner, doing = at.learner, offer.doing
    assert doing.activity is not None
    activity, picks_arts = _with_insight(at, doing.activity)
    command = PlanSeason(
        actor=learner.found.actor,
        read=learner.found.read,
        character_id=learner.found.character.id,
        season=at.season,
        activity=activity,
        book_id=doing.book_id,
        teacher_id=doing.teacher_id,
        teaches=doing.teaches,
    )
    # Saved without the Place, which may be one that whoever plans can't read.
    at_home = replace(command, place_id=None if activity.is_taken else learner.home)
    now = learner.found.context

    def around(plan: SeasonPlan, who: RuleContext = at.context) -> RuleContext:
        there = as_planned(who, plan, at.plans)
        return doing.around(there, when(plan), plan.place_id, shared=plan.book_shared)

    def as_now(plan: SeasonPlan) -> RuleContext:
        return replace(around(plan, now), most_pawns=activity.pawns_of_vis or None)

    try:
        (plan, *_) = at_home.would_plan(at.context, at.plans, around)
        if at.context is not now:
            # A plan is saved only if they could carry it out as they are today.
            at_home.would_plan(now, at.plans, as_now)
    except Refusal:
        return None
    partner = doing.partner
    if partner and partner.why_not(partner.with_both(command)):
        return None
    there = around(plan)
    lost = time_lost(at.context.character, at.season, plan.days_away)
    gains = season_gains(there, activity, lost)
    xp = sum(each.xp for each in gains if each.subject.key == learner.subject.key)
    if xp <= 0:
        return None
    exposes = doing.exposes(at.season, plan.place_id)
    part = replace(command, agreed=agreed_by_lessons([exposes]))
    asked = AskForLesson(
        actor=command.actor,
        character_id=command.character_id,
        teacher_id=doing.teacher_id or "",
        season=at.season,
        activity=activity,
    )
    return Source(
        key=offer.key,
        label=offer.label,
        of=offer.of(there),
        xp=xp,
        command=asked if offer.asks else partner.with_both(part) if partner else part,
        plan=plan,
        coming=ToCome(plan, activity, there),
        exposes=exposes,
        teaches=_teachers(at.season, doing),
        picks_arts=picks_arts,
    )


def _teachers(season: SeasonYear, doing: Doing) -> SeasonPlan | None:
    if doing.teaches is None or doing.teacher_id is None:
        return None
    return SeasonPlan(
        id="",
        character_id=doing.teacher_id,
        year=season.year,
        season=season.season,
        activity=doing.teaches,
    )


def _with_insight(at: InSeason, activity: Activity) -> tuple[Activity, bool]:
    """`activity`, with as many other Arts as they have to pick beside the one they
    study: those they picked last, or else the first in the book's order, and whether
    it took any of those."""
    picks = (
        insight_picks(at.context, activity.subjects[0])
        if activity.studies_art
        else None
    )
    if picks is None:
        return activity, False
    last = at.learner.insight
    had = last.secondary_insight_arts if last else ()
    others = FORMS if activity.subjects[0].art in TECHNIQUES else TECHNIQUES
    chosen = tuple(dict.fromkeys((*had, *others)))[: picks.most]
    return replace(activity, secondary_insight_arts=chosen), chosen != had


def _joining(at: InSeason) -> Iterator[_Offer]:
    lessons = at.lessons
    for each in lessons.joinable(at.season, at.learner.subject):
        lesson = lessons.to_join(each.teacher_id, each.activity, at.season)
        if each.places_left and lesson is not None:
            yield _joined(each, lesson, lessons.exposes(lesson, anew=False))


def _joined(found: JoinableLesson, lesson: Lesson, exposed: Exposed) -> _Offer:
    where = f" at {found.place}" if found.place else ""
    return _Offer(
        key=f"join {found.activity.name} {found.teacher_id}",
        label=_by(found.activity, found.teacher),
        of=lambda _: f"A lesson to join{where}",
        doing=Doing(
            activity=found.activity,
            teacher_id=found.teacher_id,
            lesson=lambda _season, _place: lesson,
            exposes=lambda _season, _place: exposed,
        ),
    )


def _by(activity: Activity, teacher: str) -> str:
    return f"{'Trained' if activity.name == 'trained' else 'Taught'} by {teacher}"


def _being_taught(at: InSeason) -> Iterator[_Offer]:
    """Each teacher whoever plans runs or plays too, who would be planned to give it,
    then each of somebody else's whom they may ask and who has nothing planned."""
    found = at.lessons.could_teach(at.season, at.learner.subject)
    for each in found:
        if each.is_open:
            yield from (_planning_both(at, each, could) for could in each.lessons)
    waiting = len(at.lessons.asked) + sum(one.is_asked for one in at.before)
    for each in found if waiting < MOST_REQUESTS else ():
        if each.may_be_asked and not each.their_season:
            yield from (_asking(at, each, x) for x in each.lessons if not x.waits)


def _planning_both(at: InSeason, who: CouldTeach, could: CouldGive) -> _Offer:
    gave = (one.teaches for one in at.before)
    first = tuple(e for e in gave if e and e.character_id == who.teacher_id)
    takes = as_taken(could.gives)
    return _Offer(
        key=f"plan {takes.name} {who.teacher_id}",
        label=_by(takes, who.teacher),
        of=lambda _: "A lesson planned for them both",
        doing=planned_for_both(
            at.lessons, at.learner.viewer, who.teacher_id, could.gives, first
        ),
    )


def _asking(at: InSeason, who: CouldTeach, could: CouldGive) -> _Offer:
    takes = as_taken(could.gives)
    given = at.lessons.to_plan(who.teacher_id, could.gives, at.season, None)
    # It is asked for alone, whoever they taught before.
    alone = replace(given, students=())
    return _Offer(
        key=f"ask {takes.name} {who.teacher_id}",
        label=_by(takes, who.teacher),
        of=lambda _: "A request to send",
        doing=Doing(
            activity=takes,
            teacher_id=who.teacher_id,
            lesson=lambda _season, _place: alone,
        ),
        asks=True,
    )


def _reading(at: InSeason) -> Iterator[_Offer]:
    learner = at.learner
    by_id = {each.book.id: each.book for each in learner.books}
    reads = [
        (one.plan, by_id[one.plan.book_id]) for one in at.before if one.plan.book_id
    ]
    for each in learner.books:
        book = each.book
        again = (plan for plan, read in reads if is_same_text(read, book))
        yield _Offer(
            key=f"reading {book.id}",
            label=f"Reading: {book.title}",
            of=_kind_of(book),
            doing=Doing(
                activity=Activity(name="reading", subjects=(learner.subject,)),
                book=replace(each, own=(*each.own, *again)),
            ),
        )


def _kind_of(book: Book) -> Callable[[RuleContext], str]:
    level = "" if book.level is None else f", Level {book.level}"
    return lambda _: f"{book.kind.capitalize()}{level}"


def _practising(at: InSeason) -> Iterator[_Offer]:
    subjects = (at.learner.subject,)
    if at.learner.subject.art is not None:
        return
    yield _Offer(
        key="practice",
        label="Practice",
        of=lambda there: f"Source Quality {practice_quality(there, subjects)}",
        doing=Doing(activity=Activity(name="practice", subjects=subjects)),
    )


def _studying_vis(at: InSeason) -> Iterator[_Offer]:
    """As many pawns as they need by then, of none that is known to be tainted:
    that is for somebody to choose."""
    art, context = at.learner.subject.art, at.context
    if art is None:
        return
    needs = pawns_to_study(context, art).total
    kept = Counter[str]()
    for each in at.kept:
        kept[each.lot_id] += each.pawns
    left: list[VisLot] = [
        replace(lot, pawns=free)
        for lot in vis_in_order(context.character.raw_vis, context.catalog)
        if lot.art == art
        and not lot.taint_known
        and (free := lot.pawns - kept[lot.id]) > 0
    ]
    vis, short = list[VisPawns](), needs
    for lot in left:
        if short:
            vis.append(VisPawns(lot_id=lot.id, pawns=min(lot.pawns, short)))
            short -= vis[-1].pawns
    if short:
        return
    yield _Offer(
        key="vis",
        label=f"Vis study: {pawns_in_words(needs)} of {art.capitalize()}",
        of=_die_and_aura,
        doing=Doing(
            activity=Activity(
                name="vis_study", subjects=(at.learner.subject,), vis=tuple(vis)
            ),
            auras=at.learner.auras,
        ),
    )


def _die_and_aura(there: RuleContext) -> str:
    """Of the aura that whoever plans knows of."""
    aura = sum(line.amount for line in aura_on_magic(there)[0])
    if not aura:
        return f"Die {LIKELY.result}"
    return f"Die {LIKELY.result} {'+' if aura > 0 else '-'} aura {abs(aura)}"


#: Each sort of source, in the order they are offered where they give as much.
_SOURCES: Final[tuple[Callable[[InSeason], Iterator[_Offer]], ...]] = (
    _joining,
    _being_taught,
    _reading,
    _practising,
    _studying_vis,
)
