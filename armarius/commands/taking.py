"""Taking and dropping one Virtue or Flaw, as Commands (DE pp. 61-63)."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, replace
from typing import ClassVar

from ..catalog import EntryRef, VirtueOrFlaw
from ..records import Character, SupernaturalRealm
from ..rules import (
    VIRTUE_AND_FLAW_CHECKS,
    Pick,
    RuleContext,
    check_supernatural_abilities,
    drop_entry,
    held_copy,
    take_with_gifts,
)
from .command import Change, Command, RecordsRead, Refusal
from .creation import FinishSteps, as_player_sees, read_character

_STEPS: FinishSteps[RuleContext] = FinishSteps(
    checks=(*VIRTUE_AND_FLAW_CHECKS, check_supernatural_abilities)
)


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

    @abstractmethod
    def named(self, character: Character) -> EntryRef:
        """The entry it is about. ValueError if they have none it can be."""

    @abstractmethod
    def changed(self, context: RuleContext) -> Character:
        """The character after it. ValueError if it can't be done."""

    def apply(self, change: Change) -> str:
        context = read_character(
            change.saga, change.catalog, self.read, self.character_id
        )
        try:
            named = self.named(context.character)
            entry = change.catalog.get(named.id)
            if not isinstance(entry, VirtueOrFlaw):
                raise Refusal("The catalog has no such Virtue or Flaw.")
            character = self.changed(context)
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(character)
        if character.play_state == "In Creation":
            shown = as_player_sees(replace(context, character=character), change.saga)
            change.checks.extend(_STEPS.check(shown))
        label = entry.label(named.detail)
        return f"{label} was {self.done} {character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeVirtueOrFlaw(_EntryCommand):
    """Take one for a character, with what it gives them for free, `picks`
    answering the choices it offers. What breaks a limit of creation is saved
    and marked; one more than the entry says may be taken is refused, and so is
    a pick that answers none of its choices or a realm it can't be of."""

    done: ClassVar[str] = "taken for"
    entry: EntryRef
    picks: tuple[Pick, ...] = ()
    #: The realm a Supernatural one is to be of, if they say.
    realm: SupernaturalRealm | None = None

    def named(self, character: Character) -> EntryRef:
        return self.entry

    def changed(self, context: RuleContext) -> Character:
        return take_with_gifts(context, self.entry, self.picks, realm=self.realm)


@dataclass(frozen=True, slots=True, kw_only=True)
class DropVirtueOrFlaw(_EntryCommand):
    """Drop the copy they hold with that id, and all it gave them. One the
    catalog no longer has is only the storyguide's to take off, by an edit."""

    done: ClassVar[str] = "dropped from"
    copy_id: str

    def named(self, character: Character) -> EntryRef:
        held = held_copy(character, self.copy_id)
        if held is None:
            raise ValueError("They don't have that Virtue or Flaw.")
        return EntryRef(id=held.id, detail=held.detail)

    def changed(self, context: RuleContext) -> Character:
        return drop_entry(context.character, self.copy_id)
