"""What writing or copying a book asks of whoever plans the season: which book, and
what the work exposes them to (DE pp. 376, 379-381).

Pattern: Strategy, as `season_questions` has it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final, cast

from ..calendarium import SeasonYear
from ..commands import copied_for, made_of
from ..commands.reading import books_had
from ..records import (
    ARTS,
    UNNAMED,
    Activity,
    ActivityName,
    Book,
    BookKind,
    BookWork,
    NewBook,
    PlanSubject,
    SeasonPlan,
    one_line,
)
from ..rules import (
    LEAST_LANGUAGE,
    Making,
    RuleContext,
    TimeLost,
    asks_whose_subject,
    author_score,
    books_made,
    copyist_lacks,
    is_copied_from,
    is_language,
    joined,
    language_score,
    latin_hindrance,
    may_write_about,
    most_level,
    points_needed,
    seasons_to_finish,
)
from ..seats import seen
from ..store import SagaReads
from .books import USUAL_LANGUAGE
from .entry_choices import Asking
from .forms import Question
from .season_questions import (
    KEPT,
    Asks,
    Began,
    Doing,
    Offered,
    Planner,
    asked_exposure,
    learnable,
    shelf_of,
    subject_key,
    subjects_listed,
)
from .sheet import Entry, SectionView
from .teaching_questions import asked_whose_subject

_KINDS: Final[Mapping[BookKind, str]] = {"summa": "Summa", "tractatus": "Tractatus"}
#: The value of a book they are yet to begin, and of no further copy.
_NEW: Final = "(new)"
_NO_OTHER: Final = "(none)"
_CAREFULLY, _QUICKLY = "carefully", "quickly"
#: The questions that copying quickly asks after its first book.
_MORE_COPIES: Final = ("book_2", "book_3")


@dataclass(frozen=True, slots=True, kw_only=True)
class _Desk:
    """All that one who writes or copies has to work with, for any season."""

    context: RuleContext
    began: Began
    #: Every finished book they have, even one the asker isn't shown.
    had: Mapping[str, Book]
    #: What they have begun to write, or to copy, and not finished.
    begun: Mapping[str, Book]
    authored: tuple[Book, ...]
    plans: tuple[SeasonPlan, ...]

    def goes_on_from(self) -> str:
        """The unfinished book to start from, by its id; empty for none."""
        was = self.began
        if was.making_id in self.begun:
            return str(was.making_id)
        return "" if was.activity else next(iter(self.begun), "")

    def doing(
        self,
        name: ActivityName,
        work: BookWork,
        making_id: str | None = None,
        source_ids: tuple[str, ...] = (),
    ) -> Doing:
        """Work on a book that the asker is shown."""
        activity = Activity(name=name)
        making = self._making(activity, work, making_id, source_ids)
        books = (work.begins, *(self.had[each] for each in source_ids))
        once = making_id is None and any(
            each and each.kind == "tractatus" for each in books
        )
        return Doing(
            activity=activity,
            work=work,
            making_id=making_id,
            source_ids=source_ids or None,
            making=making,
            may_last=not once,
            once=once,
        )

    def kept(self, work: BookWork) -> Doing:
        """The copying planned already, of a book the asker isn't shown. How long
        it lasts is left alone, as that would tell them of the book."""
        was, activity = self.began, Activity(name="copying")
        return Doing(
            activity=activity,
            work=work,
            making=self._making(activity, work, was.making_id, was.source_ids),
            knows_source=False,
            may_last=bool(was.work and was.work.until_done),
            once=True,
        )

    def _making(
        self,
        activity: Activity,
        work: BookWork,
        making_id: str | None,
        source_ids: tuple[str, ...],
    ) -> _MakingThen:
        return _MakingThen(self, activity, work, making_id, source_ids)


@dataclass(frozen=True, slots=True)
class _MakingThen:
    """What bears on that work, by the season it is done in."""

    desk: _Desk
    activity: Activity
    work: BookWork
    making_id: str | None
    source_ids: tuple[str, ...]

    def __call__(self, season: SeasonYear) -> Making:
        plan = SeasonPlan(
            id="",
            character_id=self.desk.context.character.id,
            year=season.year,
            season=season.season,
            activity=self.activity,
            work=self.work,
            making_id=self.making_id,
            source_ids=self.source_ids,
        )
        return made_of(
            plan,
            self.work,
            begun=self.desk.begun.get(self.making_id or ""),
            had=self.desk.had,
            authored=self.desk.authored,
            plans=self.desk.plans,
        )


def _desk(saga: SagaReads, planner: Planner, began: Began, *, copies: bool) -> _Desk:
    context = planner.found.context
    who = context.character.id
    with saga.snapshot():
        held = [each.record for each in saga.books(character_id=who)]
        return _Desk(
            context=context,
            began=began,
            had={each.id: each for each in books_had(saga, who)},
            begun={
                each.id: each
                for each in sorted(held, key=lambda each: each.title.casefold())
                if each.maker_id == who and each.is_copy == copies
            },
            authored=tuple(each.record for each in saga.books(author_id=who)),
            plans=tuple(each.record for each in saga.season_plans(character_id=who)),
        )


def _writing(saga: SagaReads, planner: Planner, began: Began) -> Asks:
    desk = _desk(saga, planner, began, copies=False)
    context = desk.context
    was = began.work.begins if began.work else None
    had = (was.subject,) if was else ()
    known = [
        PlanSubject(ability_id=each.id, detail=each.detail)
        for each in context.character.abilities
    ]
    every = (*known, *(PlanSubject(art=each) for each in ARTS))
    able = [each for each in every if may_write_about(context, each)]
    subjects = {subject_key(each): each for each in (*had, *able)}
    listed = subjects_listed(context, subjects)
    exposes = _exposing(context, began, was.language if was else _language(context))

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        if desk.begun:
            named = {id: _gone_on_with(each) for id, each in desk.begun.items()}
            picked = asking.pick(
                "book",
                "Book",
                {**named, _NEW: "(a new book)"},
                desk.goes_on_from() or _NEW,
            )
            if picked in desk.begun:
                exposure = exposes(asking)
                if exposure is None:
                    return Doing()
                work = BookWork(exposure=exposure, goes_on=True)
                return desk.doing("writing", work, making_id=picked)
        if not subjects:
            asking.wrong("They know nothing well enough to write about.")
            return Doing()
        new = _begins(asking, desk, subjects, listed)
        exposure = exposes(asking)
        if new is None or exposure is None:
            return Doing()
        return desk.doing("writing", BookWork(exposure=exposure, begins=new))

    return asks


def _begins(
    asking: Asking,
    desk: _Desk,
    subjects: Mapping[str, PlanSubject],
    listed: SectionView,
) -> NewBook | None:
    """The book they are to begin. One with no title yet is given none, which the
    form says is wrong, so that what it would be like shows meanwhile."""
    context, began = desk.context, desk.began
    was = began.work.begins if began.work else None
    kind = asking.pick("kind", "Write a", {**_KINDS}, was.kind if was else "summa")
    about = asking.picked(
        Question(
            key="about",
            label="On",
            kind="pick",
            now=subject_key(was.subject) if was else "",
            listing=listed,
            opens="Write On",
            example="(choose the subject...)",
        )
    )
    subject = subjects.get(about)
    theirs = None
    if subject and asks_whose_subject(context, subject):
        theirs = asked_whose_subject(
            asking,
            context,
            subject,
            does="writes",
            now=bool(was and was.in_their_subject),
        )
    level = None
    if kind == "summa":
        score = author_score(context, subject, theirs) if subject else 0
        level = asking.number(
            "level",
            "Level",
            (was and was.level) or max(most_level(score), 1),
            "Up to half your score.",
        )
    # Another book like one they have begun needs a title of its own.
    started = was.title if was and began.making_id is None else ""
    title = asking.words("title", "Title", started, "Say what it is called.")
    language = was.language if was else _language(context)
    if language != USUAL_LANGUAGE:
        asking.advice.append(f"☞ It will be written in {language}.")
    if subject is None:
        return None
    try:
        return NewBook(
            title=one_line(title) or UNNAMED,
            kind=cast("BookKind", kind),
            subject=subject,
            level=level,
            language=language,
            in_their_subject=theirs,
        )
    except ValueError as wrong:
        asking.wrong(str(wrong))
        return None


def _language(context: RuleContext) -> str:
    """What they write in: another language only if they can write in it, and not
    in the one most books are in."""
    spoken = {
        each.detail: language_score(context, each.detail)
        for each in context.character.abilities
        if each.detail
        and is_language(context, each.id)
        and not latin_hindrance(context, each.detail)
    }
    usual = language_score(context, USUAL_LANGUAGE)
    if usual >= LEAST_LANGUAGE and not latin_hindrance(context, USUAL_LANGUAGE):
        return USUAL_LANGUAGE
    best = max(spoken, key=lambda each: spoken[each], default=USUAL_LANGUAGE)
    return best if spoken.get(best, 0) >= LEAST_LANGUAGE else USUAL_LANGUAGE


def _copying(saga: SagaReads, planner: Planner, began: Began) -> Asks:
    desk = _desk(saga, planner, began, copies=True)
    shelf = shelf_of(saga, planner.viewer, planner.found)
    books = {id: each.book for id, each in shelf.books.items()}
    was = tuple(each for each in began.source_ids if each in books)
    hides = began.keeps and any(
        _is_hidden(saga, planner, each) for each in began.source_ids
    )
    named = _named(books, shelf.named())
    tracts = {id: named[id] for id, each in books.items() if each.kind == "tractatus"}
    on = {
        id: _gone_on_with(each)
        for id, each in desk.begun.items()
        if not (hides and id == began.making_id)
    }
    kept = {KEPT: "The one they copy already"} if hides else {}
    now = KEPT if hides else desk.goes_on_from() or next(iter(was), "")
    exposes = _exposing(desk.context, began, USUAL_LANGUAGE)

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        picked = asking.pick(
            "book", "Book", {**kept, **on, **named}, now, unmade="(choose the book...)"
        )
        if not (kept or on or named):
            asking.wrong("They have no book to copy.")
        quickly = _asks_how(asking, quickly=bool(began.work and began.work.quickly))
        more: list[str] = []
        if quickly and picked in tracts:
            more = _more_copies(asking, tracts, was[1:] if picked == now else ())
        exposure = exposes(asking)
        if not picked or exposure is None:
            return Doing()
        work = BookWork(exposure=exposure, quickly=quickly)
        if picked == KEPT:
            goes_on = bool(began.work and began.work.goes_on)
            return desk.kept(replace(work, goes_on=goes_on))
        if picked not in desk.begun:
            sources = (picked, *more)
            asking.advice += _spoils(desk.context, [books[each] for each in sources])
            return desk.doing("copying", work, source_ids=sources)
        begun = desk.begun[picked]
        source = _copied_from(
            begun, books, was, copied_for(begun, desk.plans, desk.had)
        )
        if source is None:
            asking.wrong("They don't have the book that this is a copy of.")
            return Doing()
        asking.advice += _spoils(desk.context, [source])
        work = replace(work, goes_on=True)
        return desk.doing("copying", work, making_id=picked, source_ids=(source.id,))

    return asks


def _is_hidden(saga: SagaReads, planner: Planner, source_id: str) -> bool:
    """Whether the asker may not know of that book. One that is gone is no longer
    there to tell by, so only their storyguide is told that it is."""
    if seen(planner.viewer, saga, source_id):
        return False
    runs = planner.viewer.runs(planner.found.character)
    return not runs or saga.look_up(source_id) is not None


def _asks_how(asking: Asking, *, quickly: bool) -> bool:
    how = {_CAREFULLY: "Carefully", _QUICKLY: "Quickly"}
    start = _QUICKLY if quickly else _CAREFULLY
    return asking.pick("how", "Copy it", how, start) == _QUICKLY


def _more_copies(
    asking: Asking, tracts: Mapping[str, str], was: tuple[str, ...]
) -> list[str]:
    """What else they copy in the same season, starting from what it `was`."""
    more: list[str] = []
    for nth, key in enumerate(_MORE_COPIES):
        last = key == _MORE_COPIES[-1]
        picked = asking.pick(
            key,
            "…and",
            {_NO_OTHER: "(no other copy)", **tracts},
            was[nth] if nth < len(was) and was[nth] in tracts else _NO_OTHER,
            note="A season makes up to three. Choose a book again for another copy "
            "of it."
            if last
            else "",
        )
        if picked in tracts:
            more.append(picked)
    return more


def _copied_from(
    begun: Book,
    books: Mapping[str, Book],
    was: tuple[str, ...],
    copied: tuple[Book, ...],
) -> Book | None:
    """The book that `begun` is a copy of: the one planned already, or else one
    `copied` before, or another that is the same."""
    alike = [each for each in books.values() if is_copied_from(begun, each, copied)]
    alike.sort(key=lambda each: (each.id not in was, each not in copied))
    return next(iter(alike), None)


def _spoils(context: RuleContext, sources: list[Book]) -> list[str]:
    """Why each copy they make would be of no use."""
    said: list[str] = []
    for each in sources:
        if each.corrupted:
            said.append(f"☞ {each.title} is corrupted, so a copy of it is too.")
        elif stops := latin_hindrance(context, each.language):
            said.append(
                f"☞ Their copy of {each.title} will be corrupted, so nobody can learn "
                f"from it. {stops.words}."
            )
        elif lacks := copyist_lacks(context, each):
            said.append(
                f"☞ Their copy of {each.title} will be corrupted, so nobody can learn "
                f"from it. They need a score of {joined(lacks)}."
            )
    return list(dict.fromkeys(said))


def _named(books: Mapping[str, Book], at_length: Mapping[str, str]) -> dict[str, str]:
    """Each book to pick, `at_length` if another would be called the same."""
    said = {id: _called(each) for id, each in books.items()}
    every = list(said.values())
    return {
        id: at_length[id] if every.count(words) > 1 else words
        for id, words in said.items()
    }


def _called(book: Book) -> str:
    level = "" if book.level is None else f", Level {book.level}"
    return f"{book.title} ({book.kind}{level})"


def _gone_on_with(book: Book) -> str:
    return f"Go on with {_called(book)}"


@dataclass(frozen=True, slots=True)
class _Exposing:
    """The Exposure it starts from, and all they could choose instead."""

    had: tuple[PlanSubject, ...]
    subjects: Mapping[str, PlanSubject]
    listed: SectionView

    def __call__(self, asking: Asking) -> tuple[PlanSubject, ...] | None:
        return asked_exposure(
            asking, self.had, self.subjects, self.listed, "Your Exposure in"
        )


def _exposing(context: RuleContext, began: Began, language: str) -> _Exposing:
    """It starts from what it was, or else from the book's `language`."""
    had = began.work.exposure if began.work else ()
    subjects = learnable(context, had)
    if not had:
        had = tuple(
            each
            for each in subjects.values()
            if each.ability_id
            and is_language(context, each.ability_id)
            and each.detail.casefold() == language.casefold()
        )[:1]
    return _Exposing(had, subjects, subjects_listed(context, subjects))


