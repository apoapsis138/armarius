"""Where every die comes from (ADR 0018).

A die source is injected wherever dice are thrown: the host's own
`SystemDice` in play, a `SeededDice` in tests, so a season advance gives
the same faces each time it is replayed.
"""

from __future__ import annotations

import random
import secrets
from typing import Protocol


class DieSource(Protocol):
    def face(self, sides: int) -> int:
        """One die of `sides` sides thrown: a face from 1 to `sides`."""
        ...


class SeededDice:
    """Dice that fall the same way every time for the same seed."""

    def __init__(self, seed: int) -> None:
        self._random = random.Random(seed)

    def face(self, sides: int) -> int:
        return self._random.randint(1, sides)


class SystemDice:
    """The host's dice in play, from the operating system's randomness."""

    def __init__(self) -> None:
        self._random = secrets.SystemRandom()

    def face(self, sides: int) -> int:
        return self._random.randint(1, sides)
