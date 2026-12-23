"""Using an Ability, as a Command."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from ..catalog import Ability, Catalog
from ..records import Characteristic
from ..rules import Breakdown, Line, RuleContext, ability_total, ease_factor
from .command import Refusal
from .rolling import RollCommand


@dataclass(frozen=True, slots=True, kw_only=True)
class RollAbility(RollCommand):
    """Roll Characteristic + Ability, against an Ease Factor if there is one
    (DE p. 158)."""

    action: ClassVar[str] = "the Ability was used"

    ability_id: str
    #: Which of several with a blank in the name, as each Area Lore is.
    detail: str = ""
    characteristic: Characteristic
    #: Whether the roller says the character's specialty applies.
    specialty: bool
    ease_factor: int | None = None

    def target(self, catalog: Catalog) -> Line | None:
        return (
            None if self.ease_factor is None else ease_factor(self.ease_factor, catalog)
        )

    def breakdown(self, context: RuleContext) -> Breakdown:
        ability = context.catalog.get(self.ability_id)
        if not isinstance(ability, Ability):
            raise Refusal("There is no such Ability.")
        try:
            return ability_total(
                context,
                ability,
                detail=self.detail,
                characteristic=self.characteristic,
                specialty=self.specialty,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
