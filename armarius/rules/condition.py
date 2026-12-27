"""Fatigue levels and the Damage Table's wound ranges, as the book prints them
(DE pp. 403-404)."""

from __future__ import annotations

from typing import Final, NamedTuple


class FatigueLevel(NamedTuple):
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


class WoundRange(NamedTuple):
    """The damage past Soak that gives one kind of wound."""

    name: str
    #: None where the book gives none.
    penalty: int | None
    low: int
    #: None for death, which has no upper end.
    high: int | None


def wound_ranges(size: int) -> tuple[WoundRange, ...]:
    """The Damage Table's row for that Size: each range is 5 + Size wide, and
    1 for a Size of -4 or less (DE p. 404)."""
    width = max(1, 5 + size)
    return (
        WoundRange("Light", -1, 1, width),
        WoundRange("Medium", -3, width + 1, 2 * width),
        WoundRange("Heavy", -5, 2 * width + 1, 3 * width),
        WoundRange("Incapacitating", None, 3 * width + 1, 4 * width),
        WoundRange("Dead", None, 4 * width + 1, None),
    )
