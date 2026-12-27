"""The frozen context every rule-engine calculation requires.

Pattern: Parameter Object. The saga, character, place and catalog have no
defaults, so pyright refuses a caller that omits one. Only a roll has claimed
circumstances and picked amounts, so those default to none.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from ..catalog import Catalog, VirtueFlawAllowance
from ..records import (
    REALMS,
    Character,
    Realm,
    SagaInfo,
    check_int,
    check_plain_id,
)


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

#: The most circumstances one roll may claim. The book has no limit; this keeps
#: a hostile message small.
MOST_CLAIMED = 50


def check_claimed[C: (tuple[str, ...], list[str])](claimed: C) -> C:
    """`claimed`, holding distinct plain ids. ValueError, repeating none of
    them, otherwise."""
    # A bare word would otherwise pass as a claim of each of its letters.
    if not isinstance(claimed, (tuple, list)):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise ValueError("Circumstances must be a list.")
    if len(claimed) > MOST_CLAIMED:
        raise ValueError(
            f"At most {MOST_CLAIMED} circumstances can be claimed on a roll."
        )
    for each in claimed:
        check_plain_id(each, "circumstance")
    if len(set(claimed)) != len(claimed):
        raise ValueError("Each circumstance can be claimed once.")
    return claimed


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleContext:
    """Everything the rule engine reads to compute a total."""

    saga: SagaInfo
    character: Character
    place: Place
    catalog: Catalog
    #: What the roller says is so, such as that the roll involves sight. The
    #: troupe judges whether it is.
    claimed_circumstances: frozenset[str] = frozenset()
    #: What the storyguide picked for this roll within a printed range, by the
    #: id of the held entry that has it (DE p. 92, Luck).
    picked_amounts: Mapping[str, int] = field(
        default_factory=dict[str, int], hash=False
    )

    @property
    def allowance(self) -> VirtueFlawAllowance | None:
        """What is so of everyone of the character's type. While the catalog has
        none for it no rule of a type applies: they have Confidence, are of no
        House or kind of Mythic Companion by type, and have what The Gift lets
        anyone have."""
        return self.catalog.allowance_for(self.character.type)
