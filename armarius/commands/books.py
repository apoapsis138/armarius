"""Adding, editing and deleting a book, as Commands.

A book is its holder's: whoever runs or plays them changes it, and its Diary
lines are about them. The character who wrote it may be one the asker can't
read, so nothing said here names them or tells that the book has one."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from ..catalog import Ability
from ..diary_lines import DiaryLine
from ..records import (
    MOST_BOOKS,
    UNNAMED,
    Book,
    BookKind,
    Character,
    Covenant,
    PlanSubject,
    one_line,
)
from ..rules.abilities import blank_problem
from ..seats import Viewer, readable, reads
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_unread

KEEPS_AUTHOR: Final = "A book still being written keeps its author."


@dataclass(frozen=True, slots=True, kw_only=True)
class _SaidBook(Command):
    """What a book is to be, in full. Who wrote it, as a character, and how far it
    is written are never the asker's to say."""

    line_kind = "book"

    #: The character or covenant who is to have it.
    holder_id: str
    title: str
    kind: BookKind
    subject: PlanSubject
    quality: int
    #: A summa's alone.
    level: int | None = None
    language: str
    author: str = ""
    corrupted: bool = False

    def _said(self, change: Change, old: Book | None) -> Book:
        """The book as it is to be. What the asker isn't told of `old` is kept."""
        holder = _holder(change.saga, self.holder_id)
        if old is None or old.subject != self.subject:
            _refuse_unknown_subject(change, self.subject)
        if old is None or old.holder_id != self.holder_id:
            _refuse_too_many(change, holder)
        author = one_line(self.author)
        if old and old.points is not None and author != old.author:
            raise Refusal(KEEPS_AUTHOR)
        try:
            return Book(
                id=old.id if old else "",
                title=one_line(self.title),
                kind=self.kind,
                subject=self.subject,
                quality=self.quality,
                level=self.level,
                language=one_line(self.language),
                author=author,
                author_id=old.author_id
                if old and old.author == author
                else _author_id(change, author),
                character_id=holder.id if isinstance(holder, Character) else None,
                covenant_id=holder.id if isinstance(holder, Covenant) else None,
                corrupted=self.corrupted,
                points=old.points if old else None,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error


@dataclass(frozen=True, slots=True, kw_only=True)
class AddBook(_SaidBook):
    """Give a character or a covenant a book."""

    read: RecordsRead = field(init=False, default=RecordsRead({}))

    def apply(self, change: Change) -> DiaryLine:
        new = self._said(change, None)
        made_id = change.write.create(new)
        words = f"The book {new.title} was added. {_has_it(change.saga, new)}"
        return DiaryLine(words, "book", named=frozenset({made_id}))


@dataclass(frozen=True, slots=True, kw_only=True)
class EditBook(_SaidBook):
    """Say a book again in full, or hand it on to another holder."""

    read: RecordsRead
    book_id: str

    def apply(self, change: Change) -> DiaryLine:
        old = _book(change, self.read, self.book_id)
        new = self._said(change, old)
        change.write.put(new)
        renamed = "" if new.title == old.title else f", and is called {new.title}"
        has_it = _has_it(change.saga, new)
        words = f"The book {old.title} was changed{renamed}. {has_it}"
        return DiaryLine(words, "book", named=frozenset({old.id}))


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteBook(Command):
    """Take a book out of the saga. A season planned for reading it is left with
    no book, and nobody is told, as its reader may be hidden from the asker."""

    line_kind = "book"
    read: RecordsRead
    book_id: str

    def apply(self, change: Change) -> DiaryLine:
        old = _book(change, self.read, self.book_id)
        holder = _holder(change.saga, old.holder_id)
        known = old.points is None or (
            isinstance(holder, Character)
            and reads(Viewer(holder.owner, "player"), change.saga, old)
        )
        delete_book(change, old)
        # A player reads no line that names what is gone, so it is named only if
        # somebody else was still writing it.
        unknown = frozenset[str]() if known else frozenset({old.id})
        words = f"{holder.name or UNNAMED}'s book {old.title} was deleted."
        return DiaryLine(words, "book", named=unknown)


def delete_book(change: Change, book: Book) -> None:
    change.write.forget_book(book.id)
    change.write.delete(Book, book.id)


def _book(change: Change, read: RecordsRead, book_id: str) -> Book:
    refuse_unread(book_id, read)
    if len(read.versions) > 1:
        raise Refusal("A book's change reads that book and nothing else.")
    return change.saga.get(Book, book_id).record


def _holder(saga: SagaReads, holder_id: str) -> Character | Covenant:
    stored = saga.look_up(holder_id)
    if stored is None or not isinstance(stored.record, Character | Covenant):
        raise Refusal("Only a character or a covenant holds a book.")
    return stored.record


def _has_it(saga: SagaReads, book: Book) -> str:
    return f"{_holder(saga, book.holder_id).name or UNNAMED} has it."


def _refuse_too_many(change: Change, holder: Character | Covenant) -> None:
    """Of the books the asker can read, so that it never tells of another."""
    held = (
        each
        for each in readable(change.saga, Book, change.viewer)
        if each.holder_id == holder.id
    )
    if sum(1 for _ in held) >= MOST_BOOKS:
        raise Refusal(f"Nobody holds more than {MOST_BOOKS} books.")


def _refuse_unknown_subject(change: Change, subject: PlanSubject) -> None:
    if subject.ability_id is None:
        return
    ability = change.catalog.get(subject.ability_id)
    if not isinstance(ability, Ability):
        raise Refusal("The catalog has no such Ability.")
    if why := blank_problem(ability, subject.detail):
        raise Refusal(why)


def _author_id(change: Change, author: str) -> str | None:
    """The one character the asker can read who goes by `author`. None if there
    is none, or more than one."""
    if not author:
        return None
    named = [
        each.id
        for each in readable(change.saga, Character, change.viewer)
        if one_line(each.name) == author
    ]
    return named[0] if len(named) == 1 else None
