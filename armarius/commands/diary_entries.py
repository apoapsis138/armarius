"""Typing an entry in a character's Diary, editing it, Removing it and Putting it
Back, as Commands (ADR 0048). None changes a record, so no open form goes stale and
Undo Advance takes none of them back.

Who may is asked of the entry itself (`permissions.py`), so one that isn't there, one
of Armarius's own and somebody else's are all refused in the same words.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar

from ..calendarium import day_in_words
from ..diary_lines import (
    MOST_TYPED_IN_USE,
    Activity,
    TypedText,
    tidied_longer_text,
)
from ..records import UNNAMED, Character, SagaDate, one_line
from ..store import DiaryEntry
from .command import Change, Command, RecordsRead, Refusal, actor_name


@dataclass(frozen=True, slots=True, kw_only=True)
class DiaryEntryCommand(Command):
    """A change to one typed entry. It is its own account: the writer keeps no
    other of it."""

    writes_diary: ClassVar[bool] = False
    read: RecordsRead = field(init=False, default=RecordsRead({}))
    character_id: str

    def apply(self, change: Change) -> str:
        self.change_entry(change)
        return ""

    @abstractmethod
    def change_entry(self, change: Change) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class _HeldEntry(DiaryEntryCommand):
    """A change to an entry as it was read."""

    entry_id: str
    version: int

    def held(self, change: Change, *, removed: bool) -> DiaryEntry:
        """It, unless it has changed since it was read."""
        entry = change.saga.typed_entry(self.character_id, self.entry_id)
        typed = entry and entry.typed
        if (
            entry is None
            or typed is None
            or typed.version != self.version
            or (typed.removed is not None) is not removed
        ):
            raise Refusal("That entry has changed since it was read.", reason="stale")
        return entry


def as_typed(
    date: SagaDate,
    words: str,
    activity: Activity | None,
    longer_text: str,
    *,
    today: SagaDate,
    was: SagaDate | None = None,
) -> TypedText:
    """What was typed, tidied; ValueError if a Diary can't keep it. An entry left
    ahead of today by Undo Advance may keep the day it `was`."""
    typed = TypedText(
        date=date,
        words=one_line(words),
        activity=activity,
        longer_text=tidied_longer_text(longer_text),
    )
    if typed.date > today and typed.date != was:
        raise ValueError(
            f"The saga is at {day_in_words(today)}, and an entry can't be later."
        )
    return typed


def _tidied(
    asked: AddDiaryEntry | EditDiaryEntry, change: Change, was: SagaDate | None = None
) -> TypedText:
    today = change.saga.info().date
    said = asked.date, asked.words, asked.activity, asked.longer_text
    try:
        return as_typed(*said, today=today, was=was)
    except ValueError as error:
        raise Refusal(str(error)) from error


def _refuse_full(change: Change, character_id: str) -> None:
    if change.saga.typed_in_use(character_id) >= MOST_TYPED_IN_USE:
        who = change.saga.get(Character, character_id).record.name or UNNAMED
        raise Refusal(diary_is_full(who))


def diary_is_full(name: str) -> str:
    return (
        f"{name}'s Diary has {MOST_TYPED_IN_USE:,} entries in use, the most it "
        "holds. Remove one before adding another."
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddDiaryEntry(DiaryEntryCommand):
    date: SagaDate
    words: str
    activity: Activity | None = None
    longer_text: str = ""

    def change_entry(self, change: Change) -> None:
        typed = _tidied(self, change)
        _refuse_full(change, self.character_id)
        change.write.type_entry(
            actor_name(self.actor),
            self.character_id,
            typed,
            as_player=change.viewer.role == "player",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditDiaryEntry(_HeldEntry):
    """Say all of an entry again. What it said before isn't kept."""

    date: SagaDate
    words: str
    activity: Activity | None = None
    longer_text: str = ""

    def change_entry(self, change: Change) -> None:
        was = self.held(change, removed=False)
        typed = _tidied(self, change, was.date)
        change.write.edit_entry(self.character_id, self.entry_id, typed)


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveDiaryEntry(_HeldEntry):
    """Take an entry out of use. Only so many Removed are kept of a character, and
    the one Removed longest ago is then erased."""

    def change_entry(self, change: Change) -> None:
        self.held(change, removed=False)
        change.write.remove_entry(
            self.character_id,
            self.entry_id,
            actor_name(self.actor),
            as_player=change.viewer.role == "player",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PutBackDiaryEntry(_HeldEntry):
    def change_entry(self, change: Change) -> None:
        self.held(change, removed=True)
        _refuse_full(change, self.character_id)
        change.write.put_back_entry(self.character_id, self.entry_id)
