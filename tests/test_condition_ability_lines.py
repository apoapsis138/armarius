"""A Condition that changes an Ability is a line of its own in combat,
Twilight and certamen, as on a sheet roll (ADR 0002): the Ability's own line leaves it
out, and the total is the same."""

from __future__ import annotations

from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Condition,
    Modifier,
    Possession,
)
from ars_magica_manager.rules import certamen, combat, warping
from ars_magica_manager.rules.breakdown import Breakdown
from ars_magica_manager.rules.xp import ability_xp

SWORD = Possession(
    id="sword",
    kind="weapon",
    name="Long Sword",
    gear_id="weapon_long_sword",
    weapon_init=2,
    weapon_attack=4,
    weapon_defense=1,
    weapon_damage=6,
)


def _held(name: str, ability: str, amount: int) -> Condition:
    return Condition(
        name,
        modifiers=[Modifier("ability_score_effective", amount=amount, target=ability)],
    )


def _terms(found: Breakdown | None) -> list[tuple[str, float]]:
    assert found is not None
    return [(line.label, line.amount or 0) for line in found.lines]


def test_a_condition_on_the_combat_ability_is_a_line_of_its_own() -> None:
    """Single Weapon 5, a Condition -2 on it: Attack is Dexterity 1 +
    Single Weapon 5, the Condition -2, + Long Sword Atk 4 (DE p. 393)."""
    grog = Character(
        id="g",
        name="Grog",
        type="grog",
        characteristics=Characteristics(dexterity=1, quickness=1),
        abilities=[Ability("Single Weapon", xp=ability_xp(5))],
        inventory=[SWORD],
    )
    grog.conditions.append(_held("Shaken", "Single Weapon", -2))

    totals = combat.combat_totals(grog, SWORD)

    assert _terms(totals.attack) == [
        ("Dexterity", 1),
        ("Single Weapon", 5),
        ("Shaken", -2),
        ("Weapon Atk", 4),
    ]
    assert totals.attack is not None and totals.attack.total == 8
    assert ("Shaken", -2) in _terms(totals.defence)
    assert totals.defence.total == 1 + 5 - 2 + 1


def test_a_condition_on_concentration_or_enigmatic_wisdom_is_a_line_of_its_own() -> (
    None
):
    """Avoiding Twilight is Stamina + Concentration; comprehending it,
    Intelligence + Enigmatic Wisdom (DE pp. 228-230)."""
    magus = Character(
        id="m",
        name="Mira",
        type="magus",
        characteristics=Characteristics(stamina=2, intelligence=3),
        abilities=[
            Ability("Concentration", xp=ability_xp(3)),
            Ability("Enigmatic Wisdom", xp=ability_xp(4)),
        ],
    )
    magus.conditions += [
        _held("Focused", "Concentration", 1),
        _held("Muddled", "Enigmatic Wisdom", -2),
    ]

    assert _terms(warping.avoidance(magus)) == [
        ("Stamina", 2),
        ("Concentration", 3),
        ("Focused", 1),
    ]
    assert _terms(warping.comprehension(magus)) == [
        ("Intelligence", 3),
        ("Enigmatic Wisdom", 4),
        ("Muddled", -2),
    ]


def test_a_condition_on_finesse_is_a_term_of_its_own_in_certamen() -> None:
    """Certamen's Initiative Total is Quickness + Finesse (DE p. 231)."""
    magus = Character(
        id="m",
        name="Mira",
        type="magus",
        characteristics=Characteristics(quickness=1),
        abilities=[Ability("Finesse", xp=ability_xp(4))],
    )
    magus.conditions.append(_held("Shaken Nerves", "Finesse", -2))

    terms = certamen.initiative_terms(magus)

    assert terms[:3] == [("Quickness", 1), ("Finesse", 4), ("Shaken Nerves", -2)]
    assert sum(amount for _, amount in terms) == 3
