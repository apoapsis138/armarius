"""Switching Reserves of Strength off, as a Command: the two Fatigue rolls it
costs (DE p. 106)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import ClassVar

from ..records import Character
from ..rules import (
    NO_AURA,
    Breakdown,
    Line,
    Roll,
    RuleContext,
    done_with_reserves,
    lose_fatigue,
    regain_fatigue,
)
from ..store import SagaReads
from .command import Change, Refusal, RollEvent
from .conditions import EveryCondition, save_conditions
from .fatigue import FatigueRoll, levels_lost


@dataclass(frozen=True, slots=True, kw_only=True)
class StopDrawingOnReserves(FatigueRoll):
    """Stop drawing on a character's Reserves of Strength, and make the two
    Fatigue rolls that costs (DE p. 106), whatever state they are in by then."""

    is_action: ClassVar[bool] = False
    throws: ClassVar[int] = 2

    #: What else is to change of their Conditions with it, before the rolls.
    conditions: EveryCondition | None = None

    def terms(self, context: RuleContext) -> tuple[Breakdown, Line]:
        terms = super().terms(context)
        if not context.character.reserves_on:
            name = context.character.name
            raise Refusal(f"{name} isn't drawing on their Reserves of Strength.")
        return terms

    def prepared(self, context: RuleContext, saga: SagaReads) -> RuleContext:
        """In the states they are to be left in."""
        if self.conditions is None:
            return context
        try:
            who = replace(context.character, states=self.conditions.states)
        except ValueError as error:
            raise Refusal(str(error)) from error
        return replace(context, character=who)

    def after_throw(self, context: RuleContext, made: Roll) -> RuleContext:
        now = context.saga.date
        lost = levels_lost(made)
        tired = lose_fatigue(context.character, now, short_term=lost)
        return replace(context, character=tired)

    def settle(self, change: Change, character: Character, made: Roll) -> str:
        if not levels_lost(made):
            return f"{character.name} made a Fatigue roll and lost none."
        return super().settle(change, character, made)

    def apply(self, change: Change) -> str:
        changed = ""
        # Refuses a roll that can't be made before any of it is saved.
        self.work_out(change.saga, change.catalog, change.viewer)
        if self.conditions is not None:
            who = change.saga.get(Character, self.character_id).record
            still_on = replace(self.conditions, reserves_on=who.reserves_on)
            changed = f" {save_conditions(change, who, still_on)}"
        told = super().apply(change)
        tired = change.saga.get(Character, self.character_id).record
        change.write.put(done_with_reserves(tired, change.saga.info().date))
        return f"{tired.name} stopped drawing on their Reserves of Strength. {told}{changed}"

    def reconsidered(
        self, change: Change, character: Character, held: RollEvent, amended: Roll
    ) -> tuple[Character, str]:
        """Judges again any throw after this one too, from the same dice at the
        Fatigue it would then have been thrown at."""
        character, told = super().reconsidered(change, character, held, amended)
        now = change.saga.info().date
        spared = levels_lost(held.roll) - levels_lost(amended)
        throws = change.latest_rolls.get(self.character_id, ())
        later = throws[[each.id for each in throws].index(held.id) + 1 :]
        for each in later:
            thrower = regain_fatigue(each.character, now, short_term=spared)
            context = self.judged_in(change.saga, change.catalog, thrower, NO_AURA)
            breakdown, target = self.all_terms(context)
            again = replace(each.roll, breakdown=breakdown, target=target)
            back = levels_lost(each.roll) - levels_lost(again)
            character = regain_fatigue(character, now, short_term=back)
            spared += back
            if again != each.roll:
                change.rolls.append(
                    replace(each, character=thrower, roll=again, shown=again)
                )
        return character, told
