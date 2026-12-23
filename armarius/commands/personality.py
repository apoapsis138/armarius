"""Rolling a Reputation, as a Command (DE pp. 28-29)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from ..records import TakenEntry
from ..rules import Breakdown, Line, RuleContext, reputation_roll
from .rolling import StressRoll


@dataclass(frozen=True, slots=True, kw_only=True)
class RollReputation(StressRoll):
    """Roll to see whether a random person has heard of the character. They
    have if the roll meets its target, the more so by how much."""

    action: ClassVar[str] = "the Reputation was rolled"

    content: str
    #: The catalog id of the Reputation's type.
    reputation_type: str
    #: The held Virtue or Flaw that gives it; None for one kept on the
    #: character.
    given_by: TakenEntry | None = None
    #: The Ease Factor of one of its type's distances.
    step: int

    def judge(self, context: RuleContext) -> tuple[Breakdown, Line]:
        return reputation_roll(
            context,
            content=self.content,
            type=self.reputation_type,
            given_by=self.given_by,
            step=self.step,
        )
