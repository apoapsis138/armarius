"""Reading a book for a season (DE pp. 378 and 380).

What they read, who wrote it and who else has it is all in `RuleContext.reading`.
Whatever a refusal says of the book itself is `about_another`, as not everyone
who reads of the character may know of the book.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from typing import Final

from ..catalog import DE_BOOK, Ability, BarredFrom, Citation, PondersUnreadBooks
from ..records import Activity, Book, PlanGain, PlanSubject
from .abilities import ability_held
from .breakdown import Breakdown, Line
from .context import Reading, RuleContext, StudyPart
from .counted_xp import ability_score
from .ledger import label_of
from .modifiers import collect_modifiers, facts_in_force
from .season_study import own_gain, studied
from .study import STUDY_CITATION, Study, StudyGain
from .subjects import closed, is_language, subject_score
from .time_lost import TimeLost
from .traditions import Hindrance, barred

READING_CITATION: Final = Citation(book=DE_BOOK, page=378, verified=True)
CORRUPTED_CITATION: Final = Citation(book=DE_BOOK, page=380, verified=True)
IGNORANCE_CITATION: Final = Citation(book=DE_BOOK, page=116, verified=True)

#: The score in its language that reading a book takes, and the one in what lets
#: them read at all.
FLUENT: Final = 4
LITERATE: Final = 1
#: What a language's Ability is called that some who speak it can't read.
LATIN: Final = "latin"
#: The least score in a Supernatural Ability that a book can add to.
LEAST_SUPERNATURAL: Final = 1


def _about_book(words: str, citation: Citation = READING_CITATION) -> Hindrance:
    return Hindrance(
        words=words,
        citation=citation,
        about_another=True,
        instead="The book can't be read as planned.",
    )


NO_BOOK: Final = _about_book("They don't have this book to read.")
#: That another has it. It never says who, whom the reader may not know of.
BOOK_TAKEN: Final = _about_book("Somebody else is to read this copy that season.")


def reader_hindrance(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What stops them learning from the book. That another has it comes last, so
    where that is all, sharing it would do."""
    reading, subject = context.reading, activity.subjects[0]
    if stops := (
        closed(context, subject)
        or _unstarted(context, subject)
        or _away_from_art(context, activity)
    ):
        return stops
    if reading is None:
        return NO_BOOK
    return (
        _useless(reading.book)
        or _unreadable(context, reading.book, subject)
        or _nothing_new(context, reading, subject)
        or (BOOK_TAKEN if reading.is_taken else None)
    )


def reader_gains(
    context: RuleContext, activity: Activity, lost: TimeLost
) -> tuple[PlanGain, ...]:
    """What the book gives one whom nothing stops: no score above a summa's
    Level."""
    reading, subject = context.reading, activity.subjects[0]
    if reading is None:
        return ()
    return studied(
        context,
        _study(reading, activity),
        subject,
        lost,
        gain_limit=reading.book.level,
        insight=activity.secondary_insight_arts,
    )


def reader_breakdown(
    context: RuleContext, activity: Activity, known_author: RuleContext | None
) -> Breakdown | None:
    """What a whole season with the book gives one whom nothing stops in what they
    read it for, from its Quality to what holds it back, each step's lines after
    the last's; None if it gives nothing. What they learn beside it is left out.
    `known_author` is the author as whoever it is for may read them, None if they
    may not: whatever else the author has is counted without being named."""
    reading, subject = context.reading, activity.subjects[0]
    if reading is None:
        return None
    most = reading.book.level
    source, gain = own_gain(
        context, _study(reading, activity), subject, gain_limit=most
    )
    if not gain.xp:
        return None
    lines = _steps(source, gain)
    as_told = _study(replace(reading, author=known_author), activity)
    told = _steps(*own_gain(context, as_told, subject, gain_limit=most))
    # By source, as what the author has may change the amount of another line.
    untold = Counter(each.source_id for each in lines)
    untold.subtract(each.source_id for each in told)
    lines = tuple(_unnamed(each) if untold[each.source_id] else each for each in lines)
    held = gain.experience_gained.most
    if held and (over := gain.xp - sum(each.amount for each in lines)):
        by_level = held.source_id == "gain_limit"
        cited = READING_CITATION if by_level else held.citation
        lines = (*lines, replace(held, amount=over, citation=cited))
    return Breakdown(total_kind="experience_gained", lines=lines)


def _unnamed(line: Line) -> Line:
    """`line` with nothing that says what its author has, its page included."""
    return Line(
        source_id="author",
        label="Hard to learn from" if line.amount < 0 else "Easy to learn from",
        amount=line.amount,
        citation=STUDY_CITATION,
    )


def _steps(source: Breakdown, gain: StudyGain) -> tuple[Line, ...]:
    """Every line of the three steps (DE p. 376). The first of the second and of
    the third is the total of the step before it."""
    return (
        *source.terms,
        *gain.advancement_total.terms[1:],
        *gain.experience_gained.terms[1:],
    )


def _study(reading: Reading, activity: Activity) -> Study:
    """A season with the book, whose author is its teacher."""
    quality = Line(
        source_id="book",
        label="Book's Quality",
        amount=reading.book.quality,
        citation=READING_CITATION,
    )
    return Study(
        source="reading",
        quality=(quality,),
        teacher=reading.author,
        in_presence_of_art=activity.in_presence_of_art,
    )


def rereading_hindrance(
    context: RuleContext, goal: int | None = None
) -> Hindrance | None:
    """What stops them reading the book for several seasons, or until they have a
    score of `goal`; None if nothing of the book does."""
    book = context.reading.book if context.reading else None
    if book is None:
        return None
    if book.level is None:
        return _about_book("A tractatus takes one season to read.")
    if goal is not None and goal > book.level:
        return _about_book(f"This book teaches no score above {book.level}.")
    return None


