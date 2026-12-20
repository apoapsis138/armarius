"""The roll engine (ADR 0044): every roll's score comes from the term
sources its roll kind declares, run over one roll context.

A roll context is who rolls, the aura they roll in (its score, realm and
kind) and the saga, the only place `roll` reads the saga from. That aura is the present aura, where the roller is
now: the playing Scene's (scene_aura.roll_context), else
present_context's (the place they are at, the aura typed for them while
away, a covenant they're a guest at, else home), and a form may change
it as the roller does. The home aura (realms.home_aura) is not the
context's: a roll the book ties to where the roller lives (aging and
warping, DE pp. 410-411; recovery) reads it in a source of its own. A
roll kind's own inputs (a spell's Arts, the words and gestures) stay
that roll kind's argument.

A roll kind is its sources, each a plain function from the context and
the inputs to the lines it adds, in the order the Breakdown lists them;
then the Virtues, Flaws and Conditions that change the whole roll
(effects.collect): flat amounts added, a multiplier listed and left to
the total's stages (rules.stages), such as a Deficiency halving the
Casting Total after the die, which roll runs once the die is in. Its
botch dice are sources of their own, each a count of dice. A kind's
count also reads the Breakdown, so one that hangs on a computed line
(a self-treated disease) doesn't work it out a second time.

A Breakdown becomes a Chronicle record's (label, number) terms with
to_terms when the record is written, so saved records keep their shape.

Rules: the engine adds no rule of its own; each source cites the rule it
counts.

Pattern: Strategy chosen by data, as the activity registry is: a roll
kind is a tuple of plain functions, not a class hierarchy. The whole-sum
steps stay named steps of their roll kind, not sources."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol, cast

from ..models import PLAYED_AS_HUMAN, Character, Condition, Saga
from . import characteristics, conditions, dice, effects, realms, sites
from .breakdown import Breakdown, Line
from .rounding import round_down
from .stages import CAP, Stage, Worked, finish, from_lines

#: The cap a botch puts on a roll's total, its last stage (DE p. 7),
#: rounded down (DE p. 6) so the working ends at the total.
BOTCH = "Botch: no higher than 0"
_BOTCH_CAP = Stage(CAP, (Line(BOTCH, amount=0),), round_down)

#: One term of a saved roll record: its label and amount.
Term = tuple[str, float]


class Roller(Protocol):
    """Whoever rolls: a character, or a fighter drawn from a creature or
    typed in, who holds Conditions."""

    conditions: list[Condition]


@dataclass
class NoSheet:
    """Someone who rolls without a sheet, such as a proxy or a specialist:
    their figures are typed into the roll's inputs, and they hold no
    Conditions."""

    conditions: list[Condition] = field(default_factory=list)


class HasSaga(Protocol):
    """A roll context as `roll` reads it: the saga the die is thrown in."""

    @property
    def saga(self) -> Saga | None: ...


@dataclass(frozen=True)
class SagaOnly[S: Saga | None = Saga | None]:
    """The context of a roll that reads no roller's sheet, such as a
    harm's damage or a Free roll."""

    saga: S


@dataclass(frozen=True)
class RollContext[R: Roller = Character]:
    """Who rolls, in which aura (its score, realm and kind: an aligned
    Magic aura's Art, rules.aura_kinds; whether it is a regio level's, and
    a Magic Realm boundary's botch dice there), in which saga. The aura is
    the present one, where the roller is now, never their home's unless
    they are home (realms.present_aura, realms.home_aura)."""

    roller: R
    saga: Saga | None = None
    aura: int = 0
    aura_realm: str = realms.HERMETIC
    aura_kind: str = ""
    in_regio: bool = False
    boundary_dice: int = 0
    season: bool = False

    def __post_init__(self) -> None:
        """Apply the Epitome's derived human +1 at the roll seam (HoH:MC p. 30)."""
        if isinstance(self.roller, Character) and self.roller.shape == "":
            human = characteristics.human_characteristics(self.roller)
            if human != self.roller.characteristics:
                object.__setattr__(
                    self,
                    "roller",
                    replace(self.roller, shape=PLAYED_AS_HUMAN, characteristics=human),
                )

    @property
    def conditions(self) -> list[Condition]:
        if self.season:
            return conditions.lasting_season(self.roller)
        return self.roller.conditions


def present_context(saga: Saga, roller: Character) -> RollContext:
    """The context where `roller` is, a Scene aside: their Current
    Location, a covenant they're a guest at, or home, with its kind, its
    regio level and its boundary."""
    aura, realm = realms.present_aura(saga, roller)
    where = realms.present_place(saga, roller)
    return RollContext(
        roller=roller,
        saga=saga,
        aura=aura,
        aura_realm=realm,
        aura_kind=realms.present_aura_kind(saga, roller),
        in_regio=where is not None and where[1] > 0,
        boundary_dice=sites.boundary_botch_dice(saga, where),
    )


type Source[I, C = RollContext] = Callable[[C, I], Sequence[Line]]
type EffectsOf[I, C = RollContext] = Callable[[C, I], Sequence[effects.Effect]]
type BotchDiceOf[I, C = RollContext] = Callable[[C, I, Breakdown], int]
type DiceSource[I] = Callable[[RollContext | None, I], int]


