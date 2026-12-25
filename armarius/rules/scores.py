"""Scores worked out from experience points (DE p. 49, Advancement Table), and
rounding."""

from __future__ import annotations

from fractions import Fraction
from math import ceil, floor, isqrt

from ..records import Art, Character

#: Experience points for each point of an Art's score (DE p. 49).
ART_STEP = 1


def score_from_xp(xp: int, step: int) -> int:
    """The highest score whose cost, `step` x score x (score + 1) / 2, is no
    more than `xp`: `step` is 1 for an Art and 5 for an Ability."""
    return (isqrt(8 * xp // step + 1) - 1) // 2


def xp_for_score(score: int, step: int) -> int:
    """What `score` costs in all, `step` x score x (score + 1) / 2."""
    return step * score * (score + 1) // 2


def score_progress(xp: int, step: int) -> float:
    """How far `xp` has come from what its score cost to what the next one
    does: 0 at the score, and never quite 1."""
    score = score_from_xp(xp, step)
    reached = xp_for_score(score, step)
    return (xp - reached) / (xp_for_score(score + 1, step) - reached)


def round_down(value: Fraction) -> int:
    """Rounded down, as every fraction is unless its rule says otherwise (DE
    p. 6). Below zero that is away from it: -2.5 is -3."""
    return floor(value)


def round_up(value: Fraction) -> int:
    """Rounded up, for a rule that says so (DE p. 6): -2.5 is -2."""
    return ceil(value)


def art_score(character: Character, art: Art) -> int:
    xp = next((held.xp for held in character.arts if held.art == art), 0)
    return score_from_xp(xp, ART_STEP)
