"""Spending, awarding and raising Confidence, as Commands (DE p. 29)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final

from ..records import Character
from ..rules import (
    RuleContext,
    award_confidence,
    is_dead,
    raise_confidence_score,
    spend_confidence,
)
from .character_command import CharacterCommand, read_character
from .command import Change, Command, RecordsRead, Refusal, refuse_others_read
from .rolling import RollCommand

#: The longest account of a story event, so the Diary entry stays a line.
MOST_NOTE = 500

_UNREAD_BEFORE: Final = "its Confidence changed"
_CHANGE: Final = "A change to Confidence"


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
        context = read_character(
            change.saga,
            change.catalog,
            self.read,
            self.character_id,
            before=_UNREAD_BEFORE,
        )
        refuse_others_read(self.character_id, self.read, _CHANGE)
        latest = change.latest_rolls.get(self.character_id, ())
        held = next((each for each in latest if each.id == self.roll_id), None)
        made_by = held.command if held else None
        rolled = made_by if isinstance(made_by, RollCommand) else None
        if is_dead(context.character) and not (rolled and rolled.may_kill):
            raise Refusal(f"{context.character.name} is dead.")
        # A roll someone else asked for is answered as one never made.
        if held is None:
            raise Refusal("That roll can no longer have Confidence spent on it.")
        try:
            after, amended = spend_confidence(context, held.roll, self.points)
            shown = replace(held.shown, confidence_points=amended.confidence_points)
        except ValueError as error:
            raise Refusal(str(error)) from error
        # First, before any throw after it that is judged again besides.
        change.rolls.append(replace(held, roll=amended, shown=shown))
        told = ""
        if rolled is not None:
            after, told = rolled.reconsidered(change, after, held, amended)
        change.write.put(after)
        spent = f"{after.name} spent {_points(self.points)} on a roll."
        return f"{spent} {told}" if told else spent


@dataclass(frozen=True, slots=True, kw_only=True)
class AwardConfidence(CharacterCommand):
    """Give a character Confidence Points for a session."""

    unread_before = _UNREAD_BEFORE
    called = _CHANGE

    #: All of them, the two reasons below included.
    points: int
    difficult_task: int = 0
    bonus: int = 0

    def changed(self, context: RuleContext) -> Character:
        return award_confidence(
            context,
            self.points,
            difficult_task=self.difficult_task,
            bonus=self.bonus,
        )

    def said(self, before: RuleContext, after: RuleContext) -> str:
        return f"{after.character.name} was awarded {_points(self.points)}."


@dataclass(frozen=True, slots=True, kw_only=True)
class RaiseConfidenceScore(CharacterCommand):
    """Raise a character's Confidence Score by one."""

    unread_before = _UNREAD_BEFORE
    called = _CHANGE

    #: The story event that raised it, for the Diary.
    note: str

    def changed(self, context: RuleContext) -> Character:
        told_in_a_line(
            self.note,
            "A story event",
            missing="Say which story event raised the Confidence Score.",
        )
        return raise_confidence_score(context)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        event = in_a_line(self.note)
        return f"{after.character.name}'s Confidence Score rose by 1: {event}"


def in_a_line(note: str) -> str:
    """What a storyguide says happened, on one line for the Diary."""
    return " ".join(note.split())


def told_in_a_line(note: str, what: str, *, missing: str) -> None:
    """ValueError if the account of `what` is empty, in the words `missing`,
    or too long for a line of the Diary."""
    said = in_a_line(note)
    if not said:
        raise ValueError(missing)
    if len(said) > MOST_NOTE:
        raise ValueError(f"{what} is described in at most {MOST_NOTE} characters.")


def _points(points: int) -> str:
    return f"{points} Confidence Point{'' if points == 1 else 's'}"
