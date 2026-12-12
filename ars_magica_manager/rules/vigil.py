"""Wizard's Vigil: magi casting a Ritual together (DE pp. 225, 369-370).

- **The members** (DE p. 370). One magus for every five levels of the
  Ritual, plus one, at most (`most_members`); the magus who rolls for the
  Ritual is always one of them.
- **The Vigils** (DE p. 370). Members cast Wizard's Vigil first, a
  Formulaic spell (a General one, at the level they know it): Casting
  Score + a die against its level, cast up to 10 short for a Fatigue level.
  A simple die when calm, else a stress die; a mastered Vigil always takes
  a stress die, with no botch dice when calm (DE p. 225).
  Each Vigil cast counts at its level - 10, and Mercurian Magic adds its
  Mastery in the Vigil and in the Ritual (DE p. 98). The Ritual is rolled
  only if they reach twice its level.
- **The Ritual** (DE p. 370). Rolled against its level divided by the
  members, rounded up (`target`), with a botch die more for each member
  (rituals.botch_dice); a botch gives every member a Warping Point for each
  zero (DE p. 390). From a Casting Tablet, the leader botches if any Vigil
  does (DE p. 263). Penetration stays against the full level.
- **Vis** (DE p. 98). The roller pays; Mercurian Magic halves it only if
  every member has it.

Pattern: plain functions over a small value (`VigilRoll`), beside
rules.rituals; the form passes what they work out (the members, the
target) into rituals.cast, so the Ritual's own roll needs no Vigil of its
own (a Decorator reduced to an argument).
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass

from .. import catalog
from ..models import Character, KnownSpell, Saga, Spell
from . import (
    casting,
    dice,
    general_spells,
    lab_virtues,
    magic_combat,
    magical_focus,
    realms,
    rituals,
)
from .casting_virtues import MERCURIAN
from .fight import whose
from .roll_engine import RollContext

SOURCE = (
    "Ars Magica Definitive Edition pp. 98 (Mercurian Magic), 263 (Casting "
    "Tablets), 225 (Spell Mastery), 369-370 (Wizard's Communion, Wizard's Vigil), 390 (botches); "
    "Errata pp. 22, 36, 45"
)

VIGIL = "Wizard's Vigil"
#: How much less each Vigil counts than its own level (two magnitudes).
REDUCTION = 10


def vigil_known(saga: Saga, magus: Character) -> tuple[KnownSpell, Spell] | None:
    """The Wizard's Vigil the magus knows (None for none): the highest set
    to a level, else one with none."""
    found = []
    for known in magus.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        if spell is not None and general_spells.base_name(spell.name) == VIGIL:
            found.append((known, spell))
    return max(found, key=lambda pair: pair[1].level or -1, default=None)


def needed(level: int) -> int:
    """What the Vigils cast must add up to for a Ritual of `level`: twice
    its level."""
    return 2 * level


def most_members(level: int) -> int:
    """The most magi a Vigil for a Ritual of `level` takes: one, and one
    more for every five levels."""
    return 1 + level // 5


def target(level: int, members: int) -> int:
    """What the roller's Ritual total must reach: its level shared by the
    members, rounded up."""
    return -(-level // max(members, 1))


@dataclass(frozen=True)
class VigilRoll:
    """One member's Wizard's Vigil: who, the spell and its level, the
    Casting Score, the die, the total and the Fatigue levels it cost."""

    magus: Character
    known: KnownSpell
    spell: Spell
    score: int
    die: dice.DieResult
    total: int
    fatigue: int

    @property
    def level(self) -> int:
        return self.spell.level or 0

    @property
    def botched(self) -> bool:
        return self.die.botched

    @property
    def cast(self) -> bool:
        return (
            not self.botched and casting.formulaic_outcome(self.total, self.level).cast
        )


def roll(
    saga: Saga | None,
    magus: Character,
    known: KnownSpell,
    spell: Spell,
    *,
    rng: random.Random,
    calm: bool,
    aura: int = 0,
    aura_realm: str = realms.HERMETIC,
    aura_kind: str = "",
    in_focus: bool = False,
) -> VigilRoll:
    """Cast the magus's Wizard's Vigil in the aura (of the kind `aura_kind`:
    an aligned Magic aura counts again, RoP: Magic p. 16): a simple die when
    the Ritual is cast calmly, a stress die with its botch dice when not; a
    mastered Vigil always takes a stress die, with no botch dice when calm
    (DE p. 225). A botch costs no Fatigue and casts nothing, as for any
    Formulaic spell. `in_focus` is its caster's "Vigil within caster's Focus"
    tick, read for a Vigil whose Focus answer depends on the target (DE p. 94)."""
    breakdown = casting.spell_casting_score_in(
        RollContext(
            roller=magus,
            saga=saga,
            aura=aura,
            aura_realm=aura_realm,
            aura_kind=aura_kind,
        ),
        spell,
        mastery=known.mastery_score,
        focus=magical_focus.counts(known, in_focus),
    )
    dice.rolling(rng, whose(magus.name, VIGIL))
    die = casting.casting_die(
        rng,
        simple=casting.takes_simple_die(calm=calm, mastery=known.mastery_score),
        botches=casting.botch_dice(
            saga=saga,
            magus=magus,
            aura=aura,
            aura_realm=aura_realm,
            mastery=known.mastery_score,
            virtues_flaws=magus.virtues_flaws,
            calm=calm,
        ),
        saga=saga,
    )
    level = spell.level or 0
    if die.botched:
        return VigilRoll(magus, known, spell, int(breakdown.total), die, 0, 0)
    total = casting.casting_total(breakdown, die.value)
    outcome = casting.formulaic_outcome(total, level)
    fatigue = casting.fatigue_levels(outcome.fatigue, magus.virtues_flaws, "formulaic")
    return VigilRoll(magus, known, spell, int(breakdown.total), die, total, fatigue)


def mercurian_bonus(magus: Character, vigil: KnownSpell, ritual: Spell) -> int:
    """What Mercurian Magic adds to the magus's Vigil: their Mastery in it
    and in the Ritual (DE p. 98); nothing without the Virtue."""
    if not lab_virtues.has(magus, MERCURIAN):
        return 0
    in_ritual = magic_combat.known_spell(magus, ritual.id)
    return vigil.mastery_score + (in_ritual.mastery_score if in_ritual else 0)


def _worth(magus: Character, known: KnownSpell, spell: Spell, ritual: Spell) -> int:
    return max(0, (spell.level or 0) - REDUCTION) + mercurian_bonus(
        magus, known, ritual
    )


def effective_level(rolls: Sequence[VigilRoll], ritual: Spell) -> int:
    """What the Vigils cast add up to, to set against twice the Ritual's
    level."""
    return sum(_worth(r.magus, r.known, r.spell, ritual) for r in rolls if r.cast)


def most_effective_level(saga: Saga, magi: Sequence[Character], ritual: Spell) -> int:
    """What the magi's Vigils would add up to if every one were cast."""
    total = 0
    for magus in magi:
        found = vigil_known(saga, magus)
        if found is not None:
            total += _worth(magus, found[0], found[1], ritual)
    return total


def all_mercurian(members: Sequence[Character]) -> bool:
    """Whether every member has Mercurian Magic, which alone lets it halve
    the vis (DE p. 98)."""
    return all(lab_virtues.has(m, MERCURIAN) for m in members)


def warp_members(members: Sequence[Character], zeros: int) -> list[str]:
    """A botched Ritual's Warping: a point for each zero on every member
    (DE p. 390), with what each took ([] for none)."""
    said = []
    for member in members:
        text = rituals.take_warping(member, zeros)
        if text:
            said.append(f"{member.name}: {text}")
    return said
