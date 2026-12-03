"""What a Ritual does once it is cast, for the Rituals whose effect the app
keeps: so far the Aegis of the Hearth, which raises a covenant's Aegis.

- **The Aegis of the Hearth** (DE pp. 370-371, ReVi General Ritual, Year
  duration): the covenant's Aegis is the spell's level, its Penetration the
  Casting Total less the level plus the caster's Penetration (a tablet's
  roll has no Penetration: DE p. 263), and those who take part in the
  casting are its natives. A new casting replaces the last, at a higher
  level or not (errata p. 32), so the date it was cast and its natives
  are kept with it.

Pattern: a Strategy reduced to a dict, EFFECTS, from a spell's name to the
function that applies it. A later Ritual's effect is one more entry, and a
Ritual with none is simply not in it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .. import catalog
from ..models import Character, Covenant, KnownSpell, Spell
from .general_spells import base_name
from .magic_combat import penetration_mastery
from .penetration import penetration_bonus, penetration_total

SOURCE = "Ars Magica Definitive Edition pp. 370-371; Errata p. 32"

AEGIS = "Aegis of the Hearth"


@dataclass(frozen=True)
class Cast:
    """A Ritual just cast: who cast it, at what Penetration, on which
    covenant, with whom and when."""

    caster: Character
    spell: Spell
    penetration: int
    covenant: Covenant | None
    participants: Sequence[str]
    year: int
    season: str


@dataclass(frozen=True)
class Done:
    """What a Ritual's effect did: a sentence for the Diary ("" for
    nothing), and the covenants it changed, whose Diaries have it too."""

    text: str = ""
    covenants: tuple[Covenant, ...] = ()


#: What a Ritual's effect does: changes what it acts on, and says so.
Effect = Callable[[Cast], Done]


def _raise_aegis(cast: Cast) -> Done:
    covenant = cast.covenant
    if covenant is None or cast.spell.level is None:
        return Done()
    covenant.aegis_of_the_hearth = cast.spell.level
    covenant.aegis_penetration = cast.penetration
    covenant.aegis_cast_year = cast.year
    covenant.aegis_cast_season = cast.season
    covenant.aegis_participant_ids = list(cast.participants)
    return Done(
        f"{covenant.name}'s Aegis of the Hearth is now level {cast.spell.level}, "
        f"Penetration {cast.penetration}, for a Year.",
        (covenant,),
    )


EFFECTS: dict[str, Effect] = {catalog.name_key(AEGIS): _raise_aegis}


def effect_of(spell: Spell) -> Effect | None:
    """What casting `spell` does, if the app keeps it (any version of a
    General spell does the same)."""
    return EFFECTS.get(catalog.name_key(base_name(spell.name)))


def is_aegis(spell: Spell | None) -> bool:
    """Whether `spell` is the Aegis of the Hearth, at any level."""
    return spell is not None and effect_of(spell) is _raise_aegis


def penetration(
    caster: Character, spell: Spell, total: int, known: KnownSpell | None
) -> int:
    """A cast Ritual's Penetration, never below 0: Casting Total - level +
    the caster's Penetration bonus (with Penetration Mastery) for one they
    know; Casting Total - level from a Casting Tablet (`known` None).
    Weak Magic halves either."""
    level = spell.level or 0
    bonus = (
        0
        if known is None
        else int(penetration_bonus(caster, mastery=penetration_mastery(known)).total)
    )
    return max(0, penetration_total(total, bonus, level, caster.virtues_flaws))


def apply(cast: Cast) -> Done:
    """Do what the Ritual does, and say so (nothing for a Ritual with no
    effect kept)."""
    effect = effect_of(cast.spell)
    return effect(cast) if effect is not None else Done()
