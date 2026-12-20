"""Dice: simple and stress dice, botch dice, and rolls against
an Ease Factor. Every function takes the random number generator, so a
caller (or a test) decides the source of chance.

- Simple die: 1d10, a 0 reads as 10. Never botches or explodes.
- Stress die: 2-9 at face value; a 1 re-rolls and doubles (each further 1
  doubles again, and a re-rolled 0 reads as 10); a 0 on the first throw is
  0, and the botch dice are rolled: any 0 among them is a botch.
- A botched roll totals min(0, modifiers): the Characteristic, Ability and
  positive modifiers are cancelled.

With the saga's "Simple dice only" option on (rules.options), every stress
die is rolled as a simple die.

Each whole die made here (a simple die, a stress die with its doublings
and botch dice, a lone roll of botch dice) is told to the source of
chance, if it listens (`die_made`), so a recording source can keep the
die whole rather than as loose faces (table_rolls.RecordingDice).

No screen uses botch_chance(), ease_factor_label() yet: they are the rules
for screens still to come, and only the tests call them.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from ..models import Saga
from . import options

SOURCE = (
    "Ars Magica Definitive Edition, Chapter One: Introduction, Simple Die, Stress Die "
    "and Botch Dice, pp. 7-8"
)


@runtime_checkable
class Counting(Protocol):
    """A source that tracks entered dice and app rolls under Every die entered."""

    label: str
    entered_count: int
    app_rolled: int

    def rolling(self, label: str) -> None: ...


def counted(rng: random.Random) -> tuple[int, int]:
    if isinstance(rng, Counting):
        return rng.entered_count, rng.app_rolled
    return 0, 0


#: The Ease Factor labels (DE Chapter One, Ease Factors).
EASE_FACTORS: tuple[tuple[int, str], ...] = (
    (0, "Trivial"),
    (3, "Simple"),
    (6, "Easy"),
    (9, "Average"),
    (12, "Hard"),
    (15, "Very Hard"),
    (18, "Impressive"),
    (21, "Remarkable"),
    (24, "Almost impossible"),
)


@dataclass(frozen=True)
class Throw:
    """One throw's part in its die, as a source that asks for faces is
    told it: `why` as a person reads it ("stress die", "a 1: roll again and
    double"); whether it `continues` the die before it (a 1's next throw, a
    first 0's botch dice, a lone roll's later botch dice) rather than
    starting one; for the first of a roll of botch dice alone (an unsafe
    laboratory's), how many there are (`botch_dice_alone`); and the die's
    `sides` (10 but for other tabletops' dice)."""

    why: str
    continues: bool = False
    botch_dice_alone: int = 0
    sides: int = 10


@runtime_checkable
class Listening(Protocol):
    """A source of chance that is told about the dice to come, so one that
    asks a person for faces knows what to ask, and one that records keeps
    whole dice (recorded_dice.DrawnDice listens, doing nothing by default):
    the roll the next dice are for ("Bero's Defence"), the next throw's
    part in its die, how many botch dice the next stress die takes, and
    each whole die once made."""

    def rolling(self, label: str) -> None: ...

    def throwing(self, throw: Throw) -> None: ...

    def taking_botch_dice(self, count: int) -> None: ...

    def die_made(self, die: DieResult) -> None: ...


def heard(rng: random.Random) -> Listening | None:
    """`rng`, if it listens."""
    return rng if isinstance(rng, Listening) else None


def _d10(rng: random.Random, throw: Throw | str) -> int:
    """One throw of a d10, as its face: 0-9. Its part in its die (a new
    die's `why`, "stress die", or a whole `Throw`) is told to the source
    first, if it listens, so a source that asks a person for the face
    (entered_dice) can say what to throw."""
    if (listener := heard(rng)) is not None:
        listener.throwing(throw if isinstance(throw, Throw) else Throw(throw))
    return rng.randrange(10)


def die(rng: random.Random, sides: int) -> int:
    """One die of `sides` sides, 1 to `sides`, drawn as a d10 is: one
    randrange from the source, told first what is thrown ("d6"). Other
    tabletops' dice (a d6, a d100), not Ars Magica's own."""
    if (listener := heard(rng)) is not None:
        listener.throwing(Throw(f"d{sides}", sides=sides))
    return rng.randrange(sides) + 1


def rolling(rng: random.Random, label: str) -> None:
    """Tell `rng`, if it listens, which roll the next dice are for
    ("Bero's Defence")."""
    if (listener := heard(rng)) is not None:
        listener.rolling(label)


#: Each throw's part in its die, as a source that asks for faces names it.
STRESS = "stress die"
AGAIN = "a 1: roll again and double"
SIMPLE = "simple die"


def botch_why(index: int, count: int) -> str:
    """Botch die `index` of `count`'s part in a stress die's first 0."""
    return "a 0: the botch die" if count == 1 else f"a 0: botch die {index} of {count}"


def lone_botch_why(index: int, count: int) -> str:
    """Botch die `index` of `count`'s part in a roll of botch dice alone."""
    return f"botch die {index} of {count}"


def _made(rng: random.Random, die: DieResult) -> None:
    """Tell `rng` the whole die just made from it, if it listens."""
    if (listener := heard(rng)) is not None:
        listener.die_made(die)


def simple_die(rng: random.Random) -> int:
    """1-10 (a 0 reads as 10)."""
    face = _d10(rng, SIMPLE)
    _made(rng, DieResult(value=face or 10, faces=(face,), stress=False))
    return face or 10


@dataclass(frozen=True)
class DieResult:
    """A die's value, the faces thrown for it, and for a stress die that
    showed 0, the botch dice and how many of them came up 0."""

    value: int
    faces: tuple[int, ...]
    stress: bool = True
    botch_faces: tuple[int, ...] = ()

    @property
    def botches(self) -> int:
        """How many botch dice showed 0: 0 is no botch, 1 bad, 2 worse, 3+
        about as bad as it gets."""
        return self.botch_faces.count(0)

    @property
    def botched(self) -> bool:
        return self.botches > 0

    @property
    def doublings(self) -> int:
        """How many 1s the stress die exploded on."""
        return self.faces[:-1].count(1) if self.stress else 0


def stress_die(
    rng: random.Random, botch_dice: int = 1, *, saga: Saga | None = None
) -> DieResult:
    """A stress die with `botch_dice` botch dice (0 when disaster can't be
    the outcome). A simple die instead when the saga rolls simple dice only."""
    if options.is_on(saga, options.SIMPLE_DICE_ONLY):
        value = simple_die(rng)
        return DieResult(value=value, faces=(value % 10,), stress=False)
    count = max(botch_dice, 0)
    if (listener := heard(rng)) is not None:
        listener.taking_botch_dice(count)
    first = _d10(rng, STRESS)
    if first == 0:
        botch_faces = tuple(
            _d10(rng, Throw(botch_why(i + 1, count), continues=True))
            for i in range(count)
        )
        result = DieResult(value=0, faces=(0,), botch_faces=botch_faces)
        _made(rng, result)
        return result
    faces = [first]
    multiplier = 1
    while faces[-1] == 1:
        multiplier *= 2
        faces.append(_d10(rng, Throw(AGAIN, continues=True)))
    last = faces[-1] if len(faces) == 1 else (faces[-1] or 10)
    result = DieResult(value=last * multiplier, faces=tuple(faces))
    _made(rng, result)
    return result


def botch_roll(rng: random.Random, botch_dice: int, *, saga: Saga | None = None) -> int:
    """A roll of `botch_dice` botch dice on their own (an unsafe
    laboratory's): the zeroes showing. None when the saga rolls simple
    dice only."""
    if options.is_on(saga, options.SIMPLE_DICE_ONLY):
        return 0
    count = max(botch_dice, 0)
    botch_faces = tuple(
        _d10(
            rng,
            Throw(
                lone_botch_why(i + 1, count),
                continues=i > 0,
                botch_dice_alone=count if i == 0 else 0,
            ),
        )
        for i in range(count)
    )
    if botch_faces:
        _made(rng, DieResult(value=0, faces=(), botch_faces=botch_faces))
    return botch_faces.count(0)


def simple_roll(rng: random.Random) -> DieResult:
    value = simple_die(rng)  # told to rng there
    return DieResult(value=value, faces=(value % 10,), stress=False)


def rolled_total(modifiers: int, die: int, botched: bool) -> int:
    """A roll's total: its modifiers and die, or on a botch no higher than
    0, the modifiers when they are below it (DE p. 7)."""
    return min(0, modifiers) if botched else modifiers + die


@dataclass(frozen=True)
class Roll:
    """A roll: its modifiers (Characteristic + Ability + the rest), the die,
    and the total, compared with an Ease Factor when there is one."""

    modifiers: int
    die: DieResult
    ease_factor: int | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return rolled_total(self.modifiers, self.die.value, self.die.botched)

    @property
    def succeeded(self) -> bool | None:
        """Total >= Ease Factor (None with no Ease Factor); a botch fails."""
        if self.ease_factor is None:
            return None
        return not self.die.botched and self.total >= self.ease_factor

    @property
    def margin(self) -> int | None:
        """How far the total beat (or missed) the Ease Factor."""
        return None if self.ease_factor is None else self.total - self.ease_factor


def roll(
    rng: random.Random,
    modifiers: int,
    *,
    ease_factor: int | None = None,
    stress: bool = True,
    botch_dice: int = 1,
    saga: Saga | None = None,
) -> Roll:
    """Roll `modifiers` + a die, against `ease_factor` if given."""
    die = stress_die(rng, botch_dice, saga=saga) if stress else simple_roll(rng)
    return Roll(modifiers=modifiers, die=die, ease_factor=ease_factor)


def botch_chance(botch_dice: int) -> float:
    """The chance a stress roll botches with this many botch dice: the die
    must first show 0 (1 in 10), then at least one botch die a 0."""
    if botch_dice <= 0:
        return 0.0
    return 0.1 * (1 - 0.9**botch_dice)


def ease_factor_label(ease_factor: int) -> str:
    """The book's word for an Ease Factor: the highest band it reaches."""
    label = EASE_FACTORS[0][1]
    for threshold, name in EASE_FACTORS:
        if ease_factor >= threshold:
            label = name
    return label
