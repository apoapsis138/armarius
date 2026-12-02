"""Personality Flaws as Personality Traits: a Minor Personality Flaw is
represented by a trait of +3 or -3 and a Major one by +6 or -6 (DE p. 52;
Realms of Power: The Infernal p. 24 reads them the same way for sin).

Rules: Personality Traits.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .. import catalog
from ..models import Character

SOURCE = "Ars Magica Definitive Edition, Chapter Three: Characters, Personality Traits, p. 52"

MINOR_FLAW_SCORE = 3
MAJOR_FLAW_SCORE = 6

#: Personality Flaws whose name reads as a trait ("Wrathful +6"): a
#: character with one is nudged to add its trait. The rest name a
#: situation or an object (Vow, Fear, Church Upbringing) and aren't.
TRAIT_NAMED: frozenset[str] = frozenset(
    {
        "Ambitious",
        "Avaricious",
        "Busybody",
        "Carefree",
        "Compassionate",
        "Depraved",
        "Depressed",
        "Dispassionate",
        "Driven",
        "Dutybound",
        "Envious",
        "Generous",
        "Greedy",
        "Humble",
        "Lecherous",
        "Meddler",
        "Optimistic",
        "Overconfident",
        "Oversensitive",
        "Pagan",
        "Pessimistic",
        "Pious",
        "Proud",
        "Rebellious",
        "Reckless",
        "Reclusive",
        "Secretive",
        "Slothful",
        "Soft-Hearted",
        "Temperate",
        "Wrathful",
    }
)


@dataclass(frozen=True)
class PersonalityFlaw:
    """A Personality Flaw the character has: its name and tier."""

    name: str
    tier: str

    @property
    def is_major(self) -> bool:
        return self.tier == "Major"

    @property
    def score(self) -> int:
        return flaw_trait_score(self.tier)


def flaw_trait_score(tier: str) -> int:
    """The trait score a Personality Flaw of that tier stands for."""
    return MAJOR_FLAW_SCORE if tier == "Major" else MINOR_FLAW_SCORE


def _key(text: str) -> str:
    return text.strip().casefold()


def names_flaw(trait: str, flaw: str) -> bool:
    """A trait named for the Flaw: its whole name ("Wrathful"), its name
    before a detail ("Driven (Avenge Father)"), or the Flaw named in
    brackets ("Quick to anger (Wrathful)"); capitals aside."""
    if _key(trait.split("(", 1)[0]) == _key(flaw):
        return True
    return any(
        _key(inner) == _key(flaw) for inner in re.findall(r"\(([^()]+)\)", trait)
    )


def has_flaw_trait(character: Character, flaw: PersonalityFlaw) -> bool:
    """Whether any of the character's traits is named for the Flaw."""
    return any(names_flaw(t.name, flaw.name) for t in character.personality_traits)


def personality_flaws(character: Character) -> list[PersonalityFlaw]:
    """The character's Personality Flaws, in the order taken."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    found: list[PersonalityFlaw] = []
    for vf in character.virtues_flaws:
        definition = by_id.get(vf.vf_id)
        if (
            definition is not None
            and definition.type == "Flaw"
            and definition.category == "Personality"
        ):
            found.append(PersonalityFlaw(definition.name, definition.tier))
    return found
