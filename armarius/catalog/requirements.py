"""What an entry, or a type of character, requires of whoever holds it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from .asking import Holds, IsOfType, JudgedAtTable
from .conditions import Asked, Measured, Not, leaves, states_named
from .effects import Answer
from .shapes import BY_KIND, Authored, BadField, Citation, check_trimmed
from .vocabulary import Strength


@dataclass(frozen=True, slots=True, kw_only=True)
class Requirement(Authored):
    """What must or should be so of whoever holds an entry, or of a character
    of one type, or which other Social Status one may be held with. What an
    entry can't be held with is read of both, whichever of them says it."""

    condition: Annotated[Asked | Measured, BY_KIND]
    strength: Strength = "must"
    #: What must have been chosen for the entry to ask it; anything, if None.
    if_chosen: Answer | None = None
    #: The blank that must have been filled, with anything, for it to be asked.
    if_answered: str = ""
    #: What to say of it while it isn't so. Only a type an entry is barred to,
    #: whatever was chosen, needs no words.
    words: str = ""
    #: The step of creation it is, for one that an allowance asks.
    name: str = ""
    citation: Citation

    def __post_init__(self) -> None:
        check_trimmed(self.words, "words")
        check_trimmed(self.name, "name")
        if states_named(leaves(self.condition)):
            raise ValueError("what is required can't be a state they are in")
        if isinstance(self.condition, JudgedAtTable) and self.strength != "should":
            raise BadField("what is judged at the table is only advice", "strength")
        if self._turns_on_a_choice and self.allows_beside:
            raise BadField("that holds whatever was chosen", "if_chosen")
        if self.allows_beside:
            asks = self.condition
            if not isinstance(asks, Holds) or (asks.least, asks.most) != (1, None):
                raise ValueError("what it may be held with is one or more of a sort")
        elif not self.words and not self.bars_a_type:
            raise ValueError("a requirement needs words")

    @property
    def _turns_on_a_choice(self) -> bool:
        return bool(self.if_chosen or self.if_answered)

    @property
    def allows_beside(self) -> bool:
        """Whether it asks nothing, and says what may be held with it."""
        return self.strength == "may_be_held_with"

    @property
    def bars_a_type(self) -> bool:
        """Whether it says only which types an entry is for, however it is
        taken."""
        if self._turns_on_a_choice:
            return False
        asks = self.condition
        asks = asks.condition if isinstance(asks, Not) else asks
        return self.strength == "must" and isinstance(asks, IsOfType)
