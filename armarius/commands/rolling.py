"""What every Command that rolls for a character shares: the host works the
total out as the saga stands and throws the die (ADR 0018).

Pattern: Template Method. `RollCommand` checks and throws; each kind of roll
says only what its total is made of.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import ClassVar, get_args

from ..catalog import BeingKind, Catalog
from ..records import Character
from ..rules import (
    NO_AURA,
    Breakdown,
    DieMode,
    DieSource,
    EnteredDice,
    Line,
    NeedDie,
    OtherPerson,
    Place,
    Roll,
    RuleContext,
    check_claimed,
    check_picked,
    check_throw,
    declared_circumstances,
    mode_thrown,
    other_person,
    roll,
    with_every_roll,
)
from ..seats import DESKTOP, Viewer, as_seen, seen
from ..store import SagaReads
from .command import Change, Command, RecordsRead, Refusal, RollEvent


@dataclass(frozen=True, slots=True)
class WithCharacter:
    """A character of the saga a roll is made with, apart from the kinds, since
    a record's id may be any plain word."""

    character_id: str


#: Whom a roll based on social interaction is with; None for any other roll.
With = BeingKind | WithCharacter | None


@dataclass(frozen=True, slots=True)
class WorkedOut:
    """What `RollCommand.work_out` hands to the throw."""

    context: RuleContext
    breakdown: Breakdown
    target: Line | None
    #: `breakdown` as whoever asked may read it: without what only a part they
    #: can't read of whom the roll is with adds to it.
    shown: Breakdown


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
    with_whom: With = None
    #: What the storyguide picks for each held entry whose claimed amount the
    #: book prints as a range, by entry id. No seat's message carries it.
    picked_amounts: Mapping[str, int] = field(default_factory=dict[str, int])
    #: Ten-sided faces (0 to 9) entered by hand at the host desktop; empty for
    #: app-rolled dice. No seat's message carries these yet.
    entered_faces: tuple[int, ...] = ()
    #: The thrown die mode (`simple` or `stress`) the entered faces were
    #: collected for, so a concurrent `stress_dice` switch refuses as stale
    #: rather than reinterpreting a 0 as 10 or vice versa.
    entered_mode: DieMode | None = None
    #: What the asker's app calls this request, to find the roll by if the
    #: answer is lost.
    request_id: str = ""

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(self.picked_amounts))
        object.__setattr__(self, "picked_amounts", frozen)
        object.__setattr__(self, "entered_faces", tuple(self.entered_faces))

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

    def _other(
        self, context: RuleContext, saga: SagaReads, viewer: Viewer
    ) -> OtherPerson | None:
        """Whom the roll is with, whole and as `viewer` may read them. One they
        can't read is refused as one that isn't there."""
        match self.with_whom:
            case None:
                return None
            case WithCharacter(character_id=other_id):
                pass
            case kind:
                if kind not in get_args(BeingKind):
                    raise Refusal("A roll is with a character or a kind of being.")
                return OtherPerson(kinds=frozenset({kind}))
        if other_id == self.character_id:
            raise Refusal("A character can't make a roll with themselves.")
        found = seen(viewer, saga, other_id)
        if found is None or not isinstance(record := found.record, Character):
            raise Refusal("There is no such character to make the roll with.")
        read = as_seen(
            record,
            viewer.standing(record),
            lambda linked: seen(viewer, saga, linked) is not None,
        )
        whole = other_person(replace(context, character=record))
        as_read = other_person(replace(context, character=read.character))
        return replace(whole, as_read=as_read)

    def work_out(self, saga: SagaReads, catalog: Catalog, viewer: Viewer) -> WorkedOut:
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
        other = self._other(context, saga, viewer)
        whole = other and replace(other, as_read=None)
        # A refusal is an answer too, so a claim is judged by what the asker may
        # read and by nothing else.
        as_read = replace(context, other=other and (other.as_read or other))
        askers = replace(context, other=other)
        context = replace(context, other=whole)
        try:
            # First, so a roll the rules don't allow is refused in their words.
            breakdown, target = self._all_terms(context)
            if claimed and not claimed <= self.claimable(as_read):
                raise Refusal(
                    "A circumstance claimed on this roll changes nothing on it."
                )
            lines = (*breakdown.terms, *breakdown.botch_dice, *breakdown.passed_over)
            check_picked(self.picked_amounts, lines)
            shown = breakdown
            # With a character, always: skipping it when they have nothing
            # hidden would let the time it takes tell so.
            if isinstance(self.with_whom, WithCharacter):
                shown, _ = self._all_terms(askers)
            return WorkedOut(context, breakdown, target, shown)
        except ValueError as error:
            raise Refusal(str(error)) from error

    def _throw(self, ready: WorkedOut, dice: DieSource) -> Roll:
        return roll(
            dice,
            ready.breakdown,
            saga=ready.context.saga,
            mode=self.mode,
            botch_adjustment=self.botch_adjustment,
            cant_botch=self.cant_botch,
            target=ready.target,
            whole_season=self.whole_season,
            claimed_circumstances=ready.context.claimed_circumstances,
        )

    def dry_run(self, ready: WorkedOut, faces: Sequence[int]) -> Roll:
        """Replay this roll outside the writer against `EnteredDice(faces)`.
        Raises `NeedDie` once it needs the next face and writes nothing."""
        return self._throw(ready, EnteredDice(faces))

    def apply(self, change: Change) -> str:
        ready = self.work_out(change.saga, change.catalog, change.viewer)
        character = ready.context.character
        if self.entered_faces:
            if ready.context.saga.who_rolls == "app":
                raise Refusal("This saga doesn't allow entered dice.")
            thrown = mode_thrown(ready.context.saga, self.mode)
            if self.entered_mode is not None and self.entered_mode != thrown:
                raise Refusal(
                    "Stress dice changed since this roll was opened.", reason="stale"
                )
            try:
                entered = EnteredDice(self.entered_faces)
                made = self._throw(ready, entered)
            except ValueError as error:
                raise Refusal(str(error)) from error
            except NeedDie as error:
                raise Refusal(
                    "This roll needed more dice than were entered."
                ) from error
            if entered.unused:
                raise Refusal("More dice were entered than this roll needed.")
        else:
            if self.entered_mode is not None:
                raise Refusal("Entered mode requires entered dice.")
            if change.viewer == DESKTOP and ready.context.saga.who_rolls == "every":
                raise Refusal("Every die must be entered in this saga.")
            made = self._throw(ready, change.dice)
        change.rolls.append(
            RollEvent(
                change.viewer,
                character,
                made,
                shown=replace(made, breakdown=ready.shown),
                request_id=self.request_id,
            )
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
