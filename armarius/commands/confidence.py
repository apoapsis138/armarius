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
from .command import Change, Command, RecordsRead, Refusal
from .fatigue import eased_by_confidence

#: The longest account of a story event, so the Diary entry stays a line.
MOST_NOTE = 500

_UNREAD_BEFORE: Final = "its Confidence changed"


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendConfidence(Command):
    """Add 3 for each point to the latest roll its asker made for a
    character, and judge it again.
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
        if is_dead(context.character):
            raise Refusal(f"{context.character.name} is dead.")
        held = change.latest_rolls.get(self.character_id)
        # A roll someone else asked for is answered as one never made.
        if held is None or held.id != self.roll_id:
            raise Refusal("That roll can no longer have Confidence spent on it.")
        try:
            after, amended = spend_confidence(context, held.roll, self.points)
            shown = replace(held.shown, confidence_points=amended.confidence_points)
        except ValueError as error:
            raise Refusal(str(error)) from error
        now = change.saga.info().date
        change.write.put(eased_by_confidence(after, now, held.roll, amended))
        change.rolls.append(replace(held, roll=amended, shown=shown))
        return f"{after.name} spent {_points(self.points)} on a roll."


@dataclass(frozen=True, slots=True, kw_only=True)
class AwardConfidence(CharacterCommand):
    """Give a character Confidence Points for a session."""

    unread_before = _UNREAD_BEFORE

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

    #: The story event that raised it, for the Diary.
    note: str

    def changed(self, context: RuleContext) -> Character:
        event = self._event()
        if not event:
            raise ValueError("Say which story event raised the Confidence Score.")
        if len(event) > MOST_NOTE:
            raise ValueError(
                f"A story event is described in at most {MOST_NOTE} characters."
            )
        return raise_confidence_score(context)

    def said(self, before: RuleContext, after: RuleContext) -> str:
        return f"{after.character.name}'s Confidence Score rose by 1: {self._event()}"

    def _event(self) -> str:
        return " ".join(self.note.split())


def _points(points: int) -> str:
    return f"{points} Confidence Point{'' if points == 1 else 's'}"
