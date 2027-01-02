"""The seasons a character In Creation spends before play, worked out with the
teachers, books and churches the saga has for them (DE p. 55).

What a season may come from is only what whoever plays the character may read. For
one nobody plays it is what every player may, or their storyguide if they are
private. So everyone who reads the character is told the same of it, and of nothing
hidden. Their parens alone may teach them unread, and what that gives is told as a
total without its parts.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace

from ..calendarium import SeasonYear, order_of
from ..records import UNNAMED, Activity, Book, Character, PlanGain, SeasonPlan
from ..rules import (
    NO_AURA,
    ActingAura,
    InLesson,
    Lesson,
    RuleContext,
    SeasonBefore,
    ThrownForVis,
    as_history,
    as_lowered,
    season_gains,
    seasons_before,
    teacher_hindrance,
    uncountable_before,
    with_season,
    with_spent,
    without_season,
)
from ..seats import TABLE, Viewer, can_read, seen
from ..store import SagaReads
from .command import Change, Refusal
from .lessons import lessons_giving
from .place_auras import church_quality, season_aura
from .reading import OpenBook, books_had, open_book


def reader_of(who: Character) -> Viewer:
    """Whoever plays them. For one nobody plays, the players, or their storyguide
    if no player reads them."""
    if who.owner:
        return Viewer(who.owner, "player")
    if can_read(TABLE, who):
        return TABLE
    return Viewer(who.storyguide_id, "storyguide")


@dataclass(frozen=True, slots=True, kw_only=True)
class ParensThen:
    """An apprentice's parens, as they were in each season before play."""

    #: As they are apart from any season below.
    now: Character
    #: As they were in the years somebody lowered their scores for.
    lowered: Mapping[int, Character] = field(default_factory=dict[int, Character])
    #: As they were when each of their own seasons began, first season first.
    by_season: tuple[tuple[SeasonYear, Character], ...] = ()
    #: Why they can't teach this apprentice in each season they spend otherwise.
    busy: Mapping[SeasonYear, str] = field(default_factory=dict[SeasonYear, str])

    def at(self, season: SeasonYear) -> Character:
        """As they were then, if their seasons reach back so far."""
        if not self.by_season or order_of(season) < order_of(self.by_season[0][0]):
            return self.lowered.get(season.year, self.now)
        later = (
            who for each, who in self.by_season if order_of(each) >= order_of(season)
        )
        return next(later, self.now)