def the_work(context: RuleContext, lost: TimeLost) -> tuple[SectionView, ...]:
    """How good the book they work on would be, and how long it takes."""
    making = context.making
    made = books_made(context, lost)
    if making is None or not made:
        return ()
    left = seasons_to_finish(context, lost)
    seasons = "Never" if left is None else str(left)
    several = len(making.sources) > 1
    first = made[0]
    columns, cells = ("Quality",), [(str(each.quality),) for each in made]
    if several:
        columns = ("Book", *columns)
        cells = [(each.title, *row) for each, row in zip(made, cells, strict=True)]
    elif first.level is not None or first.points is not None or making.begun:
        columns = (*columns, "Points so far", "Points needed")
        points = (making.begun.points or 0) if making.begun else 0
        needed = points_needed(first)
        cells = [(*cells[0], str(points), str(needed))]
    columns = (*columns, "Seasons left")
    title = "The copies" if several else "The copy" if making.sources else "The work"
    return (
        SectionView(
            key="the_work",
            title=title,
            columns=columns,
            numeric_columns=columns[1:] if several else columns,
            entries=tuple(
                Entry(key=f"book {nth}", cells=(*row, seasons))
                for nth, row in enumerate(cells)
            ),
        ),
    )


#: Each way a season makes a book, in the order they are offered.
BOOKS_OFFERED: Final[Mapping[ActivityName, Offered]] = {
    "writing": Offered(
        about="A season writing a book on an Art or an Ability the author knows "
        "well. A tractatus takes one season, or more if months are lost, and a "
        "summa as many as its Level asks for. It gives the author Exposure.",
        reads=_writing,
    ),
    "copying": Offered(
        about="A season copying a book they or their covenant have. Copied "
        "quickly, it takes less time and its Quality is 1 lower. It gives the "
        "scribe Exposure.",
        reads=_copying,
    ),
}
