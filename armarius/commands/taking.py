"""Taking and dropping one Virtue or Flaw, as Commands (DE pp. 61-63)."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, replace
from typing import ClassVar

from ..catalog import EntryRef, VirtueOrFlaw
from ..records import Character
from ..rules import (
    VIRTUE_AND_FLAW_CHECKS,
    RuleContext,
    drop_entry,
    held_copy,
    take_entry,
)
from .command import Change, Command, RecordsRead, Refusal
from .creation import as_player_sees, read_character


@dataclass(frozen=True, slots=True, kw_only=True)
class _EntryCommand(Command):
    """Pattern: Template Method. Each says only what it does to the character.

    In Creation the answer says how the character then stands. In Play it is
    their storyguide's ruling, and nothing is checked."""

    discloses: ClassVar[bool] = True
    #: What was done, for the Diary: "Tough was taken for Darius."
    done: ClassVar[str]
    read: RecordsRead
    character_id: str
    entry: EntryRef

    @abstractmethod
    def changed(self, context: RuleContext) -> Character:
        """The character after it. ValueError if it can't be done."""

    def apply(self, change: Change) -> str:
        context = read_character(
            change.saga, change.catalog, self.read, self.character_id
        )
        entry = change.catalog.get(self.entry.id)
        if not isinstance(entry, VirtueOrFlaw):
            raise Refusal("The catalog has no such Virtue or Flaw.")
        try:
            character = self.changed(context)
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(character)
        if character.play_state == "In Creation":
            shown = as_player_sees(replace(context, character=character), change.saga)
            stands = (check(shown) for check in VIRTUE_AND_FLAW_CHECKS)
            change.checks.extend(check for check in stands if check)
        label = entry.label(self.entry.detail)
        return f"{label} was {self.done} {character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeVirtueOrFlaw(_EntryCommand):
    """Take one for a character. What breaks a limit of creation is saved and
    marked; a second copy of one that may be taken only once is refused."""

    done: ClassVar[str] = "taken for"

    def changed(self, context: RuleContext) -> Character:
        return take_entry(context, self.entry)


@dataclass(frozen=True, slots=True, kw_only=True)
class DropVirtueOrFlaw(_EntryCommand):
    """Drop the copy `held_copy` finds. One the catalog no longer has is only
    the storyguide's to take off, by an edit."""

    done: ClassVar[str] = "dropped from"

    def changed(self, context: RuleContext) -> Character:
        taken = held_copy(context.character, self.entry)
        if taken is None:
            raise ValueError("They don't have that Virtue or Flaw.")
        return drop_entry(context.character, taken)
