"""What happens to a total after its sum: the same stages, in one order,
for every total (Apoapsis's ruling of 2026-12-15).

1. Divide: a spontaneous spell's Casting Score by 5, or by 2 with a stress
   die (DE p. 214).
2. Add what applies to the whole total, not to the score (DE p. 214:
   "Modifiers that affect the casting total are not divided"), such as
   Life Boost (DE p. 91) or Corrupted Arts (DE pp. 123-124).
3. Halve: a Deficiency and every other halving, multiplied together and
   rounded down once (DE pp. 125, 152).
4. Increase: Affinity's half again, rounded up (DE p. 69).
5. Cap: a ceiling the total may not pass.

A total uses only the stages it needs. Each stage rounds once, as its
rule says; where a rule doesn't say, down (DE p. 6). A rule that gives its
own order passes it to finish().

Pattern: a Pipeline of plain stages, each a name, its steps (breakdown
Lines) and its rounding; a roll kind (roll_engine, Strategy) carries the
halvings and increases its effects found, as multiplier lines."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction

from .breakdown import Line
from .rounding import round_down, round_up

SOURCE = (
    "Ars Magica Definitive Edition: Rounding, p. 6; Spontaneous Magic,"
    " p. 214; Deficient Technique/Form, p. 125; Affinity with (Art), p. 69"
)

type Rounding = Callable[[Fraction], int]

DIVIDE = "Divide"
ADD = "Add"
HALVE = "Halve"
INCREASE = "Increase"
CAP = "Cap"

#: The order every total's stages run in, unless its rule gives another.
ORDER = (DIVIDE, ADD, HALVE, INCREASE, CAP)


@dataclass(frozen=True)
class Stage:
    """One stage of a total: its name (one of ORDER), its steps and how it
    rounds (None: it leaves the number as it is)."""

    name: str
    steps: tuple[Line, ...]
    rounding: Rounding | None = None


@dataclass(frozen=True)
class Worked:
    """A stage as a total ran it: the number before and after."""

    stage: Stage
    before: float
    after: float

    @property
    def factor(self) -> Fraction:
        """What the stage's steps multiply by together (1 for none)."""
        return _product(self.stage.steps)


def divide(label: str, by: int, rounding: Rounding = round_down) -> Stage:
    """Dividing the total by `by`, rounded as the rule says."""
    return Stage(DIVIDE, (Line(label, multiplier=1 / by),), rounding)


def add(*steps: Line) -> Stage:
    """Amounts added to the whole total; no rounding."""
    return Stage(ADD, steps)


def halve(*steps: Line) -> Stage:
    """Halvings, multiplied together and rounded down once."""
    return Stage(HALVE, steps, round_down)


def increase(*steps: Line) -> Stage:
    """Increases (Affinity's half again), rounded up once."""
    return Stage(INCREASE, steps, round_up)


def cap(label: str, ceiling: float) -> Stage:
    """A ceiling the total may not pass."""
    return Stage(CAP, (Line(label, amount=ceiling),))


def from_lines(lines: Iterable[Line]) -> list[Stage]:
    """The stages a Breakdown's multiplier lines make: below 1 halves,
    above 1 increases."""
    lines = [line for line in lines if line.multiplier is not None]
    found = []
    halving = [line for line in lines if (line.multiplier or 0) < 1]
    raising = [line for line in lines if (line.multiplier or 0) > 1]
    if halving:
        found.append(halve(*halving))
    if raising:
        found.append(increase(*raising))
    return found


def finish(
    subtotal: float, stages: Iterable[Stage], order: Sequence[str] = ORDER
) -> tuple[float, tuple[Worked, ...]]:
    """The total once its stages have run on `subtotal`, in `order`, and
    each stage as it ran. Stages of the same name run as one, rounded
    once; a total with no stages is its subtotal."""
    merged = _merged(stages, order)
    if not merged:
        return subtotal, ()
    value: Fraction | int = Fraction(subtotal)
    worked = []
    for name in order:
        stage = merged.get(name)
        if stage is None:
            continue
        before = value
        value = _apply(stage, value)
        if stage.rounding is not None:
            value = stage.rounding(value)
        worked.append(Worked(stage, float(before), float(value)))
    total = value if isinstance(value, int) else float(value)
    return total, tuple(worked)


def _merged(stages: Iterable[Stage], order: Sequence[str]) -> dict[str, Stage]:
    merged: dict[str, Stage] = {}
    for stage in stages:
        if stage.name not in order:
            raise ValueError(f"{stage.name} is not a stage of this total")
        held = merged.get(stage.name)
        if held is None:
            merged[stage.name] = stage
        elif held.rounding is not stage.rounding:
            raise ValueError(f"{stage.name} rounds one way, once")
        else:
            merged[stage.name] = Stage(
                stage.name, held.steps + stage.steps, stage.rounding
            )
    return merged


def _apply(stage: Stage, value: Fraction | int) -> Fraction:
    value = Fraction(value)
    if stage.name == CAP:
        return min(value, *(Fraction(line.amount or 0) for line in stage.steps))
    value += sum(Fraction(line.amount or 0) for line in stage.steps)
    return value * _product(stage.steps)


def _product(steps: Iterable[Line]) -> Fraction:
    factor = Fraction(1)
    for line in steps:
        if line.multiplier is not None:
            factor *= Fraction(line.multiplier).limit_denominator(1000)
    return factor
