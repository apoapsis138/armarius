"""Spending, awarding and raising Confidence, as Commands (DE p. 29)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..records import Character
from ..rules import (
    NO_AURA,
    RuleContext,
    award_confidence,
    is_dead,
    raise_confidence_score,
    spend_confidence,
)
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read
from .rolling import RollCommand

#: The longest account of a story event, so the Diary entry stays a line.
MOST_NOTE = 500


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendConfidence(Command):
    """Add 3 for each point to the latest roll its asker made for a
    character, and judge it and what it did again.
    It names the roll, so it never lands on one made since."""

    read: RecordsRead
    character_id: str
    roll_id: str
    points: int

    def apply(self, change: Change) -> str:
        context = _context(change, self.read, self.character_id)
        held = change.latest_rolls.get(self.character_id)
        made_by = held.command if held else None
        rolled = made_by if isinstance(made_by, RollCommand) else None
        if is_dead(context.character) and not (rolled and rolled.may_kill):
            raise Refusal(f"{context.character.name} is dead.")
        # A roll someone else asked for is answered as one never made.
        if held is None or held.id != self.roll_id:
            raise Refusal("That roll can no longer have Confidence spent on it.")
        try:
            after, amended = spend_confidence(context, held.roll, self.points)
            shown = replace(held.shown, confidence_points=amended.confidence_points)
        except ValueError as error:
            raise Refusal(str(error)) from error
        told = ""
        if rolled is not None:
            after, told = rolled.reconsidered(change, after, held, amended)
        change.write.put(after)
        change.rolls.append(replace(held, roll=amended, shown=shown))
        spent = f"{after.name} spent {_points(self.points)} on a roll."
        return f"{spent} {told}" if told else spent


@dataclass(frozen=True, slots=True, kw_only=True)
class AwardConfidence(Command):
    """Give a character Confidence Points for a session."""

    read: RecordsRead
    character_id: str
    #: All of them, the two reasons below included.
    points: int
    difficult_task: int = 0
    bonus: int = 0

    def apply(self, change: Change) -> str:
        context = _context(change, self.read, self.character_id)
        try:
            after = award_confidence(
                context,
                self.points,
                difficult_task=self.difficult_task,
                bonus=self.bonus,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(after)
        return f"{after.name} was awarded {_points(self.points)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class RaiseConfidenceScore(Command):
    """Raise a character's Confidence Score by one."""

    read: RecordsRead
    character_id: str
    #: The story event that raised it, for the Diary.
    note: str

    def apply(self, change: Change) -> str:
        context = _context(change, self.read, self.character_id)
        note = " ".join(self.note.split())
        if not note:
            raise Refusal("Say which story event raised the Confidence Score.")
        if len(note) > MOST_NOTE:
            raise Refusal(
                f"A story event is described in at most {MOST_NOTE} characters."
            )
        try:
            after = raise_confidence_score(context)
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.write.put(after)
        return f"{after.name}'s Confidence Score rose by 1: {note}"


def _context(change: Change, read: RecordsRead, character_id: str) -> RuleContext:
    if character_id not in read.versions:
        raise Refusal(f"{character_id!r} wasn't read before its Confidence changed.")
    refuse_others_read(character_id, read, "A change to Confidence")
    return RuleContext(
        saga=change.saga.info(),
        character=change.saga.get(Character, character_id).record,
        place=NO_AURA,
        catalog=change.catalog,
    )


def _points(points: int) -> str:
    return f"{points} Confidence Point{'' if points == 1 else 's'}"
