"""Adding, editing, deleting and giving a book, as Commands.

A book is its holder's: whoever runs or plays them changes it, and its Diary
lines are about them. The character who wrote it may be one the asker can't
read, so nothing said here names them or tells that the book has one."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Final

from ..catalog import Ability
from ..diary_lines import DiaryLine, DiarySource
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
from ..seats import Viewer, readable, reads, seen
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, refuse_unread

_KEEPS_AUTHOR: Final = "A book still being written keeps its author."
#: Why an unfinished book is handed to nobody.
KEEPS_HOLDER: Final = "A book still being written stays with whoever has it."
_KEEPS_WORK: Final = (
    "A book still being written keeps its kind, subject, Level and language."
)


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
            refuse_too_many(change, holder)
        author = one_line(self.author)
        if old and (
            why := why_kept(
                old,
                kind=self.kind,
                subject=self.subject,
                level=self.level,
                language=self.language,
                author=author,
                holder_id=self.holder_id,
            )
        ):
            raise Refusal(why)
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
                maker_id=old.maker_id if old else None,
                is_copy=old.is_copy if old else False,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error


def why_kept(
    old: Book,
    *,
    kind: BookKind,
    subject: PlanSubject,
    level: int | None,
    language: str,
    author: str,
    holder_id: str,
) -> str:
    """Why `old` can't be changed to that while it is unfinished; empty if it
    can."""
    if old.points is None:
        return ""
    if one_line(author) != old.author:
        return _KEEPS_AUTHOR
    # What is put toward it was counted for these.
    work = old.kind, old.subject.key, old.level, old.language
    if work != (kind, subject.key, level, one_line(language)):
        return _KEEPS_WORK
    # Its maker would go on with one they may no longer know of.
    return KEEPS_HOLDER if holder_id != old.holder_id else ""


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
        whose = f"{holder.name or UNNAMED}'s book"
        source = DiarySource(
            record_ids=frozenset({old.id}), unnamed=f"{whose} was deleted."
        )
        words = f"{whose} {old.title} was deleted."
        return DiaryLine(words, "book", named=unknown, source=source)


@dataclass(frozen=True, slots=True, kw_only=True)
class GiveBook(Command):
    """Hand a character's book to another the asker knows of, who need not be one
    they have a say over. No other record is changed, so none need be read."""

    line_kind = "book given"
    read: RecordsRead
    book_id: str
    receiver_id: str

    def apply(self, change: Change) -> DiaryLine:
        book = _book(change, self.read, self.book_id)
        giver = _holder(change.saga, book.holder_id)
        if not isinstance(giver, Character):
            raise Refusal("Only a character gives a book.")
        if giver.play_state == "In Creation":
            raise Refusal("A character In Creation gives no books yet.")
        if book.points is not None:
            raise Refusal(KEEPS_HOLDER)
        if self.receiver_id == giver.id:
            raise Refusal("Give it to someone else.")
        found = seen(change.viewer, change.saga, self.receiver_id)
        if found is None or not isinstance(found.record, Character):
            raise Refusal("There is no such character to give it to.")
        receiver = found.record
        refuse_too_many(change, receiver)
        change.write.put(replace(book, character_id=receiver.id))
        by, to = giver.name or UNNAMED, receiver.name or UNNAMED
        source = DiarySource(
            record_ids=frozenset({book.id}), unnamed=f"{by} gave a book to {to}."
        )
        words = f"{by} gave {book.title} to {to}."
        return DiaryLine(words, self.line_kind, source=source)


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


def refuse_too_many(change: Change, holder: Character | Covenant) -> None:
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
