"""The frozen context every rule-engine calculation requires.

Pattern: Parameter Object. `RuleContext` and `Place` give no defaults on
themselves or any of their fields, so strict pyright refuses a caller that
omits the saga, character or place.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..records import Character, SagaInfo

Realm = Literal["mundane", "magic", "faerie", "divine", "infernal"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Place:
    """Where a character acts: its supernatural realm and aura rating
    (DE p. 410: mundane places have aura 0; supernatural auras rate 1 to 10)."""

    realm: Realm
    aura: int

    def __post_init__(self) -> None:
        if isinstance(self.aura, bool) or self.aura < 0:
            raise ValueError("aura must be a non-negative integer.")
        if self.realm == "mundane" and self.aura != 0:
            raise ValueError("A mundane place has aura 0.")
        if self.realm != "mundane" and self.aura == 0:
            raise ValueError(f"A {self.realm} aura must be at least 1.")


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleContext:
    """Everything the rule engine reads to compute a total."""

    saga: SagaInfo
    character: Character
    place: Place
