"""Reserves of Strength: drawn on once a day, and paid for in Fatigue rolls (DE
p. 106). What they add to a roll is in `rolls`, with the rest of what any roll
has added."""

from __future__ import annotations

from dataclasses import replace

from ..catalog import ReservesOfStrength
from ..records import UNNAMED, Character, SagaDate
from .context import RuleContext
from .modifiers import facts_in_force


def drawing_on_reserves(context: RuleContext) -> Character:
    """The character, drawing on their Reserves of Strength from now on.
    ValueError if they have none, or drew on them today."""
    character, now = context.character, context.saga.date
    name = character.name or UNNAMED
    if not any(True for _ in facts_in_force(context, ReservesOfStrength)):
        raise ValueError(f"{name} has no Reserves of Strength.")
    if character.reserves_on:
        raise ValueError(f"{name} is already drawing on their Reserves of Strength.")
    used = character.reserves_used_on
    if used and _day(used) == _day(now):
        raise ValueError(f"{name} has drawn on their Reserves of Strength today.")
    return replace(character, reserves_on=True, reserves_used_on=now)


def done_with_reserves(character: Character, last: SagaDate) -> Character:
    """The character, drawing on their Reserves no longer, and not again on the
    day of `last`, if they were drawing on them until then."""
    if not character.reserves_on:
        return character
    return replace(character, reserves_on=False, reserves_used_on=last)


def _day(moment: SagaDate) -> SagaDate:
    return replace(moment, night=False)