@dataclass(slots=True)
class KnownSources:
    """What one character may learn from that was read already. It reads no saga, so
    only what was asked of the `SourcesBefore` it is of may be asked of it."""

    #: The character as creation has them, before any season.
    context: RuleContext
    _books: dict[str, OpenBook | None] = field(
        default_factory=dict[str, OpenBook | None]
    )
    _people: dict[str, Character | None] = field(
        default_factory=dict[str, Character | None]
    )
    _churches: dict[str, int | None] = field(default_factory=dict[str, int | None])
    _auras: dict[str, ActingAura] = field(default_factory=dict[str, ActingAura])
    _parens: dict[str, ParensThen | None] = field(
        default_factory=dict[str, ParensThen | None]
    )
    #: Whom they teach in each season an apprentice's plan has them give a lesson.
    _pupils: dict[SeasonYear, Character] = field(
        default_factory=dict[SeasonYear, Character]
    )

    def church(self, place_id: str | None) -> int | None:
        """What a season of Worship there is worth; None if it is nothing."""
        return None if place_id is None else self._churches[place_id]

    def aura(self, place_id: str | None) -> ActingAura:
        """The aura of a season there, as far as whoever plays them knows."""
        return NO_AURA if place_id is None else self._auras[place_id]

    def place(self, context: RuleContext, plan: SeasonPlan) -> RuleContext:
        doing = plan.activity
        quality = plan.source_quality
        if doing and doing.name == "worship":
            quality = self.church(plan.place_id)
        context = replace(
            context, season_quality=quality, limit_lifted=plan.limit_lifted
        )
        if doing and doing.studies_vis:
            die = plan.stress_die
            return replace(
                context,
                aura=self.aura(plan.place_id),
                vis_uncounted=True,
                vis_die=None
                if die is None
                else ThrownForVis(result=die, botched=plan.botched),
            )
        if doing and doing.is_taken:
            return replace(context, lesson=self._lesson(context, plan, doing))
        if doing and doing.is_given:
            return replace(context, lesson=self._given(context, plan, doing))
        if doing and doing.is_reading and (book := self._book(plan.book_id)):
            season = SeasonYear(plan.season, plan.year)
            read = book.reading(season, shared=plan.book_shared)
            return replace(context, reading=read)
        return context

    def _lesson(
        self, context: RuleContext, plan: SeasonPlan, taken: Activity
    ) -> Lesson | None:
        """With them alone in it, from their parens as they were that season or
        anyone else as they are today."""
        season = SeasonYear(plan.season, plan.year)
        teacher = self._teacher(plan.teacher_id, season)
        if teacher is None or teacher.id == context.character.id:
            return None
        teaches = RuleContext(
            saga=context.saga, character=teacher, aura=NO_AURA, catalog=context.catalog
        )
        given = [*lessons_giving(teaches, taken)]
        able = (each for each in given if not teacher_hindrance(teaches, each))
        lesson = next(able, given[0] if given else None)
        parens = self._parens_then(plan.teacher_id)
        return lesson and Lesson(
            season=season,
            teacher=InLesson(context=teaches),
            activity=lesson,
            parma_covers_students=True,
            students=(),
            teacher_busy=parens.busy.get(season, "") if parens else "",
            by_master=parens is not None,
        )

    def _given(
        self, context: RuleContext, plan: SeasonPlan, given: Activity
    ) -> Lesson | None:
        """The lesson they give an apprentice of theirs by `plan`, one of
        `lessons_given`."""
        pupil = self._pupils.get(SeasonYear(plan.season, plan.year))
        return pupil and Lesson(
            season=SeasonYear(plan.season, plan.year),
            teacher=InLesson(context=context),
            activity=given,
            parma_covers_students=True,
            students=(InLesson(context=replace(context, character=pupil)),),
        )

    def _teacher(
        self, character_id: str | None, season: SeasonYear
    ) -> Character | None:
        parens = self._parens_then(character_id)
        return parens.at(season) if parens else self._person(character_id)

    def _parens_then(self, character_id: str | None) -> ParensThen | None:
        """None for anyone but their parens."""
        return None if character_id is None else self._parens[character_id]

    def _person(self, character_id: str | None) -> Character | None:
        return None if character_id is None else self._people[character_id]

    def _book(self, book_id: str | None) -> OpenBook | None:
        return None if book_id is None else self._books[book_id]


