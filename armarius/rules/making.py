"""Writing a book, and copying one (DE pp. 379-381).

What they write, what they copy and how far it has come is all in
`RuleContext.making`. Every refusal is `about_another`, as what somebody writes
or copies is theirs alone until it is finished.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace
from typing import Final

from ..catalog import DE_BOOK, Ability, Citation
from ..records import (
    UNNAMED,
    Book,
    NewBook,
    PlanGain,
    PlanSubject,
    one_line,
)
from .abilities import ability_held, blank_problem
from .breakdown import Breakdown, Line
from .characteristics import characteristic_total
from .context import Making, RuleContext
from .counted_xp import ability_score
from .exposure import exposure, unexposed
from .lessons import (
    CONCENTRATION_CITATION,
    LEAST_ABILITY,
    LEAST_ART,
    asks_whose_subject,
    concentration,
)
from .reading import is_lettered, language_score, latin_hindrance
from .study import Study, source_quality
from .subjects import subject_label, subject_score
from .time_lost import MONTHS_IN_SEASON, NO_TIME_LOST, TimeLost
from .traditions import Hindrance

WRITING_CITATION: Final = Citation(book=DE_BOOK, page=379, verified=True)
#: How long a summa takes, how many tractatus one author has in them, and copying.
COPYING_CITATION: Final = Citation(book=DE_BOOK, page=380, verified=True)
SCRIBE_CITATION: Final = Citation(book=DE_BOOK, page=381, verified=True)

#: The least score in a language to write in it. To write about an Art or an
#: Ability takes as much as to teach it.
LEAST_LANGUAGE: Final = 5
#: What a book's Quality has beside its author's Communication.
BOOK_QUALITY: Final = 6
#: What each Level under half their score adds to a summa's.
PER_ART_LEVEL: Final = 1
PER_ABILITY_LEVEL: Final = 3
#: The points a Level of a summa about an Ability takes; one about an Art takes 1.
ABILITY_LEVEL_POINTS: Final = 5
#: The part of their score that is the most tractatus they can write on it.
SCORE_PER_ART_TRACTATUS: Final = 5
SCORE_PER_ABILITY_TRACTATUS: Final = 2
#: The points a tractatus takes, and a season puts toward one: one for each month.
TRACTATUS_POINTS: Final = MONTHS_IN_SEASON
#: How many times as fast a book is copied quickly as carefully.
QUICK_SPEED: Final = 3
#: What a season of copying puts toward a summa, and each point of the scribe's
#: own Ability adds to it.
CAREFUL_POINTS: Final = 6
CAREFUL_PER_SCRIBE: Final = 1
QUICK_POINTS: Final = 18
QUICK_PER_SCRIBE: Final = 3
#: The scores without which whatever they copy is corrupted.
LEAST_COPIED_LANGUAGE: Final = 3
LEAST_COPIED_LORE: Final = 1

#: What one who may not know of the book is told.
_UNTOLD_WRITTEN: Final = "The book can't be written as planned."
_UNTOLD_COPIED: Final = "The book can't be copied as planned."


def _untold(stops: Hindrance | None, instead: str) -> Hindrance | None:
    """`stops`, with `instead` for one who may not know of the book."""
    return replace(stops, about_another=True, instead=instead) if stops else None


def writer_hindrance(context: RuleContext) -> Hindrance | None:
    """What stops them writing the book."""
    making = context.making
    if making is None:
        stops = _stops("Nobody has said what they write.", WRITING_CITATION)
    elif making.work.goes_on:
        stops = _cant_go_on_writing(context, making)
    elif making.work.begins is None:
        stops = _stops("Nobody has said what they write.", WRITING_CITATION)
    else:
        stops = _cant_begin(context, making, making.work.begins)
    if stops is None and making:
        stops = unexposed(context, making.work.exposure)
    return _untold(stops, _UNTOLD_WRITTEN)


def copier_hindrance(context: RuleContext) -> Hindrance | None:
    """What stops them copying the book. Lacking what `copyist_lacks` names stops
    nobody: the copy is corrupted."""
    making = context.making
    if making is None or not making.sources:
        words = "They don't have this book to copy."
        return _untold(_stops(words, COPYING_CITATION), _UNTOLD_COPIED)
    return _untold(
        _odd_copies(making) or unexposed(context, making.work.exposure), _UNTOLD_COPIED
    )


def maker_gains(context: RuleContext, lost: TimeLost) -> tuple[PlanGain, ...]:
    """What the work exposes them to."""
    making = context.making
    return exposure(context, making.work.exposure, lost) if making else ()


def author_score(
    context: RuleContext, subject: PlanSubject, in_their_subject: bool | None
) -> int:
    """Their score in what they write about, for every rule of writing."""
    lines = concentration(context, subject, in_their_subject)
    return subject_score(context, subject) + sum(line.amount for line in lines)


def may_write_about(context: RuleContext, subject: PlanSubject) -> bool:
    """Whether they know it well enough to write about some part of it."""
    least = LEAST_ART if subject.art else LEAST_ABILITY
    return author_score(context, subject, in_their_subject=True) >= least


def most_level(score: int) -> int:
    """The highest Level of a summa by one with that `score`."""
    return score // 2


def most_tractatus(score: int, subject: PlanSubject) -> int:
    """How many tractatus one with that `score` can write on the subject."""
    per = SCORE_PER_ART_TRACTATUS if subject.art else SCORE_PER_ABILITY_TRACTATUS
    return -(-max(score, 0) // per)


def written_quality(context: RuleContext, new: NewBook) -> Breakdown:
    """The Quality of what they write. A Level under the highest they could give
    a summa adds to it, and at most doubles it."""
    told = characteristic_total(context, "communication", WRITING_CITATION)
    lines = (
        _line("communication", "Communication", told.total, WRITING_CITATION),
        _line("writing", "Writing", BOOK_QUALITY, WRITING_CITATION),
    )
    plain = source_quality(context, Study(source="writing", quality=lines))
    if new.level is None:
        return plain
    score = author_score(context, new.subject, new.in_their_subject)
    per = PER_ART_LEVEL if new.subject.art else PER_ABILITY_LEVEL
    under = max(most_level(score) - new.level, 0)
    if not (more := min(per * under, max(plain.total, 0))):
        return plain
    lower = _line("lower_level", "Lower Level", more, WRITING_CITATION)
    return source_quality(context, Study(source="writing", quality=(*lines, lower)))


def points_needed(book: Book | NewBook) -> int:
    """What it takes, written or copied."""
    if book.level is None:
        return TRACTATUS_POINTS
    return book.level if book.subject.art else ABILITY_LEVEL_POINTS * book.level


def season_points(context: RuleContext, lost: TimeLost = NO_TIME_LOST) -> Breakdown:
    """What a season puts toward the book they work on. Time lost takes as much of
    it as of an Advancement Total (DE p. 379)."""
    making = context.making
    book = _worked_on(making) if making else None
    if making is None or book is None:
        return Breakdown(total_kind="book_points", lines=())
    if book.level is None:
        speed = QUICK_SPEED if making.work.quickly else 1
        points = speed * TRACTATUS_POINTS
        lines = (_line("tractatus", "Tractatus", points, COPYING_CITATION),)
    elif making.sources:
        lines = _copied_points(context, quickly=making.work.quickly)
    else:
        lines = _written_points(context, book.language)
    above = sum(line.amount for line in lines) > 0
    months = [each for each in lost.ratios if each.source_id == "months_lost"]
    return Breakdown(
        total_kind="book_points", lines=lines, ratios=tuple(months) if above else ()
    )


def seasons_to_finish(
    context: RuleContext, lost: TimeLost = NO_TIME_LOST
) -> int | None:
    """How many seasons of the work finish the book, with that much `lost` of the
    first and none of the others cut short; None if they never do."""
    making = context.making
    book = _worked_on(making) if making else None
    if making is None or book is None:
        return None
    points = season_points(context).total
    left = points_needed(book) - (making.begun.points or 0 if making.begun else 0)
    left -= max(season_points(context, lost).total, 0)
    return 1 + max(0, -(-left // points)) if points > 0 else None


def copyist_lacks(context: RuleContext, source: Book) -> tuple[str, ...]:
    """Each score without which a copy of theirs is corrupted, in words."""
    found: list[str] = []
    if language_score(context, source.language) < LEAST_COPIED_LANGUAGE:
        found.append(f"{LEAST_COPIED_LANGUAGE} in {source.language}")
    letters = context.catalog.literacy()
    if letters is not None and not is_lettered(context):
        found.append(f"{LEAST_COPIED_LORE} in {letters.name}")
    subject = source.subject
    about = context.catalog.get(subject.ability_id) if subject.ability_id else None
    ability = about if isinstance(about, Ability) else None
    if subject.art or (ability and ability.protects_from_the_gift):
        theory = context.catalog.magus_default()
        if theory and not _has(context, theory.id):
            found.append(f"{LEAST_COPIED_LORE} in {theory.name}")
    elif ability and ability.type == "supernatural" and ability.own_realm:
        lore = context.catalog.lore_of(ability.own_realm)
        knows = lore is not None and _has(context, lore.id)
        if not knows and subject_score(context, subject) < LEAST_COPIED_LORE:
            either = f"{lore.name} or " if lore else ""
            name = subject_label(context, subject)
            found.append(f"{LEAST_COPIED_LORE} in {either}{name}")
    return tuple(found)


def books_made(context: RuleContext, lost: TimeLost = NO_TIME_LOST) -> tuple[Book, ...]:
    """What a season of it makes for one whom nothing stops: the book they go on
    with, or new ones with no id. One that isn't finished says who is at it."""
    making = context.making
    if making is None:
        return ()
    if making.sources:
        return _copies(context, making, lost)
    if making.begun is not None:
        return (_further(context, making.begun, lost),)
    new = making.work.begins
    if new is None:
        return ()
    who = context.character
    book = Book(
        id="",
        title=new.title,
        kind=new.kind,
        subject=new.subject,
        quality=max(written_quality(context, new).total, 0),
        level=new.level,
        language=new.language,
        author=one_line(who.name) or UNNAMED,
        author_id=who.id,
        character_id=who.id,
    )
    return (_further(context, book, lost),)


