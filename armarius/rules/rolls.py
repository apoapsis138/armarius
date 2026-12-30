"""Every roll: a `Breakdown`, one ten-sided die and, if there is one, the
Ease Factor it is made against (DE p. 7).

Pattern: Value Object. A `Roll` holds what was asked and how the die fell;
its total, its botches and whether it succeeded are worked out from those.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import NamedTuple, get_args

from ..catalog import (
    DE_BOOK,
    MOST_EASE_FACTOR,
    Catalog,
    Citation,
    ReservesOfStrength,
    TotalKind,
)
from ..records import SagaInfo, check_int, choices_text
from .breakdown import Breakdown, BreakdownKind, Line, entry_line
from .context import RuleContext
from .dice import DieMode, DieNeed, DieSource
from .fatigue import fatigue_penalty
from .modifiers import collect_modifiers, facts_in_force
from .options import is_on
from .the_gift import gift_line
from .wounds import wound_penalty

ROLL_CITATION = Citation(book=DE_BOOK, page=7, verified=True)

#: The most botch dice a person may add or take away, and the most botch dice
#: any single roll throws in all (even with stacked repeatable entries). The
#: book limits neither; these keep mistyped numbers or stacked entries from
#: stalling a roll.
MOST_BOTCH_ADJUSTMENT = 100
MOST_BOTCH_DICE = 200

#: "The base for most situations is a single botch die" (DE p. 7).
BASE_BOTCH_DIE = Line(
    source_id="base", label="Base botch die", amount=1, citation=ROLL_CITATION
)

#: What each Confidence Point spent on a roll adds to its total (DE p. 29).
CONFIDENCE_BONUS = 3
CONFIDENCE_CITATION = Citation(book=DE_BOOK, page=29, verified=True)

#: The totals a botch makes 0 whatever was added (DE p. 213).
_BOTCHED_TO_ZERO: frozenset[TotalKind] = frozenset({"formulaic_casting"})
#: The rolls the book says can't botch (DE p. 144).
_NEVER_BOTCHES: frozenset[BreakdownKind] = frozenset({"sleep_disorder"})
#: The rolls no wound takes from (DE p. 405), and those whose Ease Factor is what
#: Fatigue takes from instead (DE p. 139).
_WITH_ANY_WOUND: frozenset[BreakdownKind] = frozenset({"recovery"})
_WITH_ANY_FATIGUE: frozenset[BreakdownKind] = frozenset({"night_terrors"})


@dataclass(frozen=True, slots=True, kw_only=True)
class Die:
    """The die as it fell. Faces are 0 to 9, as they are printed."""

    mode: DieMode
    #: Every throw of it: each 1 on a stress die, then the throw that ended it.
    faces: tuple[int, ...]
    #: The botch dice, thrown when a stress die's first face is 0.
    botch_faces: tuple[int, ...] = ()
    #: Whether the faces were entered by hand rather than rolled by the app.
    entered: bool = False

    @property
    def result(self) -> int:
        """A 0 is ten, except as a stress die's first face, and each 1 before
        the last face of a stress die doubles it (DE p. 7)."""
        if self.mode == "stress" and self.faces == (0,):
            return 0
        return (self.faces[-1] or 10) * 2 ** (len(self.faces) - 1)


def mode_thrown(saga: SagaInfo, asked: DieMode) -> DieMode:
    """The die thrown when `asked` is asked for: always a simple one while the
    saga has Stress dice switched off (DE p. 524)."""
    return asked if is_on(saga, "stress_dice") else "simple"


class Outcome(NamedTuple):
    """How a total did against what it had to reach."""

    met: bool
    #: How far the total is above it, below 0 if it fell short.
    margin: int


def against(total: int, target: Line) -> Outcome:
    """An action succeeds if its total equals or exceeds its target (DE
    p. 7)."""
    margin = total - target.amount
    return Outcome(met=margin >= 0, margin=margin)


def ease_factor(amount: int, catalog: Catalog) -> Line:
    """The Ease Factor a roll is made against, named from the catalog's Ease
    Factor table when `amount` hits one of its steps (DE p. 7, p. 8).
    ValueError for one out of bounds."""
    if abs(check_int(amount, "ease_factor")) > MOST_EASE_FACTOR:
        raise ValueError(
            f"An Ease Factor is from -{MOST_EASE_FACTOR} to {MOST_EASE_FACTOR}."
        )
    table = catalog.table_for("ease_factor")
    row = None if table is None else table.lookup(amount)
    if table is not None and row is not None:
        return entry_line(table, f"Ease Factor ({row.text('label')})", amount)
    return Line(
        source_id="ease_factor",
        label="Ease Factor",
        amount=amount,
        citation=ROLL_CITATION,
    )


def check_throw(mode: DieMode, *, botch_adjustment: int, cant_botch: bool) -> None:
    """ValueError for a die that can't be thrown as asked."""
    if mode not in get_args(DieMode):
        raise ValueError(f"A die is thrown as {choices_text(DieMode)}.")
    if abs(check_int(botch_adjustment, "botch_adjustment")) > MOST_BOTCH_ADJUSTMENT:
        raise ValueError(
            f"Botch dice can be changed by -{MOST_BOTCH_ADJUSTMENT} "
            f"to {MOST_BOTCH_ADJUSTMENT}."
        )
    if type(cant_botch) is not bool:
        raise ValueError("A roll can botch or it can't: say yes or no.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    breakdown: Breakdown
    die: Die
    #: The die whoever rolled asked for; `die.mode` is the one thrown.
    asked_mode: DieMode
    #: The botch dice whoever rolled asked to add to the base, or take away.
    botch_adjustment: int = 0
    #: Whether they, or the book, said the roll can't botch.
    cant_botch: bool = False
    #: What the total had to reach, if anything.
    target: Line | None = None
    #: Whether it stands for a whole season's activities.
    whole_season: bool = False
    #: The circumstances whoever rolled said it was made in.
    claimed_circumstances: frozenset[str] = frozenset()
    #: The Confidence Points spent on it since it was thrown.
    confidence_points: int = 0

    @property
    def lines(self) -> tuple[Line, ...]:
        """Everything added to the die. Confidence is last, as it may be spent
        once the result is known (DE p. 29)."""
        worked = self.breakdown.worked(self.die.result)
        if not self.confidence_points:
            return worked
        confidence = Line(
            source_id="confidence",
            label=f"Confidence Points spent: {self.confidence_points}",
            amount=CONFIDENCE_BONUS * self.confidence_points,
            citation=CONFIDENCE_CITATION,
        )
        return (*worked, confidence)

    @property
    def stress_switched_off(self) -> bool:
        """Whether a simple die was thrown for a stress one, because the saga
        has Stress dice switched off."""
        return self.asked_mode == "stress" and self.die.mode == "simple"

    @property
    def botches(self) -> int:
        """The zeros among the botch dice, and at least one for a 0 that a rule
        always makes a botch (DE p. 122)."""
        zeros = self.die.botch_faces.count(0)
        certain = self.breakdown.always_botches is not None and not self.cant_botch
        if certain and self.die.mode == "stress" and self.die.faces == (0,):
            return max(1, zeros)
        return zeros

    @property
    def botched(self) -> bool:
        return self.botches > 0

    @property
    def uncapped(self) -> int:
        """The die and everything added to it, whatever most it is held to."""
        return sum(line.amount for line in self.lines) + self.die.result

    @property
    def total(self) -> int:
        """The die and everything added to it. A botch is never above 0, but
        keeps a sum below it (DE p. 7), except that a botched Casting Total
        is always 0 (DE p. 213). A roll held to a most is never above it."""
        if not self.botched:
            most = self.breakdown.most
            return self.uncapped if most is None else min(self.uncapped, most.amount)
        if self.breakdown.total_kind in _BOTCHED_TO_ZERO:
            return 0
        return min(0, self.breakdown.total)

    @property
    def outcome(self) -> Outcome | None:
        """Whether it reached its target; None with nothing to reach. A
        botched 0 does reach a target of 0 or less, so ask `botched` first."""
        return None if self.target is None else against(self.total, self.target)


def with_every_roll(
    context: RuleContext, breakdown: Breakdown, mode: DieMode
) -> Breakdown:
    """`breakdown` with what The Gift adds to a roll with someone (DE p. 204),
    and what the entries they hold add to any roll, and to any thrown with a
    stress die (DE pp. 115, 130), and to one that adds their Strength what they
    draw from their Reserves (DE p. 106), less the penalties for their Fatigue
    and their wounds (DE pp. 403-404), but for the rolls each leaves whole. It
    adds to the score, as what "all rolls" have added is said to add to a
    Casting Score (DE p. 115)."""
    if any(line.source_id == "strength" for line in breakdown.lines):
        drawn = _reserves_drawn(context)
        breakdown = replace(breakdown, lines=(*breakdown.lines, *drawn))
    if felt := gift_line(context):
        breakdown = replace(breakdown, lines=(*breakdown.lines, felt))
    thrown = mode_thrown(context.saga, mode)
    kinds: tuple[TotalKind, ...] = ("every_roll", "stress_roll")
    for kind in kinds if thrown == "stress" else kinds[:1]:
        lines, _ = collect_modifiers(context, kind)
        botch_dice, _ = collect_modifiers(context, kind, affects="botch_dice")
        breakdown = replace(
            breakdown,
            lines=(*breakdown.lines, *lines),
            botch_dice=(*breakdown.botch_dice, *botch_dice),
        )
    less: tuple[Line, ...] = ()
    if breakdown.total_kind not in _WITH_ANY_FATIGUE:
        less = fatigue_penalty(context).lines
    if breakdown.total_kind not in _WITH_ANY_WOUND:
        less = (*less, *wound_penalty(context).lines)
    return replace(breakdown, lines=(*breakdown.lines, *less))


def _reserves_drawn(context: RuleContext) -> tuple[Line, ...]:
    character = context.character
    if not character.reserves_on or character.play_state == "In Creation":
        return ()
    return tuple(
        entry_line(entry, context.catalog.label(taken), fact.amount)
        for entry, taken, fact in facts_in_force(context, ReservesOfStrength)
    )


def never_botches(breakdown: Breakdown) -> bool:
    """Whether the book says that no roll of it can botch."""
    return breakdown.total_kind in _NEVER_BOTCHES


def base_botch_dice(breakdown: Breakdown, *, adjustment: int) -> tuple[Line, ...]:
    """The botch dice a stress roll of `breakdown` has before anyone changes
    them: one, and what the rules add or take away. `adjustment` is that change,
    which leaves more for a line with a floor to take (DE p. 91, "one less
    botch die than you normally would"). One with nothing left to take has no
    line."""
    lines = (BASE_BOTCH_DIE, *breakdown.botch_dice)
    count = adjustment + sum(line.amount for line in lines if line.amount > 0)
    taken: dict[int, int] = {}
    # The highest floor first, so the order they were taken in changes nothing.
    floored = [(line.floor, at) for at, line in enumerate(lines) if line.floor]
    for floor, at in sorted(floored, reverse=True):
        taken[at] = max(lines[at].amount, min(0, floor - count))
        count += taken[at]
    settled = (
        replace(line, amount=taken.get(at, line.amount))
        for at, line in enumerate(lines)
    )
    return tuple(line for line in settled if line.amount or not line.floor)


def botch_chance(botch_dice: int) -> Fraction:
    """How likely a stress roll with so many botch dice is to botch: a first
    0, then at least one more among them (DE p. 8). It nears 1 in 10 and
    never reaches it (DE p. 7)."""
    return Fraction(1, 10) * (1 - Fraction(9, 10) ** max(0, botch_dice))


def roll(
    dice: DieSource,
    breakdown: Breakdown,
    *,
    saga: SagaInfo,
    mode: DieMode,
    botch_adjustment: int = 0,
    cant_botch: bool = False,
    target: Line | None = None,
    whole_season: bool = False,
    claimed_circumstances: frozenset[str] = frozenset(),
) -> Roll:
    """Throw a die for `breakdown`. A stress die's first 0 throws the base
    botch dice and `botch_adjustment` more or fewer, never less than none; or
    none at all if the roll `cant_botch` (DE p. 7). With Stress dice switched
    off in `saga`, a simple die is thrown for a stress one (DE p. 524).
    ValueError, before anything is thrown, for what `check_throw` refuses."""
    check_throw(mode, botch_adjustment=botch_adjustment, cant_botch=cant_botch)
    cant_botch = cant_botch or never_botches(breakdown)
    thrown_mode = mode_thrown(saga, mode)
    dice.asking(DieNeed(kind=thrown_mode))
    faces = [_face(dice)]
    while thrown_mode == "stress" and faces[-1] == 1:
        dice.asking(DieNeed(kind="again"))
        faces.append(_face(dice))
    botch_faces: list[int] = []
    if thrown_mode == "stress" and faces == [0] and not cant_botch:
        lines = base_botch_dice(breakdown, adjustment=botch_adjustment)
        base = sum(line.amount for line in lines)
        thrown_botch = min(MOST_BOTCH_DICE, max(0, base + botch_adjustment))
        for index in range(1, thrown_botch + 1):
            dice.asking(
                DieNeed(kind="botch", botch_dice=thrown_botch, botch_index=index)
            )
            botch_faces.append(_face(dice))
    return Roll(
        breakdown=breakdown,
        die=Die(
            mode=thrown_mode,
            faces=tuple(faces),
            botch_faces=tuple(botch_faces),
            entered=dice.entered,
        ),
        asked_mode=mode,
        botch_adjustment=botch_adjustment,
        cant_botch=cant_botch,
        target=target,
        whole_season=whole_season,
        claimed_circumstances=claimed_circumstances,
    )


def _face(dice: DieSource) -> int:
    return dice.face(10) % 10
