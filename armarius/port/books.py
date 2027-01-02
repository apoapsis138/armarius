"""The books someone has, as their sheet lists them, and the forms that add,
change and delete one (DE p. 378)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from types import MappingProxyType
from typing import Final, cast

from ..calendarium import season_of
from ..catalog import Ability, Catalog
from ..commands import (
    AddBook,
    Command,
    DeleteBook,
    EditBook,
    RecordsRead,
    in_their_year,
    opened,
)
from ..commands.books import why_kept
from ..records import (
    ARTS,
    UNNAMED,
    Activity,
    Book,
    BookKind,
    Character,
    Covenant,
    PlanSubject,
    one_line,
)
from ..rules import (
    RuleContext,
    gains_label,
    has_days,
    season_gains,
    season_hindrance,
    subject_label,
    unread_subjects,
)
from ..seats import Viewer, readable, reads, seen
from ..store import SagaReads
from .entry_choices import Asking, asks_through
from .forms import Act, Answer, Asked, FormRequest, Question
from .season_questions import subject_key, subjects_listed, which_subject
from .sheet import Entry, Fact, Remark, SectionView, Summary
from .subject import Subject, subject

_KINDS: Final[Mapping[BookKind, str]] = MappingProxyType(
    {"summa": "Summa", "tractatus": "Tractatus"}
)
BOOK_COLUMNS: Final = (
    "Title",
    "Kind",
    "Subject",
    "Level",
    "Quality",
    "Language",
    "Author",
    "Condition",
)
BOOK_FIGURES: Final = ("Level", "Quality")
#: What the author of a book is called while nobody has said.
NO_AUTHOR: Final = "Unknown"
#: What most books are written in.
USUAL_LANGUAGE: Final = "Latin"
#: What a new book starts at: the Quality most authors manage, and the lowest
#: Level there is.
_QUALITY, _LEVEL = 6, 1

type _Holder = Character | Covenant


def books_of(
    saga: SagaReads, viewer: Viewer, character_id: str, *, for_players: bool = False
) -> tuple[Book, ...]:
    """The books a character has that `viewer` may read, by title. What is still
    being written is left out `for_players`, since only some may read of it."""
    with saga.snapshot():
        held = [
            each.record
            for each in saga.books(character_id=character_id)
            if reads(viewer, saga, each.record)
            and not (for_players and each.record.points is not None)
        ]
    return tuple(sorted(held, key=lambda each: (each.title.casefold(), each.id)))


def would_teach(
    saga: SagaReads, context: RuleContext, books: tuple[Book, ...]
) -> dict[str, str]:
    """What a season with each would give the character as they are now, or why it
    would give nothing, by the book's id. That another has it is left out. One
    they can't read may teach them any of several things in its place."""
    if not has_days(context.character) or not books:
        return {}
    said: dict[str, str] = {}
    season = season_of(context.saga.date)
    with saga.snapshot():
        context = in_their_year(saga, context, season)
        copies = opened(saga, context, books)
    for each in copies:
        around = replace(context, reading=each.reading(season, shared=True))
        subjects = unread_subjects(around, each.book) or (each.book.subject,)
        reads = [Activity(name="reading", subjects=(it,)) for it in subjects]
        stops = [season_hindrance(around, it) for it in reads]
        gives = [
            gains_label(around, season_gains(around, it))
            for it, stopped in zip(reads, stops, strict=True)
            if stopped is None
        ]
        why = next((f"✘ {it.words}" for it in stops if it), "")
        said[each.book.id] = ", or ".join(filter(None, gives)) or why
    return said


