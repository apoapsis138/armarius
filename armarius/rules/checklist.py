"""Every step the checklist of a character In Creation has (ADR 0052)."""

from __future__ import annotations

from collections.abc import Mapping
from itertools import chain
from typing import Final, Literal

from .creation import (
    CreationCheck,
    check_characteristics,
    check_personality_traits,
    check_reputations,
)
from .creation_seasons import check_opening, check_seasons
from .experience import (
    check_aging_rolls,
    check_apprenticeship_years,
    check_experience,
)
from .gear import check_starting_gear
from .houses import check_house
from .magical_traditions import check_tradition
from .mythic_kinds import check_mythic_kind
from .virtue_points import VIRTUE_AND_FLAW_CHECKS

#: A part of making a character that is gone through on its own.
CreationPart = Literal[
    "concept", "virtues", "characteristics", "experience", "equipment", "finishing"
]

#: The checks of each part, in the book's order.
CHECKS_BY_PART: Final[Mapping[CreationPart, tuple[CreationCheck, ...]]] = {
    "concept": (
        check_house,
        check_tradition,
        check_mythic_kind,
        check_apprenticeship_years,
    ),
    "virtues": VIRTUE_AND_FLAW_CHECKS,
    "characteristics": (check_characteristics,),
    "experience": (check_experience, check_seasons, check_opening),
    "equipment": (check_starting_gear,),
    "finishing": (
        check_aging_rolls,
        check_personality_traits,
        check_reputations,
    ),
}
CHARACTER_CHECKS: tuple[CreationCheck, ...] = tuple(
    chain.from_iterable(CHECKS_BY_PART.values())
)