@dataclass(slots=True, kw_only=True)
class SourcesBefore(KnownSources):
    """What the saga has for one character to learn from, each thing read once for
    all their seasons. For use within a snapshot."""

    saga: SagaReads
    #: Who has to know of each of them.
    reader: Viewer
    #: Whose seasons are being worked out for these, so that two who are each
    #: other's parens don't go on for ever.
    asking: frozenset[str] = frozenset()
    _had: dict[str, Book] | None = field(init=False, default=None)

    def known(self) -> KnownSources:
        """What was asked for so far, for after the snapshot."""
        return KnownSources(
            self.context,
            {**self._books},
            {**self._people},
            {**self._churches},
            {**self._auras},
            {**self._parens},
            {**self._pupils},
        )

    def planned(self) -> list[SeasonPlan]:
        """Their plans, and the lessons that their apprentices' plans have them
        give in any other season."""
        who = self.context.character
        mine = plans_before(self.saga, who.id)
        if who.play_state != "In Creation" or any(each.applied for each in mine):
            return mine
        spent = {SeasonYear(each.season, each.year): each for each in mine}
        for filius, plan in lessons_given(self.saga, who, self.reader):
            season = SeasonYear(plan.season, plan.year)
            assert plan.activity is not None
            lesson = next(lessons_giving(self.context, plan.activity), None)
            if lesson is None or season in spent:
                continue
            self._pupils[season] = filius
            spent[season] = SeasonPlan(
                id="",
                character_id=who.id,
                year=plan.year,
                season=plan.season,
                activity=lesson,
            )
        return [*spent.values()]

    def people(self, season: SeasonYear) -> tuple[Character, ...]:
        """Everyone who may have taught them that season, their parens as they were
        then whether or not they may be read."""
        found = (
            self._teacher(each.record.id, season) for each in self.saga.find(Character)
        )
        mine = self.context.character.id
        return tuple(each for each in found if each and each.id != mine)

    def has_book(self, book_id: str) -> bool:
        return self._book(book_id) is not None

    def church(self, place_id: str | None) -> int | None:
        if place_id is not None and place_id not in self._churches:
            self._churches[place_id] = church_quality(place_id, self.saga, self.reader)
        return KnownSources.church(self, place_id)

    def aura(self, place_id: str | None) -> ActingAura:
        if place_id is not None and place_id not in self._auras:
            self._auras[place_id] = season_aura(place_id, self.saga, self.reader)
        return KnownSources.aura(self, place_id)

    def _person(self, character_id: str | None) -> Character | None:
        if character_id is not None and character_id not in self._people:
            found = seen(self.reader, self.saga, character_id)
            who = found.record if found else None
            self._people[character_id] = (
                who
                if isinstance(who, Character) and who.play_state != "In Creation"
                else None
            )
        return KnownSources._person(self, character_id)

    def _parens_then(self, character_id: str | None) -> ParensThen | None:
        if character_id is not None and character_id not in self._parens:
            self._parens[character_id] = self._grown(character_id)
        return KnownSources._parens_then(self, character_id)

    def _grown(self, character_id: str) -> ParensThen | None:
        """Their parens is known to teach them whoever reads it: what a hidden one
        gives is told as a total alone."""
        mine = self.saga.get(Character, self.context.character.id).record
        if character_id != mine.parens_id or character_id in self.asking:
            return None
        who = self.saga.get(Character, character_id).record
        now = replace(who, play_state="In Play") if is_being_made(who) else who
        today = replace(self.context, character=now)
        lowered = {each.year: as_lowered(today, each) for each in who.scores_then}
        if lived := as_lived(self.saga, now):
            return ParensThen(now=now, lowered=lowered, by_season=lived)
        if now is who:
            return ParensThen(now=now, lowered=lowered)
        sources = sources_of_parens(self, who)
        spent = [*seasons_before(sources.context, sources.planned(), sources.place)]
        return ParensThen(
            now=now,
            by_season=tuple((each.season, each.context.character) for each in spent),
            busy={
                each.season: why
                for each in spent
                if (why := sources.busy(each, mine.id))
            },
        )

    def busy(self, spent: SeasonBefore, filius_id: str) -> str:
        """Why a season of theirs can't go to teaching that apprentice; empty if it
        does or can."""
        name = self.context.character.name or UNNAMED
        if spent.plan is None:
            return ""
        pupil = self._pupils.get(spent.season)
        if pupil is None or pupil.id != filius_id:
            return f"{name} already has a plan for {spent.season}."
        return f"{name} can't teach it: {spent.stops.words}" if spent.stops else ""

    def _book(self, book_id: str | None) -> OpenBook | None:
        if book_id is not None and book_id not in self._books:
            self._books[book_id] = self._open(book_id)
        return KnownSources._book(self, book_id)

    def _open(self, book_id: str) -> OpenBook | None:
        if seen(self.reader, self.saga, book_id) is None:
            return None
        if self._had is None:
            had = books_had(self.saga, self.context.character.id)
            self._had = {each.id: each for each in had}
        if book_id not in self._had:
            return None
        # `seasons_before` says what they have read before.
        book = open_book(self.saga, self.context, self._had[book_id])
        author = book.author and self._person(book.author.character.id)
        return replace(
            book,
            author=book.author if author else None,
            others=tuple(
                each for each in book.others if self._person(each.character_id)
            ),
        )


def sources_for(
    saga: SagaReads, context: RuleContext, reader: Viewer | None = None
) -> SourcesBefore:
    """What the saga has for the character in `context` to learn from, where a
    `reader` stands for `reader_of` them if the context holds only part of who they
    are."""
    return SourcesBefore(
        context, saga=saga, reader=reader or reader_of(context.character)
    )


def sources_of_parens(asked: SourcesBefore, parens: Character) -> SourcesBefore:
    """What the saga has for the `parens` of whoever `asked` is for."""
    context = RuleContext(
        saga=asked.context.saga,
        character=parens,
        aura=NO_AURA,
        catalog=asked.context.catalog,
    )
    return SourcesBefore(
        context,
        saga=asked.saga,
        reader=reader_of(parens),
        asking=asked.asking | {asked.context.character.id},
    )