def _entry(context: RuleContext, book: Book, gives: str) -> Entry:
    """Its row, and all that is said of it, such as what a season with it
    `gives`."""
    said = {
        "Kind": _KINDS[book.kind],
        "Subject": subject_label(context, book.subject),
        "Level": "" if book.level is None else str(book.level),
        "Quality": str(book.quality),
        "Language": book.language,
        "Author": book.author or NO_AUTHOR,
    }
    all_said = {**said, "Would give": "" if book.corrupted else gives}
    useless = Remark(mark="✘", words="Corrupted, so nobody can learn from it.")
    return Entry(
        key=book.id,
        cells=(book.title, *said.values(), "✘ Corrupted" if book.corrupted else ""),
        details=Summary(
            title=book.title,
            facts=tuple(
                Fact(label=label, value=value)
                for label, value in all_said.items()
                if value
            ),
            remarks=(useless,) if book.corrupted else (),
        ),
    )


def with_books(
    found: Subject,
    listed: SectionView,
    *,
    held: tuple[Book, ...],
    teaches: Mapping[str, str],
) -> SectionView:
    """The books they have, with what each `teaches` them and what may be done
    there by whoever runs or plays them."""
    entries = tuple(
        _entry(found.context, each, teaches.get(each.id, "")) for each in held
    )
    if found.standing == "anyone":
        return replace(listed, entries=entries)
    who = found.character.id

    def acts(book_id: str) -> tuple[Act, ...]:
        its = {"character_id": who, "book_id": book_id}
        return (
            Act(label="Edit", form=EditBookForm(**its)),
            Act(label="Delete", form=DeleteBookForm(**its), intent="take_off"),
        )

    return replace(
        listed,
        entries=tuple(replace(each, acts=acts(each.key)) for each in entries),
        acts=(Act(label="Add Book", form=AddBookForm(character_id=who)),),
        entry_acts=("Edit", "Delete"),
    )


def _holders(saga: SagaReads, viewer: Viewer) -> dict[str, _Holder]:
    """Everyone whose books `viewer` may change, by id: the characters, then the
    covenants, each by name."""
    theirs = [
        each
        for kind in (Character, Covenant)
        for each in readable(saga, kind, viewer)
        if viewer.standing(each) != "anyone"
    ]
    theirs.sort(
        key=lambda each: (isinstance(each, Covenant), each.name.casefold(), each.id)
    )
    return {each.id: each for each in theirs}


def _subjects(catalog: Catalog, was: Book | None) -> dict[str, PlanSubject]:
    """All a book may be about, by what it is picked by: what it `was` about,
    the Arts, and every Ability."""
    abilities = [e.id for e in catalog.entries.values() if isinstance(e, Ability)]
    every = [
        *([was.subject] if was else []),
        *(PlanSubject(art=each) for each in ARTS),
        *(PlanSubject(ability_id=each) for each in abilities),
    ]
    return {subject_key(each): each for each in every}


def _asks(
    found: Subject, holders: Mapping[str, _Holder], was: Book | None
) -> Callable[[Asking], Book | None]:
    """What asks for a book, starting from how it `was`, and gives the one the
    answers make; None while they make none."""
    subjects = _subjects(found.context.catalog, was)
    listed = subjects_listed(found.context, subjects)
    # A book is about the subject whatever its holder's score in it.
    listing = replace(
        listed, entries=tuple(replace(each, alone="") for each in listed.entries)
    )

    def asks(asking: Asking) -> Book | None:
        title = asking.words(
            "title", "Title", was.title if was else "", "Say what it is called."
        )
        kind = asking.pick("kind", "Kind", {**_KINDS}, was.kind if was else "summa")
        about = asking.picked(
            Question(
                key="subject",
                label="Subject",
                kind="pick",
                now=subject_key(was.subject) if was else "",
                listing=listing,
                opens="Choose the Subject",
                example="(choose the subject...)",
            )
        )
        what = which_subject(asking, "subject", subjects.get(about))
        level = None
        if kind == "summa":
            level = asking.number("level", "Level", (was and was.level) or _LEVEL)
        quality = asking.number("quality", "Quality", was.quality if was else _QUALITY)
        language = asking.words(
            "language",
            "Language",
            was.language if was else USUAL_LANGUAGE,
            "Say what language it is in.",
        )
        author = asking.words("author", "Author", was.author if was else "")
        holder = asking.pick(
            "holder",
            "Held by",
            {each.id: each.name or UNNAMED for each in holders.values()},
            was.holder_id if was else found.character.id,
        )
        corrupted = asking.yes(
            "corrupted", "Corrupted", now=was.corrupted if was else False
        )
        if what is None or asking.problem or asking.unmade:
            return None
        by_character = isinstance(holders[holder], Character)
        if was and (
            why := why_kept(
                was,
                kind=cast("BookKind", kind),
                subject=what,
                level=level,
                language=language,
                author=author,
                holder_id=holder,
            )
        ):
            asking.wrong(why)
            return None
        try:
            return Book(
                id=was.id if was else "",
                title=one_line(title),
                kind=cast("BookKind", kind),
                subject=what,
                level=level,
                quality=quality,
                language=one_line(language),
                author=one_line(author),
                character_id=holder if by_character else None,
                covenant_id=None if by_character else holder,
                corrupted=corrupted,
                points=was.points if was else None,
            )
        except ValueError as wrong:
            asking.wrong(str(wrong))
            return None

    return asks


