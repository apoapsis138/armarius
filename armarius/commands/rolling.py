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
from ..records import UNNAMED, Character, SagaInfo
from ..rules import (
    NO_AURA,
    ActingAura,
    Breakdown,
    DieMode,
    DieNeed,
    DieSource,
    EnteredDice,
    EnteredFaces,
    Line,
    NeedDie,
    OtherPerson,
    Roll,
    RuleContext,
    aggravated,
    check_claimed,
    check_picked,
    check_throw,
    declared_circumstances,
    is_aggravated_by,
    is_dead,
    is_incapacitated,
    is_unconscious,
    mode_thrown,
    other_person,
    roll,
    with_every_roll,
)
from ..seats import DESKTOP, Viewer, as_seen, seen
from ..store import SagaReads
from .command import (
    Change,
    Command,
    RecordsRead,
    Refusal,
    RollEvent,
    refuse_others_read,
)
from .place_auras import AtPlace, aura_at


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
    #: can't read of whom the roll is with adds to it, and naming no more of a
    #: Place's aura than they may know.
    shown: Breakdown


def require_entered_allowed(saga: SagaInfo) -> None:
    """Refuse entered faces when the saga is set to The app rolls."""
    if saga.who_rolls == "app":
        raise Refusal("This saga doesn't allow entered dice.")


