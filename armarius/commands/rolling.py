"""What every Command that rolls for a character shares: the host works the
total out as the saga stands and throws the die (ADR 0018).

Pattern: Template Method. `RollCommand` checks and throws; each kind of roll
says only what its total is made of.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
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
    check_claimed,
    check_picked,
    check_throw,
    declared_circumstances,
    roll,
    with_every_roll,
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
    #: The circumstances the roller says the roll is made in.
    claimed_circumstances: tuple[str, ...] = ()
    #: What the storyguide picks for each held entry whose claimed amount the
    #: book prints as a range, by entry id. No seat's message carries it.
    picked_amounts: Mapping[str, int] = field(default_factory=dict[str, int])
    #: What the asker's app calls this request, to find the roll by if the
    #: answer is lost.
    request_id: str = ""

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(self.picked_amounts))
        object.__setattr__(self, "picked_amounts", frozen)

    @abstractmethod
    def terms(self, context: RuleContext) -> tuple[Breakdown, Line | None]:
        """What is added to the die, and what the total has to reach, if
        anything. ValueError or Refusal if there is no such roll."""

    def _all_terms(self, context: RuleContext) -> tuple[Breakdown, Line | None]:
        """`terms`, with what is added to any roll."""
        breakdown, target = self.terms(context)
        return with_every_roll(context, breakdown, self.mode), target

    def own_circumstances(self, context: RuleContext) -> frozenset[str]:
        """The circumstances this kind of roll declares by itself, beside
        those of the held Virtues and Flaws. Each names the line `terms` adds
        for it, or the target it changes, in `Line.circumstance`."""
        return frozenset()

    def claimable(self, context: RuleContext) -> frozenset[str]:
        """Every circumstance that counts on the roll, beside those `context`
        already claims: each a held entry or the roll itself declares that
        changes its terms. The terms say which, so no kind of roll lists them
        again."""
        declared = declared_circumstances(context) | self.own_circumstances(context)
        return frozenset(each for each in declared if self._counts(each, context))

    def _counts(self, circumstance: str, context: RuleContext) -> bool:
        """Whether the roll can be made with that circumstance claimed, and
        would be another roll without it."""
        others = context.claimed_circumstances - {circumstance}
        claimed = self._terms_if_any(context, others | {circumstance})
        return claimed is not None and claimed != self._terms_if_any(context, others)

    def _terms_if_any(
        self, context: RuleContext, claimed: frozenset[str]
    ) -> tuple[Breakdown, Line | None] | None:
        try:
            return self._all_terms(replace(context, claimed_circumstances=claimed))
        except Refusal, ValueError:
            return None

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
            claimed = frozenset(check_claimed(self.claimed_circumstances))
        except ValueError as error:
            raise Refusal(str(error)) from error
        character = saga.get(Character, self.character_id).record
        context = RuleContext(
            saga=saga.info(),
            character=character,
            place=self.place,
            catalog=catalog,
            claimed_circumstances=claimed,
            picked_amounts=self.picked_amounts,
        )
        try:
            # First, so a roll the rules don't allow is refused in their words.
            breakdown, target = self._all_terms(context)
            if claimed and not claimed <= self.claimable(context):
                raise Refusal(
                    "A circumstance claimed on this roll changes nothing on it."
                )
            shown = (*breakdown.terms, *breakdown.botch_dice, *breakdown.passed_over)
            check_picked(self.picked_amounts, shown)
            return WorkedOut(context, breakdown, target)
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
            claimed_circumstances=ready.context.claimed_circumstances,
        )
        change.rolls.append(
            RollEvent(change.viewer, character, made, request_id=self.request_id)
        )
        return f"A roll was made for {character.name}."


@dataclass(frozen=True, slots=True, kw_only=True)
class StressRoll(RollCommand):
    """A roll the book always makes with a stress die, and no aura changes."""

    place: Place = field(init=False, default=NO_AURA)
    mode: DieMode = field(init=False, default="stress")


@dataclass(frozen=True, slots=True, kw_only=True)
class LatestRoll(Command):
    """Reads again the latest roll its asker made for a character, if
    `roll_request_id` made it. Queued as a Command, so it is answered after
    any roll its asker sent before it, and it changes nothing."""

    read: RecordsRead = field(init=False, default=RecordsRead({}))
    character_id: str
    roll_request_id: str

    def apply(self, change: Change) -> str:
        held = change.latest_rolls.get(self.character_id)
        # A roll someone else asked for is answered as one never made.
        if (
            not self.roll_request_id
            or held is None
            or held.request_id != self.roll_request_id
        ):
            raise Refusal("There is no such roll to read again.")
        change.rolls.append(held)
        return f"A roll was read again for {held.character.name}."
