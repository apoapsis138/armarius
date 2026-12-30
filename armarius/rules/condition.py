"""Fatigue levels and the Damage Table's wound ranges, as the book prints them
(DE pp. 403-404), and who is past acting."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal, NamedTuple

from ..records import Character, WoundLevel

#: What damage past Soak does: a wound, or death.
Severity = WoundLevel | Literal["Dead"]
#: What each wound takes from every action; None where the book gives none (DE
#: p. 404).
WOUND_PENALTIES: Final[Mapping[Severity, int | None]] = MappingProxyType(
    {"Light": -1, "Medium": -3, "Heavy": -5, "Incapacitating": None, "Dead": None}
)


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

    name: Severity
    low: int
    #: None for death, which has no upper end.
    high: int | None


def wound_ranges(size: int) -> tuple[WoundRange, ...]:
    """The Damage Table's row for that Size: each range is 5 + Size wide, and
    1 for a Size of -4 or less (DE p. 404)."""
    width = max(1, 5 + size)
    return (
        WoundRange("Light", 1, width),
        WoundRange("Medium", width + 1, 2 * width),
        WoundRange("Heavy", 2 * width + 1, 3 * width),
        WoundRange("Incapacitating", 3 * width + 1, 4 * width),
        WoundRange("Dead", 4 * width + 1, None),
    )


def is_dead(character: Character) -> bool:
    """One In Creation is alive whatever is saved."""
    return character.dead_on is not None and character.play_state != "In Creation"


def is_incapacitated(character: Character) -> bool:
    """Whether a wound keeps them from acting at all (DE p. 404)."""
    return character.play_state != "In Creation" and any(
        wound.level == "Incapacitating" for wound in character.wounds
    )


def has_days(character: Character) -> bool:
    """Whether the passing days do anything to them: only to the living, once
    they are In Play."""
    return character.play_state == "In Play" and not is_dead(character)
