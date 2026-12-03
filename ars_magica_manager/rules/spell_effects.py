"""A spell's effects landing on whoever it penetrates or hits: damage,
a named wound, Fatigue (models.SpellEffect, ADR 0002).

Two steps, so the storyguide can confirm what lands first (the option
CONFIRM_SPELL_EFFECTS). `resolve` rolls the dice and says what each effect
would do, one resolver per kind in RESOLVERS; `apply` makes one Harm so on
a character's sheet or a typed combatant and says what actually changed,
which `undo` takes back when the roll is struck from the Chronicle.

Damage is a stress die + X against Soak + the Form Bonus + a stress die
(DE p. 394), the wound by the target's Size as any blow's; most Perdo
damage allows no Soak (DE p. 318). A named wound is inflicted outright
(The Wound that Weeps, DE p. 335).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TypedDict

from ..models import Character, Combatant, SpellEffect
from ..models.common import FATIGUE_LEVELS
from ..models.traits import DAMAGE, FATIGUE, WOUND
from . import derived, recovery

__all__ = ["DAMAGE", "FATIGUE", "WOUND"]

SOURCE = (
    "Ars Magica Definitive Edition, Spell Damage, p. 394; Perdo, p. 318; "
    "The Wound that Weeps, p. 335"
)

#: Rolls a stress die onto a base: (label, base, whose roll) -> the total.
Roll = Callable[[str, int, str], int]


@dataclass(frozen=True)
class Landing:
    """Where a spell's effects land: the spell (its name, whose damage
    roll it is, and Form), the target's name, Size and Soak, its Form
    Bonus against a Form, the dice, and the working's lines."""

    spell: str
    form: str
    target: str
    size: int
    soak: int
    form_bonus: Callable[[str], int]
    roll: Roll
    lines: list[str]


@dataclass(frozen=True)
class Harm:
    """What one effect would do to the target: a wound (a WOUND_LEVELS
    name) and/or Fatigue levels lost, and how it reads after the target's
    name ("takes a Light Wound")."""

    wound: str = ""
    fatigue: int = 0
    text: str = ""


class Applied(TypedDict):
    """What one Harm actually changed, for undoing it: the wound added
    ("" for none) and the Fatigue levels lost."""

    wound: str
    fatigue: int


def _a(word: str) -> str:
    return f"{'an' if word[:1].lower() in 'aeiou' else 'a'} {word}"


def _wound_harm(severity: str) -> Harm:
    text = "is killed" if severity == "dead" else f"takes {_a(severity.title())} Wound"
    return Harm(wound=severity, text=text)


def _damage(effect: SpellEffect, at: Landing) -> Harm | None:
    damage = at.roll("Damage", effect.amount, at.spell)
    if effect.no_soak:
        soak = 0
        at.lines.append("No Soak against it")
    else:
        form = effect.form or at.form
        bonus = at.form_bonus(form)
        if bonus:
            at.lines.append(f"{form} Form Bonus +{bonus}")
        soak = at.roll("Soak", at.soak + bonus, at.target)
    excess = damage - soak
    at.lines.append(f"Damage {damage} against Soak {soak}: {max(0, excess)} through")
    band = derived.wound_for(excess, at.size)
    return None if band is None else _wound_harm(band.lower())


def _wound(effect: SpellEffect, at: Landing) -> Harm | None:
    return _wound_harm(effect.wound)


def _fatigue(effect: SpellEffect, at: Landing) -> Harm | None:
    levels = effect.amount
    return Harm(
        fatigue=levels,
        text=f"loses {levels} Fatigue level{'s' if levels > 1 else ''}",
    )


#: One resolver per kind of effect (Strategy): the effect and where it
#: lands -> what it would do (None: nothing gets through).
RESOLVERS: dict[str, Callable[[SpellEffect, Landing], Harm | None]] = {
    DAMAGE: _damage,
    WOUND: _wound,
    FATIGUE: _fatigue,
}


def resolve(effects: list[SpellEffect], at: Landing) -> list[Harm]:
    """What the effects would do where they land, each rolled in turn."""
    found = (RESOLVERS[effect.kind](effect, at) for effect in effects)
    return [harm for harm in found if harm is not None]


def apply(harm: Harm, holder: Character | Combatant) -> Applied:
    """Make the harm so on the sheet or combatant: the wound added and
    the Fatigue levels lost, only as far as they go (a second
    Incapacitating wound or a level past Unconscious changes nothing)."""
    wound = ""
    if harm.wound:
        before = _wound_state(holder)
        recovery.add_wound(holder.wounds, harm.wound)
        wound = harm.wound if _wound_state(holder) != before else ""
    index = _fatigue_index(holder)
    after = min(len(FATIGUE_LEVELS) - 1, index + harm.fatigue)
    holder.fatigue_level = FATIGUE_LEVELS[after]
    return {"wound": wound, "fatigue": after - index}


def undo(applied: Applied, holder: Character | Combatant) -> None:
    """Take back what `apply` changed."""
    if applied["wound"]:
        recovery.heal_wound(holder.wounds, applied["wound"])
    if applied["fatigue"]:
        holder.fatigue_level = FATIGUE_LEVELS[
            max(0, _fatigue_index(holder) - applied["fatigue"])
        ]


def _wound_state(holder: Character | Combatant) -> tuple[int, int, int, bool, bool]:
    w = holder.wounds
    return (w.light, w.medium, w.heavy, w.incapacitated, w.dead)


def _fatigue_index(holder: Character | Combatant) -> int:
    level = holder.fatigue_level
    return FATIGUE_LEVELS.index(level) if level in FATIGUE_LEVELS else 0
