"""Fatigue levels and the Damage Table's wound ranges, as the book prints them
(DE pp. 403-404)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class FatigueLevel:
    name: str
    #: None where the book gives none.
    penalty: int | None
    #: How many minutes it takes to recover to the level before.
    recovery: int = 0


#: From the least fatigued to the most (DE pp. 403-404).
FATIGUE_LEVELS: Final = (
    FatigueLevel("Fresh", None),
    FatigueLevel("Winded", 0, 2),
    FatigueLevel("Weary", -1, 10),
    FatigueLevel("Tired", -3, 30),
    FatigueLevel("Dazed", -5, 60),
    FatigueLevel("Unconscious", None, 120),
)

#: Each wound short of death, with its penalty (DE p. 404).
_WOUNDS: Final = (
    ("Light", -1),
    ("Medium", -3),
    ("Heavy", -5),
    ("Incapacitating", None),
)


@dataclass(frozen=True, slots=True)
class WoundRange:
    """The damage past Soak that gives one kind of wound."""

    name: str
    low: int
    #: None for the range with no upper end.
    high: int | None
    #: None where the book gives none.
    penalty: int | None


def wound_ranges(size: int) -> tuple[WoundRange, ...]:
    """The Damage Table's row for that Size: each range is 5 + Size wide, and
    1 for a Size of -4 or less (DE p. 404)."""
    width = max(1, 5 + size)
    return (
        *(
            WoundRange(name, turn * width + 1, (turn + 1) * width, penalty)
            for turn, (name, penalty) in enumerate(_WOUNDS)
        ),
        WoundRange("Dead", len(_WOUNDS) * width + 1, None, None),
    )