def plans_before(saga: SagaReads, character_id: str) -> list[SeasonPlan]:
    return [each.record for each in saga.season_plans(character_id=character_id)]


def lessons_given(
    saga: SagaReads, parens: Character, reader: Viewer
) -> Iterator[tuple[Character, SeasonPlan]]:
    """Each season before play that an apprentice of theirs spends in a lesson of
    theirs, whether or not they learn from it, with the apprentice, first season
    first. One whom the `reader` can't read is left out, as it would tell of
    them."""
    for plan in (each.record for each in saga.season_plans(teacher_id=parens.id)):
        if plan.activity is None or not plan.activity.is_taken:
            continue
        found = seen(reader, saga, plan.character_id)
        filius = found.record if found else None
        if not isinstance(filius, Character):
            continue
        held = saga.get(Character, filius.id).record
        if held.parens_id == parens.id and (plan.applied or _has_come_to(held, plan)):
            yield filius, plan


def _has_come_to(who: Character, plan: SeasonPlan) -> bool:
    """Whether it is for a season since those `who` has planned one by one began."""
    start, born = who.seasons_start_age, who.year_of_birth
    return start is not None and born is not None and plan.year >= born + start


def is_being_made(who: Character) -> bool:
    return who.play_state == "In Creation"


def is_others_to_plan(parens: Character, viewer: Viewer) -> bool:
    """Whether a lesson from that parens takes a season of theirs that `viewer`
    doesn't plan."""
    return is_being_made(parens) and viewer.standing(parens) == "anyone"


def as_lived(
    saga: SagaReads, who: Character
) -> tuple[tuple[SeasonYear, Character], ...]:
    """`who` as they were when each season they have lived began: as today, without
    what it and those after it gave them."""
    then: list[tuple[SeasonYear, Character]] = []
    for plan in reversed(plans_before(saga, who.id)):
        if plan.applied:
            who = without_season(who, plan)
            then.append((SeasonYear(plan.season, plan.year), who))
    return tuple(reversed(then))


def replay(
    saga: SagaReads,
    context: RuleContext,
    plans: Iterable[SeasonPlan] | None = None,
    reader: Viewer | None = None,
) -> Iterator[SeasonBefore]:
    """Each season before play of the character in `context`, by `plans`, or by
    those the saga has. For use within a snapshot."""
    sources = sources_for(saga, context, reader)
    if plans is None:
        plans = sources.planned()
    return seasons_before(context, plans, sources.place)


def with_seasons(saga: SagaReads, context: RuleContext, who: Character) -> RuleContext:
    """`context`, which holds what may be told of `who`, with what stands in the way
    of their seasons before play, for a check of their creation."""
    if context.character.seasons_start_age is None:
        return context
    with saga.snapshot():
        spent = replay(saga, context, reader=reader_of(who))
        return with_spent(context, spent)


def gains_to_keep(
    saga: SagaReads, context: RuleContext, parens_id: str
) -> dict[str, tuple[PlanGain, ...]]:
    """What each lesson from that parens gives the apprentice in `context`, by its
    plan's id, before anything they hold takes from it. One that can't be given is
    left out. For use within a snapshot."""
    return {
        done.plan.id: season_gains(done.context, done.activity)
        for done in replay(saga, context)
        if done.plan
        and done.activity
        and not done.plan.applied
        and done.plan.teacher_id == parens_id
        and not done.problem
    }


def make_history(change: Change, context: RuleContext) -> None:
    """Give the character in `context` what their seasons before play did, and keep
    each of them as a season that is over."""
    who = context.character
    plans = plans_before(change.saga, who.id)
    if who.seasons_start_age is None or any(each.applied for each in plans):
        return
    if who.year_of_birth is None or uncountable_before(context):
        raise Refusal("Their seasons can't be counted.")
    spent = [*replay(change.saga, context)]
    kept: set[str] = set()
    for done in spent:
        if done.activity is None:
            continue
        over = as_history(done, who.id)
        who = with_season(who, over)
        if over.id:
            kept.add(over.id)
            change.write.put(over)
        else:
            change.write.create(over)
    for each in plans:
        if each.id not in kept:
            change.write.delete(SeasonPlan, each.id)
    change.write.put(who)
