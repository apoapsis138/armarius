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
    improves_once_a_year,
    is_same_text,
    within_year,
)
from ..store import SagaReads
from .lessons import in_their_lesson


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
            (each.record, read.record)
            for each in saga.season_plans(character_id=who.id)
            if each.record.book_id is not None and not each.record.missed
            if (read := saga.look_up(each.record.book_id)) is not None
            and isinstance(read.record, Book)
        ]
        return tuple(
            OpenBook(
                book=book,
                author=_author(saga, context, book),
                others=tuple(_others(saga, who, book)),
                own=tuple(plan for plan, read in theirs if is_same_text(read, book)),
            )
            for book in books
        )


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
        # Nobody who is dead, or not in play, is to read anything.
        if plan.applied or has_days(saga.get(Character, plan.character_id).record):
            yield plan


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


def in_their_year(
    saga: SagaReads, context: RuleContext, season: SeasonYear
) -> RuleContext:
    """`context` with what its character studies earlier in the year of `season`,
    where that bears on what they can."""
    if not improves_once_a_year(context):
        return context
    plans = saga.season_plans(character_id=context.character.id)
    return within_year(context, season, (each.record for each in plans))


def in_their_season(
    saga: SagaReads, context: RuleContext, plan: SeasonPlan
) -> RuleContext:
    """`context` with what bears on what its character is to do by `plan`: what
    they study earlier in its year, and the lesson they give or are in or the book
    they read."""
    context = in_their_year(saga, context, SeasonYear(plan.season, plan.year))
    if plan.activity and plan.activity.is_reading:
        return with_their_book(saga, context, plan)
    return in_their_lesson(saga, context, plan)
