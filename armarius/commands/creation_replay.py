"""The seasons a character In Creation spends before play, worked out with the
teachers, books and churches the saga has for them (DE p. 55).

What a season may come from is only what whoever plays the character may read. For
one nobody plays it is what every player may, or their storyguide if they are
private. So everyone who reads the character is told the same of it, and of nothing
hidden.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace

from ..calendarium import SeasonYear
from ..records import Activity, Character, SeasonPlan
from ..rules import (
    NO_AURA,
    InLesson,
    Lesson,
    RuleContext,
    SeasonBefore,
    as_history,
    broken_seasons,
    seasons_before,
    teacher_hindrance,
    uncountable_before,
    with_gains,
)
from ..seats import TABLE, Viewer, can_read, seen
from ..store import SagaReads
from .command import Change, Refusal
from .lessons import lessons_giving
from .place_auras import church_quality
from .reading import OpenBook, books_had, opened


def reader_of(who: Character) -> Viewer:
    """Whoever plays them. For one nobody plays, the players, or their storyguide
    if no player reads them."""
    if who.owner:
        return Viewer(who.owner, "player")
    if can_read(TABLE, who):
        return TABLE
    return Viewer(who.storyguide_id, "storyguide")


@dataclass(slots=True)
class SourcesBefore:
    """What the saga has for one character to learn from, each thing read once for
    all their seasons. Whatever was asked for stays known after the snapshot."""

    saga: SagaReads
    #: The character as creation has them, before any season.
    context: RuleContext
    #: Who has to know of each of them.
    reader: Viewer
    _books: dict[str, OpenBook | None] = field(
        init=False, default_factory=dict[str, OpenBook | None]
    )
    _people: dict[str, Character | None] = field(
        init=False, default_factory=dict[str, Character | None]
    )
    _churches: dict[str, int | None] = field(
        init=False, default_factory=dict[str, int | None]
    )

    def people(self) -> tuple[Character, ...]:
        """Everyone who may have taught them."""
        found = (self._person(each.record.id) for each in self.saga.find(Character))
        mine = self.context.character.id
        return tuple(each for each in found if each and each.id != mine)

    def has_book(self, book_id: str) -> bool:
        return self._book(book_id) is not None

    def church(self, place_id: str | None) -> int | None:
        """What a season of Worship there is worth; None if it is nothing."""
        if place_id is None:
            return None
        if place_id not in self._churches:
            self._churches[place_id] = church_quality(place_id, self.saga, self.reader)
        return self._churches[place_id]

    def place(self, context: RuleContext, plan: SeasonPlan) -> RuleContext:
        doing = plan.activity
        quality = plan.source_quality
        if doing and doing.name == "worship":
            quality = self.church(plan.place_id)
        context = replace(
            context, season_quality=quality, limit_lifted=plan.limit_lifted
        )
        if doing and doing.is_taken:
            return replace(context, lesson=self._lesson(context, plan, doing))
        if doing and doing.is_reading and (book := self._book(plan.book_id)):
            season = SeasonYear(plan.season, plan.year)
            read = book.reading(season, shared=plan.book_shared)
            return replace(context, reading=read)
        return context

    def _lesson(
        self, context: RuleContext, plan: SeasonPlan, taken: Activity
    ) -> Lesson | None:
        """With them alone in it, from the teacher as they are today."""
        teacher = self._person(plan.teacher_id)
        if teacher is None or teacher.id == context.character.id:
            return None
        teaches = RuleContext(
            saga=context.saga, character=teacher, aura=NO_AURA, catalog=context.catalog
        )
        given = [*lessons_giving(teaches, taken)]
        able = (each for each in given if not teacher_hindrance(teaches, each))
        lesson = next(able, given[0] if given else None)
        return lesson and Lesson(
            season=SeasonYear(plan.season, plan.year),
            teacher=InLesson(context=teaches),
            activity=lesson,
            parma_covers_students=True,
            students=(),
        )

    def _person(self, character_id: str | None) -> Character | None:
        if character_id is None:
            return None
        if character_id not in self._people:
            found = seen(self.reader, self.saga, character_id)
            who = found.record if found else None
            self._people[character_id] = (
                who
                if isinstance(who, Character) and who.play_state != "In Creation"
                else None
            )
        return self._people[character_id]

    def _book(self, book_id: str | None) -> OpenBook | None:
        if book_id is None:
            return None
        if book_id not in self._books:
            self._books[book_id] = self._open(book_id)
        return self._books[book_id]

    def _open(self, book_id: str) -> OpenBook | None:
        if seen(self.reader, self.saga, book_id) is None:
            return None
        had = books_had(self.saga, self.context.character.id)
        for book in opened(
            self.saga, self.context, [each for each in had if each.id == book_id]
        ):
            return replace(
                book,
                author=book.author
                if book.author and self._person(book.author.character.id)
                else None,
                others=tuple(
                    each for each in book.others if self._person(each.character_id)
                ),
            )
        return None


def sources_for(
    saga: SagaReads, context: RuleContext, reader: Viewer | None = None
) -> SourcesBefore:
    """What the saga has for the character in `context` to learn from, where a
    `reader` stands for `reader_of` them if the context holds only part of who they
    are."""
    return SourcesBefore(saga, context, reader or reader_of(context.character))


def plans_before(saga: SagaReads, character_id: str) -> list[SeasonPlan]:
    return [each.record for each in saga.season_plans(character_id=character_id)]


def replay(
    saga: SagaReads,
    context: RuleContext,
    plans: Iterable[SeasonPlan] | None = None,
    reader: Viewer | None = None,
) -> Iterator[SeasonBefore]:
    """Each season before play of the character in `context`, by `plans`, or by
    those the saga has. For use within a snapshot."""
    if plans is None:
        plans = plans_before(saga, context.character.id)
    return seasons_before(context, plans, sources_for(saga, context, reader).place)


def with_seasons(saga: SagaReads, context: RuleContext, who: Character) -> RuleContext:
    """`context`, which holds what may be told of `who`, with what stands in the way
    of their seasons before play, for a check of their creation."""
    if context.character.seasons_start_age is None:
        return context
    with saga.snapshot():
        spent = replay(saga, context, reader=reader_of(who))
        return replace(context, broken_seasons=broken_seasons(spent))


def make_history(change: Change, context: RuleContext) -> None:
    """Give the character in `context` what their seasons before play did, and keep
    each of them as a season that is over."""
    who = context.character
    plans = plans_before(change.saga, who.id)
    if who.seasons_start_age is None or any(each.applied for each in plans):
        return
    if who.year_of_birth is None or uncountable_before(context):
        raise Refusal("Their seasons can't be counted.")
    spent = [*replay(change.saga, context, plans)]
    kept: set[str] = set()
    for done in spent:
        who = with_gains(who, done.gains)
        if done.activity is None:
            continue
        over = as_history(done, who.id)
        if over.id:
            kept.add(over.id)
            change.write.put(over)
        else:
            change.write.create(over)
    for each in plans:
        if each.id not in kept:
            change.write.delete(SeasonPlan, each.id)
    change.write.put(who)
