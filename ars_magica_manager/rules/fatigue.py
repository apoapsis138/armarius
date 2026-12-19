"""Fatigue Levels: the one place a record's level changes.

- Six levels, Fresh, Winded, Weary, Tired, Dazed and Unconscious; a
  character loses them one at a time and can lose none past Unconscious.
- Short- and long-term Fatigue come off the same levels: long-term ones
  are among those lost, so a character back at a level has no more
  long-term Fatigue than the levels still lost (DE pp. 403-404).
- Unconscious ends the Ríastradh (The Contested Isle p. 121): the
  callers that tire a character report it, as the line is theirs to say.
"""

from __future__ import annotations

from typing import Protocol

from ..models import FATIGUE_LEVELS, Character, FatigueLevel
from . import body

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, Fatigue, pp. 403-404"
)


class HasFatigue(Protocol):
    """Anything with a Fatigue Level: a character, familiar, creature or
    combatant."""

    fatigue_level: FatigueLevel


def set_fatigue(record: HasFatigue, level: FatigueLevel) -> None:
    """Put `record` at `level`, a character's long-term Fatigue coming
    back with the levels regained."""
    record.fatigue_level = level
    if isinstance(record, Character):
        lost = FATIGUE_LEVELS.index(level)
        record.long_term_fatigue = max(0, min(record.long_term_fatigue, lost))
        body.clamp_deprived_fatigue(record.wounds, record.long_term_fatigue)


def rest(character: Character, *, night: bool, unregainable: int) -> int:
    """Rest Short-Term Fatigue and, overnight, one recoverable Long-Term level."""
    before = FATIGUE_LEVELS.index(character.fatigue_level)
    long_term = min(before, character.long_term_fatigue)
    floor = max(0, min(long_term, unregainable))
    after = max(floor, long_term - int(night))
    if after < before:
        set_fatigue(character, FATIGUE_LEVELS[after])
    return before - after


def tire(record: HasFatigue, levels: int, long_term: bool = False) -> int:
    """Lose `levels` Fatigue levels (regain them for fewer than none),
    stopping at Fresh and at Unconscious; the levels moved. `long_term`:
    a character's levels lost are long-term ones."""
    if levels == 0:
        return 0
    at = (
        FATIGUE_LEVELS.index(record.fatigue_level)
        if record.fatigue_level in FATIGUE_LEVELS
        else 0
    )
    after = max(0, min(len(FATIGUE_LEVELS) - 1, at + levels))
    set_fatigue(record, FATIGUE_LEVELS[after])
    if long_term and isinstance(record, Character) and after > at:
        record.long_term_fatigue = min(record.long_term_fatigue + after - at, after)
    return after - at