@dataclass(frozen=True)
class RollKind[I, C = RollContext]:
    """A roll kind: the sources of its terms and the effects that change
    its whole sum. Its context is a character's RollContext unless it
    names another: another Roller's (RollContext[Roller]), or the fight
    itself for a fight's blows. `botch_dice` and `stress` declare the die
    `roll` throws for it."""

    name: str
    sources: tuple[Source[I, C], ...]
    effects: EffectsOf[I, C] | None = None
    season: bool = False
    botch_dice: int | BotchDiceOf[I, C] = 1
    stress: bool = True


@dataclass(frozen=True)
class BotchKind[I]:
    """A roll kind's botch dice: the sources that each add dice, each
    reading the roll context (None for a roll with no roller placed, such
    as a typed-in band's) and the roll kind's inputs. What doubles or
    floors the count is the roll kind's own named step."""

    name: str
    sources: tuple[DiceSource[I], ...]


def run[I, C](kind: RollKind[I, C], context: C, inputs: I) -> Breakdown:
    """The roll's Breakdown: its sources' lines in order, then its effects'
    flat amounts, totalled; then each multiplier listed, never applied: it
    is a step of the total's Halve or Increase stage (rules.stages), which
    the roll kind runs once its own whole-sum terms, such as the die, are
    in."""
    if kind.season:
        if not isinstance(context, RollContext):
            raise TypeError(f"{kind.name} is a season's work and needs a RollContext")
        context = cast(C, replace(context, season=True))
    lines = [line for source in kind.sources for line in source(context, inputs)]
    found = list(kind.effects(context, inputs)) if kind.effects is not None else []
    amounts = [
        Line(e.name, amount=e.amount, source=e.kind)
        for e in found
        if e.amount is not None
    ]
    multipliers = [
        Line(e.name, multiplier=e.modifier.multiplier, source=e.kind)
        for e in found
        if e.modifier.multiplier is not None
    ]
    terms = lines + amounts
    return Breakdown(
        total=sum(line.amount or 0 for line in terms), lines=terms + multipliers
    )


@dataclass(frozen=True)
class Rolled:
    """A roll kind run with its die thrown: the total (with the DE p. 7
    botch cap), the die, the Breakdown, and each stage that ran after the
    die (rules.stages; a botch's cap at least, and none for a roll with no
    multiplier or stage that doesn't botch)."""

    total: int
    die: dice.DieResult
    breakdown: Breakdown
    worked: tuple[Worked, ...] = ()

    @property
    def lines(self) -> tuple[Line, ...]:
        return tuple(self.breakdown.lines)

    @property
    def botched(self) -> bool:
        return self.die.botched


def roll[I, C: HasSaga | None](
    kind: RollKind[I, C],
    context: C,
    inputs: I,
    rng: random.Random,
    *,
    stress: bool | None = None,
    after: Sequence[Stage] = (),
) -> Rolled:
    """Run `kind`, throw its die on `rng`, and total them: the sum and the
    die, then the stages after the die (the Breakdown's multipliers and
    `after`, such as a spontaneous spell's Divide, in rules.stages' order,
    each rounded once), rounded down (DE p. 6). A botch counts no die, and
    its last stage caps it at 0 (DE p. 7), so no stage lifts a botch above
    0; the last stage's number, rounded down, is the total. The kind
    supplies whether it is a stress die, which `stress` overrides only
    where a caller's circumstance does, and how many botch dice it takes,
    which nothing overrides: dice a person typed are one of the kind's
    inputs. The die's saga is the context's (a roll with no
    context has none), so no second one can disagree with it."""
    saga = None if context is None else context.saga
    breakdown = run(kind, context, inputs)
    use_stress = kind.stress if stress is None else stress
    if use_stress:
        dice_count = (
            kind.botch_dice(context, inputs, breakdown)
            if callable(kind.botch_dice)
            else kind.botch_dice
        )
        die = dice.stress_die(rng, dice_count, saga=saga)
    else:
        die = dice.simple_roll(rng)
    steps = [*from_lines(breakdown.lines), *after]
    if die.botched:
        finished = finish(breakdown.total, [*steps, _BOTCH_CAP])
    else:
        finished = finish(breakdown.total + die.value, steps)
    return Rolled(
        total=finished.whole, die=die, breakdown=breakdown, worked=finished.worked
    )


def count_dice[I](kind: BotchKind[I], context: RollContext | None, inputs: I) -> int:
    """The botch dice the sources add up to."""
    return sum(source(context, inputs) for source in kind.sources)


def to_terms(breakdown: Breakdown) -> tuple[Term, ...]:
    """A Breakdown as a saved record's terms, in its order: each line with
    an amount (a multiplier is a step of its own)."""
    return tuple(
        (line.label, line.amount)
        for line in term_lines(breakdown)
        if line.amount is not None
    )


def term_lines(breakdown: Breakdown) -> tuple[Line, ...]:
    """The Breakdown's lines that are terms (to_terms), whole, for a view
    that also shows each line's note."""
    return tuple(line for line in breakdown.lines if line.amount is not None)