@dataclass(frozen=True, slots=True, kw_only=True)
class RollCommand(Command):
    """It carries the roller's choices and no figure worked out before, so
    every rule is judged as the saga has it now. A kind that says it `writes`
    has `settle` save what the roll cost. Any other writes nothing, but for an
    injury its botch aggravates."""

    line_kind = "roll"
    writes: ClassVar[bool] = False
    #: What the roll does, for the words that refuse it: "the spell was cast".
    action: ClassVar[str]
    #: Whether the roll stands for a whole season's activities.
    whole_season: ClassVar[bool] = False
    #: Whether the character has to be fit to act to make it.
    is_action: ClassVar[bool] = True
    #: Whether it can kill who makes it, so that Confidence may still be spent on
    #: it once they are dead.
    may_kill: ClassVar[bool] = False
    #: How many throws it makes, one after the other.
    throws: ClassVar[int] = 1

    read: RecordsRead
    character_id: str
    #: The aura said to be where the roll is made, or a Place of the saga.
    place: ActingAura | AtPlace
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
    #: Ten-sided faces entered by hand at the host desktop, paired with the
    #: thrown die mode they were collected for; None for app-rolled dice.
    entered: EnteredFaces | None = None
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

    def prepared(self, context: RuleContext, saga: SagaReads) -> RuleContext:
        """`context` with what else this kind of roll reads of the saga."""
        return context

    def all_terms(self, context: RuleContext) -> tuple[Breakdown, Line | None]:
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
            return self.all_terms(replace(context, claimed_circumstances=claimed))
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

    def judged_in(
        self, saga: SagaReads, catalog: Catalog, character: Character, aura: ActingAura
    ) -> RuleContext:
        """What the roll's terms are judged in, were `character` to make it in
        that aura."""
        return RuleContext(
            saga=saga.info(),
            character=character,
            aura=aura,
            catalog=catalog,
            claimed_circumstances=frozenset(self.claimed_circumstances),
            picked_amounts=self.picked_amounts,
        )

    def work_out(self, saga: SagaReads, catalog: Catalog, viewer: Viewer) -> WorkedOut:
        """Everything about the roll but the die, for a caller that has
        already asked `checks.refusal`. Refusal if the rules don't allow it."""
        if self.character_id not in self.read.versions:
            raise Refusal(f"{self.character_id!r} wasn't read before {self.action}.")
        if self.writes:
            refuse_others_read(self.character_id, self.read, "This roll")
        try:
            check_throw(
                self.mode,
                botch_adjustment=self.botch_adjustment,
                cant_botch=self.cant_botch,
            )
            check_claimed(self.claimed_circumstances)
        except ValueError as error:
            raise Refusal(str(error)) from error
        character = saga.get(Character, self.character_id).record
        if is_dead(character):
            raise Refusal(f"{character.name} is dead and makes no rolls.")
        if self.is_action and is_incapacitated(character):
            raise Refusal(f"{character.name} is Incapacitated and can't act.")
        if self.is_action and is_unconscious(character):
            raise Refusal(f"{character.name} is Unconscious and can't act.")
        aura = told = self.place
        if isinstance(aura, AtPlace):
            aura, told = aura_at(aura.place_id, saga, catalog, viewer)
        context = self.prepared(self.judged_in(saga, catalog, character, aura), saga)
        claimed = context.claimed_circumstances
        other = self._other(context, saga, viewer)
        whole = other and replace(other, as_read=None)
        # A refusal is an answer too, so a claim is judged by what the asker may
        # read and by nothing else.
        askers = replace(context, aura=told, other=other)
        as_read = replace(askers, other=other and (other.as_read or other))
        context = replace(context, other=whole)
        try:
            # First, so a roll the rules don't allow is refused in their words.
            breakdown, target = self.all_terms(context)
            if claimed and not claimed <= self.claimable(as_read):
                raise Refusal(
                    "A circumstance claimed on this roll changes nothing on it."
                )
            lines = (*breakdown.terms, *breakdown.botch_dice, *breakdown.passed_over)
            check_picked(self.picked_amounts, lines)
            shown = breakdown
            # With a character or at a Place, always: skipping it when nothing is
            # hidden would let the time it takes tell so.
            if isinstance(self.with_whom, WithCharacter) or isinstance(
                self.place, AtPlace
            ):
                shown, _ = self.all_terms(askers)
            return WorkedOut(context, breakdown, target, shown)
        except ValueError as error:
            raise Refusal(str(error)) from error

    def after_throw(self, context: RuleContext, made: Roll) -> RuleContext:
        """What a kind that makes several throws makes the next one in, once
        `made` has done its work."""
        return context

    def throw_with(
        self,
        breakdown: Breakdown,
        *,
        saga: SagaInfo,
        target: Line | None,
        claimed_circumstances: frozenset[str],
        dice: DieSource,
    ) -> Roll:
        """Shared throw path so entered-dice preview and submission use identical
        throw options."""
        return roll(
            dice,
            breakdown,
            saga=saga,
            mode=self.mode,
            botch_adjustment=self.botch_adjustment,
            cant_botch=self.cant_botch,
            target=target,
            whole_season=self.whole_season,
            claimed_circumstances=claimed_circumstances,
        )

    def throw_entered(
        self,
        breakdown: Breakdown,
        *,
        saga: SagaInfo,
        target: Line | None,
        claimed_circumstances: frozenset[str],
        faces: Sequence[int],
    ) -> DieNeed | Roll:
        """Replay entered `faces` through `throw_with`, keeping preview and
        submission on one path. Returns `DieNeed` when short; raises `Refusal`
        when the saga disallows entered dice, a face is invalid, or extra faces
        go unused."""
        require_entered_allowed(saga)
        try:
            entered = EnteredDice(faces)
            made = self.throw_with(
                breakdown,
                saga=saga,
                target=target,
                claimed_circumstances=claimed_circumstances,
                dice=entered,
            )
        except ValueError as error:
            raise Refusal(str(error)) from error
        except NeedDie as need:
            return need.need
        if entered.unused:
            raise Refusal("More dice were entered than this roll needed.")
        return made

    @property
    def may_write(self) -> bool:
        """A circumstance claimed may be one whose botch aggravates an injury
        (DE p. 135)."""
        return self.writes or bool(self.claimed_circumstances)

    def _dice(self, change: Change) -> DieSource:
        """What the roll is thrown with: the faces entered for it, or the app's
        own dice. Refusal if the saga doesn't let whoever asked throw so."""
        saga = change.saga.info()
        if self.entered is None:
            if change.viewer == DESKTOP and saga.who_rolls == "every":
                raise Refusal("Every die must be entered in this saga.")
            return change.dice
        require_entered_allowed(saga)
        if self.entered.mode != mode_thrown(saga, self.mode):
            raise Refusal(
                "Stress dice changed since this roll was opened.", reason="stale"
            )
        try:
            return EnteredDice(self.entered.faces)
        except ValueError as error:
            raise Refusal(str(error)) from error

    def apply(self, change: Change) -> str:
        ready = self.work_out(change.saga, change.catalog, change.viewer)
        dice = self._dice(change)
        told = [self._throw(change, ready, dice)]
        for _ in range(1, self.throws):
            # Worked out again, since the throw before it may have cost them.
            again = self.work_out(change.saga, change.catalog, change.viewer)
            told.append(self._throw(change, again, dice))
        if isinstance(dice, EnteredDice) and dice.unused:
            raise Refusal("More dice were entered than this roll needed.")
        return " ".join(told)

    def _throw(self, change: Change, ready: WorkedOut, dice: DieSource) -> str:
        """Make one throw and save what it did; the Diary's words for it."""
        character = ready.context.character
        try:
            made = self.throw_with(
                ready.breakdown,
                saga=ready.context.saga,
                target=ready.target,
                claimed_circumstances=ready.context.claimed_circumstances,
                dice=dice,
            )
        except NeedDie as need:
            raise Refusal("This roll needed more dice than were entered.") from need
        except ValueError as error:
            raise Refusal(str(error)) from error
        change.rolls.append(
            RollEvent(
                change.viewer,
                character,
                made,
                shown=replace(made, breakdown=ready.shown),
                request_id=self.request_id,
                command=self,
            )
        )
        told = self.settle(change, character, made)
        after = change.saga.get(Character, character.id).record
        context = replace(ready.context, character=after)
        if not is_aggravated_by(context, botched=made.botched):
            return told
        change.write.put(aggravated(context))
        return f"{told} It aggravated {after.name or UNNAMED}'s injury."

    def settle(self, change: Change, character: Character, made: Roll) -> str:
        """Save what the roll itself changes, in the transaction it was thrown
        in; the Diary's words for it."""
        return f"A roll was made for {character.name}."

    def reconsidered(
        self, change: Change, character: Character, held: RollEvent, amended: Roll
    ) -> tuple[Character, str]:
        """`character`, who spent the Confidence that made `held` into `amended`,
        with what the roll did to them judged again, and the Diary's words for
        that. Refusal if it can no longer be."""
        return character, ""


@dataclass(frozen=True, slots=True, kw_only=True)
class StressRoll(RollCommand):
    """A roll the book always makes with a stress die, and no aura changes."""

    place: ActingAura = field(init=False, default=NO_AURA)
    mode: DieMode = field(init=False, default="stress")


@dataclass(frozen=True, slots=True, kw_only=True)
class LatestRoll(Command):
    """Reads again the latest roll its asker made for a character, every throw
    of it, if `roll_request_id` made it. Queued as a Command, so it is answered after
    any roll its asker sent before it, and it changes nothing."""

    line_kind = "roll"
    writes: ClassVar[bool] = False

    read: RecordsRead = field(init=False, default=RecordsRead({}))
    character_id: str
    roll_request_id: str

    def apply(self, change: Change) -> str:
        held = [
            each
            for each in change.latest_rolls.get(self.character_id, ())
            if self.roll_request_id and each.request_id == self.roll_request_id
        ]
        # A roll someone else asked for is answered as one never made.
        if not held:
            raise Refusal("There is no such roll to read again.")
        change.rolls.extend(held)
        return f"A roll was read again for {held[0].character.name}."
