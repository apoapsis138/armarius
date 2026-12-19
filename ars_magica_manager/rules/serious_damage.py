"""Art & Academe's Optional Rule, Lasting Consequences of Serious Damage
(Chapter Four: Medicine, Injury, p. 43), under its own saga option, which
starts off.

When an Incapacitating crushing wound is dealt, the character makes a
Stamina roll against 6 at once, with the Wound and Fatigue Penalties (DE
pp. 403-404); a failure leaves a lasting complication, a Minor Flaw
fitting where the wound struck, as Surgical Intervention lists them (p.
62: the head Disfigured, Missing Eye or Missing Ear; the torso Disfigured
or Fragile Constitution; a limb Disfigured, Lame, Missing Hand or Palsied
Hands). The storyguide picks the Flaw; the app says which fit and writes
it in the Diary. The rule sits under Crushing Damage, so only a wound
handed over as crushing calls for the roll (due): not one a path can't
tell (a Fight's blow, a spell), and not one that only worsens to
Incapacitating later, which is not "dealt".

The Definitive Edition has no such rule (its wounds heal or kill, DE pp.
404-405); this adds to it and changes nothing there.
"""

from __future__ import annotations

import random

from ..models import Character, Saga
from . import body, chirurgy, derived, dice, options, roll_engine
from .breakdown import Line
from .roll_engine import RollContext

SOURCE = "Art & Academe, Optional Rule: Lasting Consequences of Serious Damage, p. 43"
EASE = 6
INCAPACITATING = "incapacitating"


def _stamina(context: RollContext, _inputs: None) -> list[Line]:
    return [
        Line("Stamina", context.roller.characteristics.stamina, source=SOURCE),
        *derived.body_lines(context.roller),
    ]


LASTING = roll_engine.RollKind[None]("Lasting damage", sources=(_stamina,))


def applies(saga: Saga | None) -> bool:
    return options.is_on(saga, options.ART_ACADEME_LASTING_DAMAGE)


def due(saga: Saga | None, dealt: body.Dealt) -> bool:
    """Whether the wound `dealt` hands over calls for the roll: an
    Incapacitating crushing one, with the option on."""
    return dealt.size == INCAPACITATING and dealt.crushing is True and applies(saga)


def flaws(location: str) -> tuple[str, ...]:
    """The Minor Flaws fitting a wound to `location` (A&A p. 62)."""
    return chirurgy.LOCATIONS.get(location, chirurgy.LOCATIONS["torso"])[1]


def roll(
    saga: Saga | None, character: Character, location: str, rng: random.Random
) -> list[str]:
    """The Stamina roll for an Incapacitating wound just dealt: the lines
    saying how it went ([] when the rule is off). A botch fails."""
    if not applies(saga):
        return []
    die = dice.stress_die(rng, saga=saga)
    base = roll_engine.run(LASTING, RollContext(roller=character), None)
    total = dice.rolled_total(int(base.total), die.value, die.botched)
    said = f"Stamina roll for lasting damage: {total} against {EASE}"
    if not die.botched and total >= EASE:
        return [f"{said}, no lasting complication."]
    where = location if location in chirurgy.LOCATIONS else "torso"
    *rest, last = flaws(where)
    choices = f"{', '.join(rest)} or {last}" if rest else last
    return [
        f"{said}{', botched' if die.botched else ''}: a lasting complication, "
        f"a Minor Flaw fitting the {where} ({choices}; A&A p. 43)."
    ]
