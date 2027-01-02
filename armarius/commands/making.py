"""What a saga says of a book somebody is to write or copy, and of whatever else
others bring to a season.

What this gives is of the whole saga, so whoever shows any of it leaves out what
its reader may not know.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import replace

from ..calendarium import SeasonYear, order_of
from ..records import Book, BookWork, NewBook, PlanSubject, SeasonPlan
from ..rules import Making, RuleContext
from ..store import SagaReads
from .lessons import in_their_lesson, in_their_year
from .place_auras import church_quality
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
        authored: tuple[Book, ...] = ()
        plans: tuple[SeasonPlan, ...] = ()
        begins_tractatus = work.begins is not None and work.begins.kind == "tractatus"
        if begins_tractatus:
            authored = tuple(each.record for each in saga.books(author_id=who.id))
        if begins_tractatus or (begun and begun.is_copy):
            plans = tuple(
                each.record for each in saga.season_plans(character_id=who.id)
            )
    making = made_of(plan, work, begun=begun, had=had, authored=authored, plans=plans)
    return replace(context, making=making)


def made_of(
    plan: SeasonPlan,
    work: BookWork,
    *,
    begun: Book | None,
    had: Mapping[str, Book],
    authored: Iterable[Book],
    plans: Iterable[SeasonPlan],
) -> Making:
    """What that `work` is on in the season of `plan`, for one who has `had` to
    copy and `authored` to their name, and whose seasons are `plans`."""
    sources = tuple(had[each] for each in plan.source_ids if each in had)
    if len(sources) < len(plan.source_ids):
        sources = ()
    new = work.begins
    written = frozenset[str]()
    if new is not None and new.kind == "tractatus":
        written = frozenset(_written(plan, new.subject, authored, plans))
    return Making(
        work=work,
        begun=begun,
        sources=sources,
        written=written,
        copied=copied_for(begun, plans, had) if begun else (),
    )


def copied_for(
    begun: Book, plans: Iterable[SeasonPlan], had: Mapping[str, Book]
) -> tuple[Book, ...]:
    """What seasons of `plans` that are over copied into `begun`, of the books
    they still have."""
    ids = {
        source: None
        for each in plans
        if each.applied and each.making_id == begun.id
        for source in each.source_ids
    }
    return tuple(had[each] for each in ids if each in had)


def book_begun(saga: SagaReads, plan: SeasonPlan) -> Book | None:
    """The unfinished book `plan` goes on with, if its character is who is at work
    on it and does the same to it as before."""
    found = saga.look_up(plan.making_id) if plan.making_id else None
    book = found.record if found else None
    if not isinstance(book, Book) or book.maker_id != plan.character_id:
        return None
    copies = plan.activity is not None and plan.activity.name == "copying"
    return book if book.is_copy == copies else None


def is_tractatus_on(book: Book | NewBook, subject: PlanSubject) -> bool:
    return book.kind == "tractatus" and book.subject.key == subject.key


def is_same_work(new: NewBook, begun: NewBook) -> bool:
    """Whether the two plans are for one book. A tractatus is told from its
    author's others on the subject by its title alone, whatever its capitals."""
    if not is_tractatus_on(begun, begun.subject):
        return new == begun
    titles = new.title.casefold(), begun.title.casefold()
    return is_tractatus_on(new, begun.subject) and titles[0] == titles[1]


def _written(
    plan: SeasonPlan,
    subject: PlanSubject,
    authored: Iterable[Book],
    plans: Iterable[SeasonPlan],
) -> Iterator[str]:
    """The title, in lower case, of each tractatus on `subject` they have written
    or are to write in a season before that of `plan`."""
    for book in authored:
        if is_tractatus_on(book, subject):
            yield book.title.casefold()
    for other in plans:
        new = other.work.begins if other.work else None
        if (
            new is not None
            and is_tractatus_on(new, subject)
            and not other.applied
            and order_of(_when(other)) < order_of(_when(plan))
        ):
            yield new.title.casefold()


def in_their_season(
    saga: SagaReads, context: RuleContext, plan: SeasonPlan
) -> RuleContext:
    """`context` with what others bring to what its character is to do by `plan`:
    the lesson they give or are in, the book they read or work on, the church they
    worship in or what their storyguide says it is worth. It has what they study
    earlier in that year too."""
    quality = plan.source_quality
    if plan.activity and plan.activity.name == "worship":
        quality = church_quality(plan.place_id, saga)
    context = in_their_year(saga, context, _when(plan))
    context = replace(context, season_quality=quality, limit_lifted=plan.limit_lifted)
    if plan.activity and plan.activity.is_reading:
        return with_their_book(saga, context, plan)
    if plan.activity and plan.activity.makes_book:
        return with_their_work(saga, context, plan)
    return in_their_lesson(saga, context, plan)


def _when(plan: SeasonPlan) -> SeasonYear:
    return SeasonYear(plan.season, plan.year)
