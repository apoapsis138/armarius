"""Scores worked out from experience points (DE p. 49, Advancement Table)."""

from __future__ import annotations

from math import isqrt

from ..records import Art, Character


def score_from_xp(xp: int, step: int) -> int:
    """The highest score whose cost, `step` x score x (score + 1) / 2, is no
    more than `xp`: `step` is 1 for an Art and 5 for an Ability."""
    return (isqrt(8 * xp // step + 1) - 1) // 2


def art_score(character: Character, art: Art) -> int:
    xp = next((held.xp for held in character.arts if held.art == art), 0)
    return score_from_xp(xp, 1)