def _further(context: RuleContext, book: Book, lost: TimeLost) -> Book:
    """`book` with what the season puts toward it, finished if that is enough."""
    points = (book.points or 0) + max(season_points(context, lost).total, 0)
    if points >= points_needed(book):
        return replace(book, points=None, maker_id=None, is_copy=False)
    copies = bool(context.making and context.making.sources)
    return replace(book, points=points, maker_id=context.character.id, is_copy=copies)


def _copies(context: RuleContext, making: Making, lost: TimeLost) -> tuple[Book, ...]:
    worse = int(making.work.quickly)
    made: list[Book] = []
    for source in making.sources[: _copies_in(making, lost)]:
        spoiled = (
            source.corrupted
            or latin_hindrance(context, source.language) is not None
            or bool(copyist_lacks(context, source))
        )
        quality = max(source.quality - worse, 0)
        if making.begun is not None:
            begun = making.begun
            book = replace(
                begun,
                quality=min(begun.quality, quality),
                corrupted=begun.corrupted or spoiled,
            )
        else:
            book = replace(
                source,
                id="",
                quality=quality,
                corrupted=spoiled,
                character_id=context.character.id,
                covenant_id=None,
            )
        made.append(_further(context, book, lost))
    return tuple(made)


def _copies_in(making: Making, lost: TimeLost) -> int:
    """How many of the copies are made in what is left of the season."""
    left = MONTHS_IN_SEASON - lost.months
    if len(making.sources) == 1:
        return 1
    return -(-len(making.sources) * left // MONTHS_IN_SEASON)


def _worked_on(making: Making) -> Book | NewBook | None:
    return making.begun or making.work.begins or next(iter(making.sources), None)


def _copied_points(context: RuleContext, *, quickly: bool) -> tuple[Line, ...]:
    base = QUICK_POINTS if quickly else CAREFUL_POINTS
    per = QUICK_PER_SCRIBE if quickly else CAREFUL_PER_SCRIBE
    lines = [_line("copying", "Copying", base, COPYING_CITATION)]
    if uses := context.catalog.copying():
        scribing = PlanSubject(ability_id=uses.ability_id, detail=uses.detail)
        if score := subject_score(context, scribing):
            label = subject_label(context, scribing)
            lines.append(_line("scribe", label, per * score, COPYING_CITATION))
    return tuple(lines)


def _written_points(context: RuleContext, language: str) -> tuple[Line, ...]:
    told = characteristic_total(context, "communication", COPYING_CITATION)
    spoken = language_score(context, language)
    return (
        _line("communication", "Communication", told.total, COPYING_CITATION),
        _line("language", language, spoken, COPYING_CITATION),
    )


def _cant_go_on_writing(context: RuleContext, making: Making) -> Hindrance | None:
    if making.begun is None:
        return _stops("They have no such book to go on with.", WRITING_CITATION)
    return _cant_write_in(context, making.begun.language) or _gets_nowhere(context)


def _cant_begin(context: RuleContext, making: Making, new: NewBook) -> Hindrance | None:
    subject = new.subject
    if subject.ability_id is not None:
        ability = context.catalog.get(subject.ability_id)
        if not isinstance(ability, Ability):
            return _stops("The catalog has no such Ability.", WRITING_CITATION)
        if why := blank_problem(ability, subject.detail):
            return _stops(why, ability.citation)
    if new.in_their_subject is None and asks_whose_subject(context, subject):
        words = "Say whether the book is on the subject they concentrate on."
        return _stops(words, CONCENTRATION_CITATION)
    score = author_score(context, subject, new.in_their_subject)
    least = LEAST_ART if subject.art else LEAST_ABILITY
    if score < least:
        label = subject_label(context, subject)
        words = f"They need a score of {least} in {label} to write about it."
        return _stops(words, WRITING_CITATION)
    if stops := _cant_write_in(context, new.language):
        return stops
    if new.level is None:
        return _too_many(making, new, most_tractatus(score, subject))
    if new.level > most_level(score):
        words = (
            f"With a score of {score} they can write a summa of Level "
            f"{most_level(score)} at most."
        )
        return _stops(words, WRITING_CITATION)
    return _gets_nowhere(context)


def _cant_write_in(context: RuleContext, language: str) -> Hindrance | None:
    if stops := latin_hindrance(context, language):
        return replace(stops, words=f"{stops.words}.")
    if language_score(context, language) < LEAST_LANGUAGE:
        words = f"They need a score of {LEAST_LANGUAGE} in {language} to write in it."
        return _stops(words, WRITING_CITATION)
    if not is_lettered(context):
        letters = context.catalog.literacy()
        name = letters.name if letters else "reading"
        words = f"They need a score of {LEAST_COPIED_LORE} in {name} to write."
        return _stops(words, WRITING_CITATION)
    return None


def _gets_nowhere(context: RuleContext) -> Hindrance | None:
    if season_points(context).total > 0:
        return None
    words = "Their Communication leaves them nothing to put toward it each season."
    return _stops(words, COPYING_CITATION)


def _too_many(making: Making, new: NewBook, most: int) -> Hindrance | None:
    if new.title.casefold() in making.written:
        words = "They write a tractatus with this title already."
        return _stops(words, COPYING_CITATION)
    if len(making.written) >= most:
        words = f"Their score lets them write at most {most} tractatus on it."
        return _stops(words, COPYING_CITATION)
    return None


def _odd_copies(making: Making) -> Hindrance | None:
    """What of the book they go on with, or of what they copy together, doesn't
    fit."""
    first, work = making.sources[0], making.work
    if len(making.sources) > 1 and not (
        work.quickly and all(each.kind == "tractatus" for each in making.sources)
    ):
        words = "Only tractatus copied quickly are copied several in a season."
        return _stops(words, COPYING_CITATION)
    if not work.goes_on:
        return None
    begun = making.begun
    if begun is None:
        return _stops("They have no such copy to go on with.", COPYING_CITATION)
    if len(making.sources) > 1 or not is_copied_from(begun, first, making.copied):
        words = "The copy they have begun is of another book."
        return _stops(words, COPYING_CITATION)
    return None


def is_copied_from(begun: Book, source: Book, copied: Collection[Book]) -> bool:
    """Whether the unfinished copy `begun` can go on from `source`: one of those
    `copied` into it so far, or another that says the same. With none of them at
    hand, only the title of the copy tells, and it may have been given another."""
    if (begun.kind, begun.subject.key, begun.level) != (
        source.kind,
        source.subject.key,
        source.level,
    ):
        return False
    says = source.title.casefold(), source.author
    return any(
        says == (each.title.casefold(), each.author) for each in copied or (begun,)
    )


def _stops(words: str, citation: Citation) -> Hindrance:
    return Hindrance(words=words, citation=citation)


def _has(context: RuleContext, ability_id: str) -> bool:
    held = ability_held(context.character, ability_id, "")
    return ability_score(context, held) >= LEAST_COPIED_LORE


def _line(source_id: str, label: str, amount: int, citation: Citation) -> Line:
    return Line(source_id=source_id, label=label, amount=amount, citation=citation)
