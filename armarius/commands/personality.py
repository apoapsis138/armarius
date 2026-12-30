"""Rolling a Personality Trait or a Reputation, as Commands (DE pp. 28-29)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from ..catalog import EntryRef
from ..rules import Breakdown, Line, RuleContext, personality_roll, reputation_roll
from .rolling import StressRoll


@dataclass(frozen=True, slots=True, kw_only=True)
class RollPersonality(StressRoll):
    """Roll to see whether a Personality Trait decides what the character
    does."""

    action: ClassVar[str] = "the Personality Trait was rolled"

    #: The Trait's name.
    trait: str
    #: One of the Ease Factors printed for such a roll.
    ease_factor: int

    def terms(self, context: RuleContext) -> tuple[Breakdown, Line]:
        return personality_roll(context, trait=self.trait, ease_factor=self.ease_factor)


@dataclass(frozen=True, slots=True, kw_only=True)
class RollReputation(StressRoll):
    """Roll to see whether a random person has heard of the character. They
    have if the roll meets its target, the more so by how much."""

    action: ClassVar[str] = "the Reputation was rolled"
    is_action: ClassVar[bool] = False

    content: str
    #: The catalog id of the Reputation's type.
    reputation_type: str
    #: The held Virtue or Flaw that gives it; None for one kept on the
    #: character.
    given_by: EntryRef | None = None
    #: The Ease Factor of one of its type's distances.
    step: int

    def terms(self, context: RuleContext) -> tuple[Breakdown, Line]:
        return reputation_roll(
            context,
            content=self.content,
            type=self.reputation_type,
            given_by=self.given_by,
            step=self.step,
        )
