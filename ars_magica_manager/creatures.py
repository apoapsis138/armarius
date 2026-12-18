"""The Bestiary: the saga's creatures, each a stat block (models.Creature)
found at a place and linked to the records round it.

What is worked out rather than typed: a power's Penetration (Might less
five per Might Point it costs, plus any Penetration bonus, as the core
rules give it), the wound ranges for the creature's Size, and the
creatures found at a place.

Pattern: Composite of trait value objects. A creature is assembled from
the same small parts a Character and a Familiar use, rather than being a
kind of Character; the rules here are plain functions."""

from __future__ import annotations

from dataclasses import dataclass

from . import book_content, record_links, storage, viewing
from .models import BodyVis, Creature, CreaturePower, Saga
from .rules import derived, realms, roll_engine, scores
from .rules.breakdown import Breakdown, Line

#: What the Bestiary calls a creature with no realm.
MUNDANE = "Mundane"


def add(saga: Saga, name: str) -> Creature:
    """A new creature called `name`, added to the Bestiary."""
    creature = Creature(
        id=storage.generate_unique_id(name, [c.id for c in saga.creatures]),
        name=name,
    )
    saga.creatures.append(creature)
    return creature


def listed(saga: Saga) -> list[Creature]:
    """The Bestiary in order, by name: the creatures whoever is looking
    may read (viewing.shown), less those of a book with its Bestiary
    switched off (book_content)."""
    return sorted(
        (
            c
            for c in viewing.shown(saga.creatures)
            if book_content.creature_offered(saga, c.source)
        ),
        key=lambda c: c.name.casefold(),
    )


def vis_text(vis: BodyVis) -> str:
    """ "2 pawns of Animal, in its head"."""
    pawns = "1 pawn" if vis.pawns == 1 else f"{vis.pawns} pawns"
    where = f", {vis.where}" if vis.where else ""
    return f"{pawns} of {vis.art or 'vis'}{where}"


def has_might(creature: Creature) -> bool:
    """Whether the creature belongs to a realm and so has a Might Score."""
    return bool(creature.realm)


def might_text(creature: Creature) -> str:
    """ "Magic Might 8 (Animal)", or "Mundane" for a beast with no realm."""
    if not has_might(creature):
        return MUNDANE
    form = f" ({creature.might_form})" if creature.might_form else ""
    return f"{creature.realm} Might {creature.might}{form}"


def penetration_ability(creature: Creature, power: CreaturePower) -> int:
    """What the creature's Penetration Ability adds to the power, worked
    out as for a magus: its score and any Puissant bonus, plus 1 when its
    specialty is the power or the power's Form. Without the Ability it
    adds only Puissant, as anyone may use it at 0 (DE p. 157)."""
    return max(
        scores.effective_ability(creature, "Penetration", power.name),
        scores.effective_ability(creature, "Penetration", power.form),
    )


@dataclass(frozen=True)
class PenetrationInputs:
    power: CreaturePower
    aura: int = 0
    aura_realm: str = ""


def _might_terms(creature: Creature, inputs: PenetrationInputs) -> list[Line]:
    return [
        Line("Might", creature.might),
        Line("Might Point cost", -5 * inputs.power.might_cost),
    ]


def _ability_terms(creature: Creature, inputs: PenetrationInputs) -> list[Line]:
    lines = [Line("Penetration", penetration_ability(creature, inputs.power))]
    if inputs.power.penetration_bonus:
        lines.append(Line("Penetration bonus", inputs.power.penetration_bonus))
    return lines


def _aura_terms(creature: Creature, inputs: PenetrationInputs) -> list[Line]:
    """The aura's modifier for the creature's realm where the power is
    used (no roll is made, so it applies directly; DE p. 412)."""
    if not (inputs.aura and inputs.aura_realm and has_might(creature)):
        return []
    modifier = realms.aura_modifier(creature.realm, inputs.aura_realm, inputs.aura)
    return [Line("aura", modifier)] if modifier else []


PENETRATION = roll_engine.RollKind[PenetrationInputs, Creature](
    "Penetration", sources=(_might_terms, _ability_terms, _aura_terms)
)


def penetration_breakdown(
    creature: Creature, power: CreaturePower, *, aura: int = 0, aura_realm: str = ""
) -> Breakdown:
    return roll_engine.run(
        PENETRATION, creature, PenetrationInputs(power, aura, aura_realm)
    )


def penetration(
    creature: Creature, power: CreaturePower, *, aura: int = 0, aura_realm: str = ""
) -> int:
    """The power's Penetration: the creature's Might Score less five times
    the power's Might Point cost, plus its Penetration Ability and any
    other bonus the power has, and the aura's modifier for its realm where
    it is used (no roll is made, so it applies directly; DE p. 412). It
    may be zero or less, when the power affects only what has no Magic
    Resistance. The Bestiary shows it without an aura."""
    found = penetration_breakdown(creature, power, aura=aura, aura_realm=aura_realm)
    return int(found.total)


def wound_ranges(creature: Creature) -> list[tuple[str, int, int | None]]:
    """The creature's Damage Table, by its Size."""
    return derived.wound_ranges(creature.size)


def delete(saga: Saga, creature: Creature) -> list[record_links.Change]:
    """Remove the creature; what names it forgets it (record_links)."""
    saga.creatures.remove(creature)
    return record_links.forget(saga, record_links.CREATURES, creature)


def icon_concept(creature: Creature) -> str:
    """The artwork concept a creature's picture shows: its realm's, or a
    beast's (the familiar's) for a mundane one."""
    return creature.realm.lower() if creature.realm else "familiar"
