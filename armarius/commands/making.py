"""What a saga says of a book somebody is to write or copy, and of whatever else
others bring to a season.

What this gives is of the whole saga, so whoever shows any of it leaves out what
its reader may not know.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..calendarium import SeasonYear, order_of
from ..records import Book, PlanSubject, SeasonPlan
from ..rules import Making, RuleContext
from ..store import SagaReads
from .lessons import in_their_lesson
from .reading import books_had, with_their_book


def with_their_work(
    saga: SagaReads, context: RuleContext, plan: SeasonPlan
) -> RuleContext:
    """`context` with the book its character is to write or copy by `plan`."""
    work, who = plan.work, context.character
    if work is None:
        return replace(context, making=None)
    with saga.snapshot():
        begun = book_begun(saga, plan) if work.goes_on else None
        had = (
            {each.id: each for each in books_had(saga, who.id)}
            if plan.source_ids
            else {}
        )
        written = (
            frozenset(_written(saga, plan, work.begins.subject))
            if work.begins and work.begins.kind == "tractatus"
            else frozenset[str]()
        )
    sources = tuple(had[each] for each in plan.source_ids if each in had)
    if len(sources) < len(plan.source_ids):
        sources = ()
    return replace(
        context,
        making=Making(work=work, begun=begun, sources=sources, written=written),
    )


def book_begun(saga: SagaReads, plan: SeasonPlan) -> Book | None:
    """The unfinished book `plan` goes on with, if its character is who is at work
    on it and does the same to it as before."""
    found = saga.look_up(plan.making_id) if plan.making_id else None
    book = found.record if found else None
    if not isinstance(book, Book) or book.maker_id != plan.character_id:
        return None
    copies = plan.activity is not None and plan.activity.name == "copying"
    return book if book.is_copy == copies else None


def _written(saga: SagaReads, plan: SeasonPlan, subject: PlanSubject) -> Iterator[str]:
    """The title, in lower case, of each tractatus on `subject` they have written
    or are to write in a season before that of `plan`."""
    for each in saga.books(author_id=plan.character_id):
        book = each.record
        if book.kind == "tractatus" and book.subject.key == subject.key:
            yield book.title.casefold()
    for each in saga.season_plans(character_id=plan.character_id):
        other = each.record
        new = other.work.begins if other.work else None
        if (
            new is not None
            and new.kind == "tractatus"
            and new.subject.key == subject.key
            and not other.applied
            and order_of(_when(other)) < order_of(_when(plan))
        ):
            yield new.title.casefold()


def in_their_season(
    saga: SagaReads, context: RuleContext, plan: SeasonPlan
) -> RuleContext:
    """`context` with what others bring to what its character is to do by `plan`:
    the lesson they give or are in, or the book they read or work on."""
    if plan.activity and plan.activity.is_reading:
        return with_their_book(saga, context, plan)
    if plan.activity and plan.activity.makes_book:
        return with_their_work(saga, context, plan)
    return in_their_lesson(saga, context, plan)


def _when(plan: SeasonPlan) -> SeasonYear:
    return SeasonYear(plan.season, plan.year)
