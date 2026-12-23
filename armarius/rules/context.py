"""The frozen context every rule-engine calculation requires.

Pattern: Parameter Object. `RuleContext` and `Place` give no defaults on
themselves or any of their fields, so pyright refuses a caller that omits
the saga, character, place or catalog.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, get_args

from ..catalog import Catalog
from ..records import Character, SagaInfo, check_int

Realm = Literal["mundane", "magic", "faerie", "divine", "infernal"]
REALMS: tuple[Realm, ...] = get_args(Realm)


@dataclass(frozen=True, slots=True, kw_only=True)
class Place:
    """Where a character acts: its supernatural realm and aura rating
    (DE p. 410: mundane places have aura 0; supernatural auras rate 1 to 10)."""

    realm: Realm
    aura: int

    def __post_init__(self) -> None:
        if self.realm not in REALMS:
            raise ValueError(f"{self.realm!r} is not a known realm.")
        check_int(self.aura, "aura")
        if self.realm == "mundane":
            if self.aura != 0:
                raise ValueError("A mundane place has aura 0.")
        elif not 1 <= self.aura <= 10:
            raise ValueError(f"A {self.realm} aura must be between 1 and 10.")


#: For a total no aura can change.
NO_AURA = Place(realm="mundane", aura=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleContext:
    """Everything the rule engine reads to compute a total."""

    saga: SagaInfo
    character: Character
    place: Place
    catalog: Catalog
