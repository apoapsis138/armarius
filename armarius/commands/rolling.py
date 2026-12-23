"""What every Command that rolls for a character shares: the host works the
total out as the saga stands and throws the die (ADR 0018).

Pattern: Template Method. `RollCommand` checks and throws; each kind of roll
says only what its total is made of.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar

from ..catalog import Catalog
from ..records import Character
from ..rules import (
    NO_AURA,
    Breakdown,
    DieMode,
    Line,
    Place,
    RuleContext,
    check_throw,
    roll,
)
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, RollEvent


@dataclass(frozen=True, slots=True)
class WorkedOut:
    """What `RollCommand.work_out` hands to the throw."""

    context: RuleContext
    breakdown: Breakdown
    target: Line | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RollCommand(Command):
    """It carries the roller's choices and no figure worked out before, so
    every rule is judged as the saga has it now, and it writes nothing."""

    discloses: ClassVar[bool] = True
    #: What the roll does, for the words that refuse it: "the spell was cast".
    action: ClassVar[str]
    #: Whether the roll stands for a whole season's activities.
    whole_season: ClassVar[bool] = False

    read: RecordsRead
    character_id: str
    place: Place
    mode: DieMode
    #: Botch dice to add to the base the rules give, or to take away.
    botch_adjustment: int = 0
    cant_botch: bool = False

    @abstractmethod
    def judge(self, context: RuleContext) -> tuple[Breakdown, Line | None]:
        """What is added to the die, and what the total has to reach, if
        anything. ValueError or Refusal if there is no such roll."""

    def work_out(self, saga: SagaReads, catalog: Catalog) -> WorkedOut:
        """Everything about the roll but the die, for a caller that has
        already asked `checks.refusal`. Refusal if the rules don't allow it."""
        if self.character_id not in self.read.versions:
            raise Refusal(f"{self.character_id!r} wasn't read before {self.action}.")
        try:
            check_throw(
                self.mode,
                botch_adjustment=self.botch_adjustment,
                cant_botch=self.cant_botch,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        character = saga.get(Character, self.character_id).record
        context = RuleContext(
            saga=saga.info(), character=character, place=self.place, catalog=catalog
        )
        try:
            return WorkedOut(context, *self.judge(context))
        except ValueError as error:
            raise Refusal(str(error)) from error

    def apply(self, change: Change) -> str:
        ready = self.work_out(change.saga, change.catalog)
        character = ready.context.character
        made = roll(
            change.dice,
            ready.breakdown,
            saga=ready.context.saga,
            mode=self.mode,
            botch_adjustment=self.botch_adjustment,
            cant_botch=self.cant_botch,
            target=ready.target,
            whole_season=self.whole_season,
        )
        change.rolls.append(RollEvent(change.viewer, character, made))
        return f"A roll was made for {character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class StressRoll(RollCommand):
    """A roll the book always makes with a stress die, and no aura changes."""

    place: Place = field(init=False, default=NO_AURA)
    mode: DieMode = field(init=False, default="stress")