def _form(
    found: Subject,
    holders: Mapping[str, _Holder],
    was: Book | None,
    *,
    title: str,
    confirm: str,
    saves: Callable[..., Command],
) -> FormRequest:
    """A form for a book, which `saves` it: `AddBook`, or `EditBook` of one."""
    asks_for = _asks(found, holders, was)

    def build(answers: Mapping[str, Answer]) -> Command:
        asking = Asking(found.context, answers)
        if (book := asks_for(asking)) is None:
            raise ValueError(asking.problem or "Say what the book is about.")
        return saves(
            actor=found.actor,
            holder_id=book.holder_id,
            title=book.title,
            kind=book.kind,
            subject=book.subject,
            quality=book.quality,
            level=book.level,
            language=book.language,
            author=book.author,
            corrupted=book.corrupted,
        )

    return FormRequest(
        title=title,
        asks=asks_through(found.context, asks_for),
        build=build,
        confirm=confirm,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddBookForm:
    """A book for a character to have, or another whose books the asker
    changes."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = subject(saga, viewer, self.character_id, catalog, play_state=None)
            if found is None:
                return None
            holders = _holders(saga, viewer)
        return _form(
            found, holders, None, title="Add a Book", confirm="Add", saves=AddBook
        )


def _found(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog, book_id: str
) -> tuple[Subject, Book, RecordsRead] | None:
    """The character and one book they have; None if `viewer` may not change it
    or it is gone."""
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    stored = seen(viewer, saga, book_id)
    if found is None or stored is None or not isinstance(stored.record, Book):
        return None
    if stored.record.character_id != character_id:
        return None
    return found, stored.record, RecordsRead({book_id: stored.version})


@dataclass(frozen=True, slots=True, kw_only=True)
class EditBookForm:
    """All that is said of a book someone has, and who is to have it."""

    character_id: str
    book_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            got = _found(saga, viewer, self.character_id, catalog, self.book_id)
            if got is None:
                return None
            holders = _holders(saga, viewer)
        found, was, read = got
        saves = partial(EditBook, read=read, book_id=was.id)
        title = f"Edit {was.title}"
        return _form(found, holders, was, title=title, confirm="Save", saves=saves)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteBookForm:
    """Whether to delete a book someone has."""

    character_id: str
    book_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            got = _found(saga, viewer, self.character_id, catalog, self.book_id)
        if got is None:
            return None
        found, gone, read = got
        return FormRequest(
            title="Are you sure?",
            asks=lambda _: Asked(questions=(), says=f"Delete {gone.title}?"),
            build=lambda _: DeleteBook(actor=found.actor, read=read, book_id=gone.id),
            confirm="Delete",
        )
