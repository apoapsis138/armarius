"""Body figures a fraction can reach, rounded as the Definitive Edition's
Introduction says where the rule itself doesn't: "if it does not, round
down" (DE p. 6), so -0.5 is -1, never 0."""

from __future__ import annotations

from ars_magica_manager.models import Character, Condition, Modifier
from ars_magica_manager.rules import aging, derived

from .cases import Case, table


def _in(*modifiers: Modifier) -> Character:
    character = Character(id="h", name="Held", type="companion")
    character.conditions = [Condition("Held", modifiers=list(modifiers))]
    return character


def test_a_mastered_rune_halves_a_medium_wound_down():
    # Hedge Magic RE p. 121 halves "all penalties to your casting rolls"
    # and names no rounding, so -3 / 2 = -1.5 rounds down (DE p. 6).
    caster = Character(id="r", name="Rune carver", type="companion")
    caster.wounds.medium = 1
    assert [line.amount for line in derived.body_lines(caster, halved=True)] == [-2]


def test_a_halved_light_wound_still_costs_one():
    hurt = _in(Modifier("wound_penalty", multiplier=0.5))
    hurt.wounds.light = 1
    assert derived.character_wound_penalty(hurt) == -1


LIVING = [
    Case("half a point worse is a whole point", "DE p. 6", -0.5, -1),
    Case("half a point better is none", "DE p. 6", 0.5, 0),
]


@table(LIVING)
def test_living_conditions_round_down(case: Case) -> None:
    held = _in(Modifier("living_conditions", amount=case.inputs))
    assert aging.living_conditions(held, 0) == case.expected


def test_a_fractional_aging_start_rounds_down():
    assert aging.start_age(_in(Modifier("aging_start", amount=40.5))) == 40


def test_a_fractional_aging_rate_rounds_down():
    assert aging.aging_rate(_in(Modifier("aging_rate", amount=2.5))) == 2
