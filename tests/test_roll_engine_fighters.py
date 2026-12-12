"""Creatures and typed fighters roll on the roll engine as fighters of
their own: a written figure, the Wound and Fatigue Penalties, and the
Conditions they hold, with no Virtues; a creature's Magic Resistance is
its Might and the aura's modifier for its realm (DE pp. 411-412)."""

from __future__ import annotations

from typing import Literal

from ars_magica_manager.models import (
    Combatant,
    Condition,
    Creature,
    Fight,
    FightSide,
    Modifier,
    Saga,
)
from ars_magica_manager.models.common import AuraRealm
from ars_magica_manager.models.conflicts import Wounds
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules import roll_engine
from ars_magica_manager.rules.roll_engine import RollContext


def _clumsy() -> Condition:
    return Condition(
        "Clumsy",
        modifiers=[
            Modifier("combat_attack", amount=-3),
            Modifier("soak", amount=2),
        ],
    )


def _fight(
    *theirs: Combatant, aura: int = 0, realm: AuraRealm | Literal[""] = ""
) -> tuple[Saga, Fight]:
    brigand = Combatant(
        "Brigand",
        init=2,
        attack=9,
        defence=6,
        damage=5,
        soak=3,
        size=0,
        wounds=Wounds(light=1),
        fatigue_level="winded",
        conditions=[_clumsy()],
        id="brigand",
    )
    fight = Fight(
        "On the Rhine road",
        sides=[
            FightSide("Ours", combatants=[brigand]),
            FightSide("Theirs", combatants=list(theirs)),
        ],
        aura=aura,
        own_aura_realm=realm,
    )
    return Saga(id="s", name="S", fights=[fight]), fight


def _figure(
    saga: Saga,
    fight: Fight,
    who: str,
    label: str,
    written: int,
    *,
    takes_penalty: bool,
    applies_to: str,
) -> float:
    fighter = rules.units(saga, fight)[who].vanguard
    inputs = rules.FigureInputs(label, written, takes_penalty, applies_to)
    context = RollContext[Combatant](roller=fighter.combatant, saga=saga)
    return roll_engine.run(rules.FIGHTER_FIGURE, context, inputs).total


def test_a_typed_fighters_figures_are_the_engines_totals() -> None:
    saga, fight = _fight(Combatant("Wolf", id="wolf"))
    shown = rules.units(saga, fight)["brigand"].vanguard.figures()

    attack = _figure(
        saga,
        fight,
        "brigand",
        "Attack",
        9,
        takes_penalty=True,
        applies_to="combat_attack",
    )
    soak = _figure(
        saga, fight, "brigand", "Soak", 3, takes_penalty=False, applies_to="soak"
    )

    assert shown.attack == attack
    assert shown.soak == soak
    assert attack < 9 - 3  # the Wound and Fatigue Penalties count too


def test_a_typed_figure_lists_its_penalties_and_conditions() -> None:
    saga, fight = _fight(Combatant("Wolf", id="wolf"))
    fighter = rules.units(saga, fight)["brigand"].vanguard
    inputs = rules.FigureInputs("Attack", 9, True, "combat_attack")

    found = roll_engine.run(
        rules.FIGHTER_FIGURE,
        RollContext[Combatant](roller=fighter.combatant, saga=saga),
        inputs,
    )

    labels = [line.label for line in found.lines]
    assert labels[0] == "Attack"
    assert "Wound Penalty" in labels
    assert "Clumsy" in labels


def test_a_creatures_resistance_is_its_might_and_the_auras_modifier() -> None:
    # DE p. 412: Faerie Might 20 in a Divine aura of 2 resists at 12.
    saga, fight = _fight(
        Combatant("Fae", rules.CREATURE_FIGHTER, "fae", id="fae"),
        aura=2,
        realm="Divine",
    )
    saga.creatures = [Creature(id="fae", name="Fae", realm="Faerie", might=20)]
    fae = rules.units(saga, fight)["fae"].vanguard

    found = rules.creature_resistance(saga, fight, fae)

    assert found is not None
    assert found.total == 12 == rules.resistance_of(saga, fight, fae, "Ignem")
    assert [line.label for line in found.lines] == ["Might", "Divine aura"]


def test_a_realm_creature_at_might_0_takes_its_auras_modifier_as_its_powers_do() -> (
    None
):
    # A creature with a realm has Might (creatures.has_might), so the aura
    # raises its resistance as it raises its powers' Penetration.
    saga, fight = _fight(
        Combatant("Sprite", rules.CREATURE_FIGHTER, "sprite", id="sprite"),
        aura=5,
        realm="Faerie",
    )
    saga.creatures = [Creature(id="sprite", name="Sprite", realm="Faerie", might=0)]
    sprite = rules.units(saga, fight)["sprite"].vanguard

    assert rules.resistance_of(saga, fight, sprite, "Ignem") == 5


def test_a_creatures_resistance_never_falls_below_0() -> None:
    saga, fight = _fight(
        Combatant("Fae", rules.CREATURE_FIGHTER, "fae", id="fae"),
        aura=4,
        realm="Divine",
    )
    saga.creatures = [Creature(id="fae", name="Fae", realm="Faerie", might=5)]
    fae = rules.units(saga, fight)["fae"].vanguard

    assert rules.resistance_of(saga, fight, fae, "Ignem") == 0


def test_a_creatures_figures_are_the_engines_totals() -> None:
    wolf = Combatant(
        "Wolf",
        rules.CREATURE_FIGHTER,
        "wolf",
        init=3,
        attack=8,
        defence=5,
        soak=4,
        wounds=Wounds(medium=1),
        conditions=[_clumsy()],
        id="wolf",
    )
    saga, fight = _fight(wolf)
    saga.creatures = [Creature(id="wolf", name="Wolf", realm="Magic", might=10)]
    shown = rules.units(saga, fight)["wolf"].vanguard.figures()

    attack = _figure(
        saga, fight, "wolf", "Attack", 8, takes_penalty=True, applies_to="combat_attack"
    )
    soak = _figure(
        saga, fight, "wolf", "Soak", 4, takes_penalty=False, applies_to="soak"
    )

    assert (shown.attack, shown.soak) == (attack, soak)
    assert attack < 8 - 3  # the Wound Penalty counts too
