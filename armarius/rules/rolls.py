"""Every roll: a `Breakdown` and one ten-sided die (DE p. 7)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, get_args

from ..catalog import TotalKind
from ..records import check_int
from .breakdown import Breakdown
from .dice import DieSource

DieMode = Literal["simple", "stress"]

#: The most botch dice a person may ask for. The book sets no limit; this one
#: keeps a mistyped number from being thrown.
MOST_BOTCH_DICE = 100

#: The totals a botch makes 0 whatever was added (DE p. 213).
_BOTCHED_TO_ZERO: frozenset[TotalKind] = frozenset({"formulaic_casting"})


@dataclass(frozen=True, slots=True, kw_only=True)
class Die:
    """The die as it fell. Faces are 0 to 9, as they are printed."""

    mode: DieMode
    #: Every throw of it: each 1 on a stress die, then the throw that ended it.
    faces: tuple[int, ...]
    #: The botch dice, thrown when a stress die's first face is 0.
    botch_faces: tuple[int, ...] = ()

    @property
    def result(self) -> int:
        """A 0 is ten, except as a stress die's first face, and each 1 before
        the last face of a stress die doubles it (DE p. 7)."""
        if self.mode == "stress" and self.faces == (0,):
            return 0
        return (self.faces[-1] or 10) * 2 ** (len(self.faces) - 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    breakdown: Breakdown
    die: Die

    @property
    def botches(self) -> int:
        return self.die.botch_faces.count(0)

    @property
    def total(self) -> int:
        """The die and everything added to it. A botch is never above 0, but
        keeps a sum below it (DE p. 7), except that a botched Casting Total
        is always 0 (DE p. 213)."""
        if not self.botches:
            return self.breakdown.total + self.die.result
        if self.breakdown.total_kind in _BOTCHED_TO_ZERO:
            return 0
        return min(0, self.breakdown.total)


def roll(
    dice: DieSource, breakdown: Breakdown, *, mode: DieMode, botch_dice: int
) -> Roll:
    """Throw a die for `breakdown`. `botch_dice` are the storyguide's for the
    situation; the breakdown's own are added to them."""
    if mode not in get_args(DieMode):
        raise ValueError("A die is thrown as 'simple' or 'stress'.")
    if not 0 <= check_int(botch_dice, "botch_dice") <= MOST_BOTCH_DICE:
        raise ValueError(f"There can be from 0 to {MOST_BOTCH_DICE} botch dice.")
    faces = [_face(dice)]
    while mode == "stress" and faces[-1] == 1:
        faces.append(_face(dice))
    botch_faces: tuple[int, ...] = ()
    if mode == "stress" and faces == [0]:
        thrown = botch_dice + sum(line.amount for line in breakdown.botch_dice)
        botch_faces = tuple(_face(dice) for _ in range(thrown))
    return Roll(
        breakdown=breakdown,
        die=Die(mode=mode, faces=tuple(faces), botch_faces=botch_faces),
    )


def _face(dice: DieSource) -> int:
    return dice.face(10) % 10
