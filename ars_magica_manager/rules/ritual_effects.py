"""What a Ritual does once it is cast, for the Rituals whose effect the app
keeps: so far the Aegis of the Hearth, which raises a covenant's Aegis.

- **The Aegis of the Hearth** (DE pp. 370-371, ReVi General Ritual, Year
  duration): the covenant's Aegis is the spell's level, its Penetration the
  Casting Total less the level plus the caster's Penetration (a tablet's
  roll has no Penetration: DE p. 263), and those who take part in the
  casting are its natives. A new casting replaces the last, at a higher
  level or not (errata p. 32), so the date it was cast and its natives
  are kept with it, and those invited into the last are invited no more
  (DE p. 371).

Pattern: a Strategy reduced to a dict, EFFECTS, from a spell's name to the
function that applies it. A later Ritual's effect is one more entry, and a
Ritual with none is simply not in it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from .. import catalog
from ..models import AegisInvitation, Character, Covenant, KnownSpell, Season, Spell
from .general_spells import base_name
from .magic_combat import penetration_mastery
from .penetration import penetration_bonus, penetration_total
from .spell_levels import RITUAL_MINIMUM

SOURCE = "Ars Magica Definitive Edition pp. 311, 370-371; Errata p. 32"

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
    season: Season


@dataclass(frozen=True)
class Done:
    """What a Ritual's effect did: a sentence for the Diary ("" for
    nothing), and the covenants it changed, whose Diaries have it too."""

    text: str = ""
    covenants: tuple[Covenant, ...] = ()


#: What a Ritual's effect does: changes what it acts on, and says so.
Effect = Callable[[Cast], Done]


@dataclass(frozen=True)
class Aegis:
    """An Aegis of the Hearth as a covenant holds it: its level, its
    Penetration, when it was cast and its natives."""

    level: int
    penetration: int
    year: int | None
    season: Season | Literal[""]
    participants: tuple[str, ...]
    #: Those invited since, with who gave each a token: none for a new
    #: casting. Not compared, so an Aegis put back (ritual_posts.restore)
    #: matches the one raised whoever was invited into it since.
    invited: tuple[AegisInvitation, ...] = field(default=(), compare=False)


def aegis_of(covenant: Covenant) -> Aegis:
    """The Aegis `covenant` holds now (level 0: none)."""
    return Aegis(
        covenant.aegis_of_the_hearth,
        covenant.aegis_penetration,
        covenant.aegis_cast_year,
        covenant.aegis_cast_season,
        tuple(covenant.aegis_participant_ids),
        tuple(replace(i) for i in covenant.aegis_invited),
    )


def set_aegis(covenant: Covenant, aegis: Aegis) -> None:
    """Give `covenant` the Aegis `aegis`, in place of the one it held."""
    covenant.aegis_of_the_hearth = aegis.level
    covenant.aegis_penetration = aegis.penetration
    covenant.aegis_cast_year = aegis.year
    covenant.aegis_cast_season = aegis.season
    covenant.aegis_participant_ids = list(aegis.participants)
    covenant.aegis_invited = [replace(i) for i in aegis.invited]


def raised(covenant: Covenant, aegis: Aegis) -> Done:
    """Raise `covenant`'s Aegis to `aegis`, and say so."""
    set_aegis(covenant, aegis)
    return Done(
        f"{covenant.name}'s Aegis of the Hearth is now level {aegis.level}, "
        f"Penetration {aegis.penetration}, for a Year.",
        (covenant,),
    )


def aegis_from(cast: Cast) -> Aegis | None:
    """The Aegis `cast` would raise; None for a spell with no level."""
    if cast.spell.level is None:
        return None
    return Aegis(
        cast.spell.level,
        cast.penetration,
        cast.year,
        cast.season,
        tuple(cast.participants),
    )


def aegis_level_problem(level: int) -> str:
    """Why an Aegis of the Hearth can't be at `level`; "" for none (0) or a
    Ritual's least, level 20 (DE p. 311)."""
    if level == 0 or level >= RITUAL_MINIMUM:
        return ""
    return (
        f"An Aegis of the Hearth is a Ritual, so at least level {RITUAL_MINIMUM} "
        "(DE p. 311)."
    )


def _raise_aegis(cast: Cast) -> Done:
    aegis = aegis_from(cast)
    if cast.covenant is None or aegis is None:
        return Done()
    return raised(cast.covenant, aegis)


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
    return max(0, penetration_total(total, bonus, level, caster))


def apply(cast: Cast) -> Done:
    """Do what the Ritual does, and say so (nothing for a Ritual with no
    effect kept)."""
    effect = effect_of(cast.spell)
    return effect(cast) if effect is not None else Done()
