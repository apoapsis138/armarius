"""The roll for how a character sleeps tonight, as a Command (DE pp. 138-139,
144). The morning acts on it, as `fatigue` says."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import ClassVar

from ..records import UNNAMED, Character
from ..rules import (
    Breakdown,
    Line,
    Roll,
    RuleContext,
    counting_from,
    settled,
    sleep_roll,
)
from ..store import SagaReads
from .command import Change, Refusal, RollEvent
from .fatigue import pass_waiting_days
from .rolling import StressRoll


@dataclass(frozen=True, slots=True, kw_only=True)
class RollTonightsSleep(StressRoll):
    """Roll for whether a character with Night Terrors or a Sleep Disorder
    sleeps soundly tonight. What nights already passed did to them counts
    first."""

    line_kind = "fatigue"
    writes: ClassVar[bool] = True
    is_action: ClassVar[bool] = False
    action: ClassVar[str] = "the roll to sleep was made"

    #: What the storyguide takes from the roll for eerie or terrifying events,
    #: 0 or below.
    events: int = 0

    def prepared(self, context: RuleContext, saga: SagaReads) -> RuleContext:
        for _, after in settled(context, context.saga.date):
            context = replace(context, character=after)
        return context

    def terms(self, context: RuleContext) -> tuple[Breakdown, Line]:
        character = context.character
        if character.play_state == "In Creation":
            raise Refusal(f"{character.name or UNNAMED} is still In Creation.")
        if context.other is not None:
            raise Refusal("A roll to sleep is made with nobody.")
        return sleep_roll(context, self.events)

    def settle(self, change: Change, character: Character, made: Roll) -> str:
        stored = change.saga.get(Character, character.id).record
        after = _slept_as(pass_waiting_days(change, stored), made)
        change.write.put(counting_from(after, change.saga.info().date))
        return _told(after)

    def reconsidered(
        self, change: Change, character: Character, held: RollEvent, amended: Roll
    ) -> tuple[Character, str]:
        """Settles the night again from the new total. A roll is held only
        until the night it is for."""
        after = _slept_as(character, amended)
        return after, _told(after)


def _slept_as(character: Character, made: Roll) -> Character:
    sound = made.outcome is not None and made.outcome.met and not made.botched
    return replace(character, tonights_sleep="sound" if sound else "bad")


def _told(character: Character) -> str:
    sleeps = "soundly" if character.tonights_sleep == "sound" else "poorly"
    return f"{character.name or UNNAMED} will sleep {sleeps} tonight."
