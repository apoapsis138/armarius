"""Using an Ability, as a Command."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from ..catalog import Ability, Catalog
from ..records import Characteristic
from ..rules import (
    Breakdown,
    Line,
    RuleContext,
    ability_total,
    characteristic_total,
    ease_factor,
)
from .command import Refusal
from .rolling import RollCommand


@dataclass(frozen=True, slots=True, kw_only=True)
class RollAbility(RollCommand):
    """Roll Characteristic + Ability, or a bare Characteristic when
    `ability_id` is omitted, against an Ease Factor if there is one
    (DE p. 7, p. 27, p. 158)."""

    action: ClassVar[str] = "the Ability was used"

    ability_id: str | None = None
    #: Which of several with a blank in the name, as each Area Lore is.
    detail: str = ""
    characteristic: Characteristic
    #: Whether the roller says the character's specialty applies.
    specialty: bool = False
    ease_factor: int | None = None

    def target(self, catalog: Catalog) -> Line | None:
        return (
            None if self.ease_factor is None else ease_factor(self.ease_factor, catalog)
        )

    def breakdown(self, context: RuleContext) -> Breakdown:
        if self.ability_id is None:
            if self.detail:
                raise Refusal("A Characteristic roll takes no Ability detail.")
            if self.specialty:
                raise Refusal("A Characteristic roll takes no specialty.")
            try:
                return characteristic_total(context, self.characteristic)
            except ValueError as error:
                raise Refusal(str(error)) from error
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
