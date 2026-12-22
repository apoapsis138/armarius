"""Every roll: a `Breakdown` and one ten-sided die (DE p. 7)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .breakdown import Breakdown

DieMode = Literal["simple", "stress"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Die:
    """The die as it fell. Faces are 0 to 9, as they are printed."""

    mode: DieMode
    #: Every throw of it: each 1 on a stress die, then the throw that ended it.
    faces: tuple[int, ...]
    #: The botch dice, thrown when a stress die's first face is 0.
    botch_faces: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    breakdown: Breakdown
    die: Die