def unread_subjects(context: RuleContext, book: Book) -> tuple[PlanSubject, ...]:
    """What the book would teach them because they can't read it, in place of what
    it is about (DE p. 116); empty if it teaches them nothing so."""
    if book.subject.ability_id is None or _illegible(context, book) is None:
        return ()
    found = (
        each
        for *_, fact in facts_in_force(context, PondersUnreadBooks)
        for each in fact.subjects
    )
    return tuple(
        dict.fromkeys(PlanSubject(ability_id=e.id, detail=e.detail) for e in found)
    )


def is_same_text(one: Book, other: Book) -> bool:
    """Whether they are one work in two copies, as far as what is written down of
    them says."""
    return one.id == other.id or (
        one.kind == other.kind
        and one.subject.key == other.subject.key
        and one.title.casefold() == other.title.casefold()
        and one.author.casefold() == other.author.casefold()
    )


def _unstarted(context: RuleContext, subject: PlanSubject) -> Hindrance | None:
    ability = context.catalog.get(subject.ability_id) if subject.ability_id else None
    if not isinstance(ability, Ability) or ability.type != "supernatural":
        return None
    if subject_score(context, subject) >= LEAST_SUPERNATURAL:
        return None
    words = "A Supernatural Ability needs a score of 1 before a book can teach it."
    return Hindrance(words=words, citation=READING_CITATION)


def asks_presence(context: RuleContext) -> tuple[tuple[str, Citation], ...]:
    """Each thing they hold that turns on whether an Art they read of is present,
    and where it is printed (DE pp. 110 and 145)."""
    away, there = (
        collect_modifiers(
            replace(context, study=StudyPart("reading", "learner", present)),
            "source_quality",
        )[0]
        for present in (False, True)
    )
    helps = ((e.label, e.citation) for e in there if e not in away)
    needs = (
        (context.catalog.label(taken), entry.citation)
        for entry, taken, fact in facts_in_force(context, BarredFrom)
        if fact.target == "studying_arts_alone"
    )
    return (*helps, *needs)


def _away_from_art(context: RuleContext, activity: Activity) -> Hindrance | None:
    """What keeps them from reading of an Art that isn't present (DE p. 145)."""
    if not activity.studies_art or activity.in_presence_of_art:
        return None
    return barred(
        context, "studying_arts_alone", "reading of an Art away from its presence"
    )


def _useless(book: Book) -> Hindrance | None:
    if book.corrupted:
        return _about_book(
            "The book is corrupted, so nobody can learn from it.", CORRUPTED_CITATION
        )
    if book.points is not None:
        return _about_book("The book isn't finished.")
    return None


def _unreadable(
    context: RuleContext, book: Book, subject: PlanSubject
) -> Hindrance | None:
    """What keeps the book from teaching them `subject`, if it can't be read or is
    about something else."""
    instead = unread_subjects(context, book)
    if any(each.key == subject.key for each in instead):
        return None
    if instead:
        return _about_book(
            "A book they can't read teaches them only something spiritual.",
            IGNORANCE_CITATION,
        )
    if book.subject.key != subject.key:
        return _about_book("The book is about something else.")
    return _illegible(context, book)


def latin_hindrance(context: RuleContext, language: str) -> Hindrance | None:
    """What keeps one who may speak Latin from it on a page (DE p. 75)."""
    if LATIN not in language.casefold().split():
        return None
    return barred(context, "reading_latin", "reading and writing Latin")


def language_score(context: RuleContext, language: str) -> int:
    """Their score in a book's `language`, as it is written down."""
    language = language.casefold()
    spoken = [
        ability_score(context, held)
        for held in context.character.abilities
        if is_language(context, held.id)
        and language
        in (
            held.detail.casefold(),
            label_of(context, "abilities", held.id, held.detail).casefold(),
        )
    ]
    return max(spoken, default=0)


def is_lettered(context: RuleContext) -> bool:
    """Whether they can read and write at all."""
    letters = context.catalog.literacy()
    if letters is None:
        return False
    held = ability_held(context.character, letters.id, "")
    return ability_score(context, held) >= LITERATE


def _illegible(context: RuleContext, book: Book) -> Hindrance | None:
    """What they lack to read it (DE p. 378)."""
    if stops := latin_hindrance(context, book.language):
        return _about_book(f"{stops.words}.", stops.citation)
    if language_score(context, book.language) < FLUENT:
        return _about_book(
            f"They need a score of {FLUENT} in {book.language} to read it."
        )
    letters = context.catalog.literacy()
    if letters is None:
        return _about_book("The catalog has no Ability to read with.")
    if not is_lettered(context):
        words = f"They need a score of {LITERATE} in {letters.name} to read."
        return Hindrance(words=words, citation=READING_CITATION)
    return None


def _nothing_new(
    context: RuleContext, reading: Reading, subject: PlanSubject
) -> Hindrance | None:
    book, who = reading.book, context.character
    if book.level is not None:
        if subject_score(context, subject) < book.level:
            return None
        return _about_book(
            f"Their score is already the book's Level of {book.level} or higher."
        )
    # A book whose author nobody linked is known by the name written on it.
    wrote = (
        book.author_id == who.id
        if book.author_id
        else bool(book.author) and book.author.casefold() == who.name.casefold()
    )
    if wrote:
        return _about_book("Nobody learns from a tractatus of their own.")
    if reading.read_before:
        return _about_book("They read this tractatus in another season.")
    return None
