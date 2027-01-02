"""What a saga says of a book somebody is to read: whether they have it, and who
else reads it when.

What these give is of the whole saga, so whoever shows any of it leaves out what
its reader may not know.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace

from ..calendarium import SeasonYear
from ..records import Book, Character, SeasonPlan
from ..rules import (
    NO_AURA,
    Reading,
    RuleContext,
    has_days,
    is_same_work,
    typed_as_book,
)
from ..store import SagaReads


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenBook:
    """A book a character has, and all that bears on their reading it in any
    season."""

    book: Book
    author: RuleContext | None
    #: Everyone else's plans to read this copy, and what they did with a season
    #: that is over.
    others: tuple[SeasonPlan, ...]
    #: Their own plans for the same work, in this copy or another.
    own: tuple[SeasonPlan, ...]

    def readers(self, season: SeasonYear) -> Iterator[SeasonPlan]:
        return (
            each for each in self.others if SeasonYear(each.season, each.year) == season
        )

    def reading(self, season: SeasonYear, *, shared: bool) -> Reading:
        """It as they would read it that season, and whether their storyguide
        lets them share it. A plan of theirs there already is what they would
        change."""
        return Reading(
            book=self.book,
            author=self.author,
            read_before=any(
                SeasonYear(each.season, each.year) != season for each in self.own
            ),
            is_taken=not shared
            and any(not each.book_shared for each in self.readers(season)),
        )


def books_had(saga: SagaReads, character_id: str) -> tuple[Book, ...]:
    """The finished books they have to read: their own, then their covenant's,
    even one that whoever reads of them isn't shown."""
    with saga.snapshot():
        who = saga.get(Character, character_id).record
        held = [each.record for each in saga.books(character_id=who.id)]
        if who.covenant_id is not None:
            held += [each.record for each in saga.books(covenant_id=who.covenant_id)]
    return tuple(each for each in held if each.points is None)


def opened(
    saga: SagaReads, context: RuleContext, books: Iterable[Book]
) -> tuple[OpenBook, ...]:
    """`books`, as the character of `context` has each to read."""
    who = context.character
    with saga.snapshot():
        theirs = [
            (each.record, read)
            for each in saga.season_plans(character_id=who.id)
            if not each.record.missed
            if (read := _read_by(saga, context, each.record)) is not None
        ]
        return tuple(
            replace(
                open_book(saga, context, book),
                own=tuple(plan for plan, read in theirs if is_same_work(read, book)),
            )
            for book in books
        )


def open_book(saga: SagaReads, context: RuleContext, book: Book) -> OpenBook:
    """`book` for the character of `context`, with none of their own plans for it."""
    with saga.snapshot():
        return OpenBook(
            book=book,
            author=_author(saga, context, book),
            others=tuple(_others(saga, context.character, book)),
            own=(),
        )


def _read_by(saga: SagaReads, context: RuleContext, plan: SeasonPlan) -> Book | None:
    """The book their `plan` is to read: of the saga's, or one they typed."""
    if plan.typed_book is not None and plan.activity is not None:
        return typed_as_book(context, plan.activity.subjects[0], plan.typed_book)
    found = saga.look_up(plan.book_id) if plan.book_id else None
    return found.record if found and isinstance(found.record, Book) else None


def _author(saga: SagaReads, context: RuleContext, book: Book) -> RuleContext | None:
    found = saga.look_up(book.author_id) if book.author_id else None
    if found is None or not isinstance(found.record, Character):
        return None
    return RuleContext(
        saga=context.saga,
        character=found.record,
        aura=NO_AURA,
        catalog=context.catalog,
    )


def _others(saga: SagaReads, who: Character, book: Book) -> Iterator[SeasonPlan]:
    for each in saga.season_plans(book_id=book.id):
        plan = each.record
        if plan.character_id == who.id or plan.missed:
            continue
        reader = saga.get(Character, plan.character_id).record
        # Nobody is to read a book they no longer have, or while they are dead or
        # not in play.
        if plan.applied or (_has(reader, book) and has_days(reader)):
            yield plan


def _has(who: Character, book: Book) -> bool:
    """Whether it is theirs to read, as their own or their covenant's."""
    return book.holder_id in (who.id, who.covenant_id)


def with_their_book(
    saga: SagaReads, context: RuleContext, plan: SeasonPlan
) -> RuleContext:
    """`context` with the book its character is to read by `plan`; without one if
    there is none, or they don't have it."""
    with saga.snapshot():
        had = {each.id: each for each in books_had(saga, context.character.id)}
        if plan.book_id is None or plan.book_id not in had:
            return replace(context, reading=None)
        (found,) = opened(saga, context, (had[plan.book_id],))
    season = SeasonYear(plan.season, plan.year)
    return replace(context, reading=found.reading(season, shared=plan.book_shared))
