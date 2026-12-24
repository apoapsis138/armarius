"""Every step the checklist of a character In Creation has (ADR 0052)."""

from __future__ import annotations

from .creation import (
    CreationCheck,
    check_characteristics,
    check_personality_traits,
    check_reputations,
)
from .experience import check_aging_rolls, check_experience
from .houses import check_house
from .mythic_kinds import check_mythic_kind
from .virtue_points import VIRTUE_AND_FLAW_CHECKS

#: In the book's order.
CHARACTER_CHECKS: tuple[CreationCheck, ...] = (
    check_house,
    check_mythic_kind,
    *VIRTUE_AND_FLAW_CHECKS,
    check_characteristics,
    check_experience,
    check_aging_rolls,
    check_personality_traits,
    check_reputations,
)
