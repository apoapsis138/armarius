"""Brawl specialties written the book's way, and shields only with a Single
Weapon. A specialty is "any one weapon or shield, which covers using that
weapon with any shield or none, and that shield with any weapon" (DE p.
171); a weapon and a shield add their modifiers (DE p. 393). The figures
are the grog templates' (DE pp. 31-32)."""

from ars_magica_manager import sheet_text
from ars_magica_manager.models import Ability, Character, Characteristics, Possession
from ars_magica_manager.rules import combat
from ars_magica_manager.rules.xp import ability_xp


def _item(
    gear_id: str,
    name: str,
    init: int,
    attack: int | None,
    defense: int,
    damage: int | None,
) -> Possession:
    return Possession(
        id=gear_id,
        kind="weapon",
        name=name,
        gear_id=gear_id,
        weapon_init=init,
        weapon_attack=attack,
        weapon_defense=defense,
        weapon_damage=damage,
    )


AXE = _item("weapon_axe", "Axe", 1, 4, 0, 6)
HEATER = _item("weapon_heater_shield", "Heater Shield", 0, 0, 3, 0)
KICK = _item("weapon_kick", "Kick", -1, 0, -1, 3)
FIST = _item("weapon_fist", "Fist", 0, 0, 0, 0)
DODGE = _item("weapon_dodge", "Dodge", 0, None, 0, None)
POLE_AXE = _item("weapon_pole_axe", "Pole Axe", 0, 4, 0, 9)


def _grog(
    *abilities: Ability, inventory: tuple[Possession, ...] = (AXE, HEATER)
) -> Character:
    """Dex +2, Qik +2, Str 0, the Veteran's and the Soldier's."""
    return Character(
        id="g",
        name="Grog",
        type="grog",
        characteristics=Characteristics(quickness=2, dexterity=2),
        abilities=list(abilities),
        inventory=list(inventory),
    )


def _brawl(specialty: str, score: int = 3) -> Ability:
    return Ability("Brawl", xp=ability_xp(score), specialty=specialty)


def _veteran() -> Character:
    return _grog(
        Ability("Single Weapon", xp=ability_xp(8), specialty="heater shield"),
        _brawl("kicking"),
    )


def _dfn(character: Character, weapon: Possession) -> int:
    return int(combat.combat_totals(character, weapon).defence.total)


def test_the_books_brawl_wordings_count():
    # Qik 2 + Brawl 3 + the weapon's Dfn + 1.
    assert _dfn(_grog(_brawl("dodging")), DODGE) == 2 + 3 + 0 + 1
    assert _dfn(_grog(_brawl("kicking")), KICK) == 2 + 3 - 1 + 1
    assert _dfn(_grog(_brawl("punching")), FIST) == 2 + 3 + 0 + 1
    assert _dfn(_grog(_brawl("punch")), FIST) == 2 + 3 + 0 + 1
    # The old wordings still count.
    assert _dfn(_grog(_brawl("dodge")), DODGE) == 2 + 3 + 0 + 1
    assert _dfn(_grog(_brawl("kick")), KICK) == 2 + 3 - 1 + 1


def test_a_specialty_naming_another_brawl_weapon_doesnt_count():
    # The Specialist: Brawl 5 (dodging), Fist Dfn +7 (DE p. 32).
    assert _dfn(_grog(_brawl("dodging", 5)), FIST) == 7
    assert _dfn(_grog(_brawl("kicking")), FIST) == 2 + 3


def test_brawl_rows_carry_no_shield():
    # The Standard Soldier carries a heater shield: Fist Dfn +7 with
    # Brawl 4 (punching) (DE p. 32).
    soldier = _grog(_brawl("punching", 4))
    totals = combat.combat_totals(soldier, FIST)
    assert totals.shield is None and int(totals.defence.total) == 7
    assert combat.combat_totals(soldier, KICK).shield is None
    assert combat.combat_totals(soldier, DODGE).shield is None
    assert "with Heater Shield" not in sheet_text.combat_text(soldier, FIST)


def test_defence_against_missiles_still_counts_the_carried_shield():
    soldier = _grog(_brawl("punching", 4))
    missiles = combat.combat_totals(soldier, FIST).missile_defence
    assert missiles is not None and int(missiles.total) == 2 + 4 + 1 + 3


def test_only_a_single_weapon_is_fought_with_the_shield():
    fighter = _grog(Ability("Great Weapon", xp=ability_xp(4)))
    assert combat.combat_totals(fighter, POLE_AXE).shield is None
    for gear_id in ("weapon_long_bow", "weapon_throwing_knife", "weapon_crossbow"):
        missile = _item(gear_id, gear_id, 0, 3, 0, 5)
        assert combat.combat_totals(fighter, missile).shield is None, gear_id


def test_a_weapon_typed_in_by_hand_keeps_the_shield():
    # Its Combat Ability isn't known, so the app doesn't take the shield away.
    heirloom = Possession(
        id="h", kind="weapon", name="Grandfather's Sword", weapon_attack=3
    )
    assert combat.combat_totals(_grog(), heirloom).shield is HEATER


def test_a_beasts_dodge_takes_the_book_wording():
    dodge = _item("natural_dodge", "Dodge", 0, None, 0, None)
    assert _dfn(_grog(_brawl("dodging")), dodge) == 2 + 3 + 0 + 1


def test_the_sheet_counts_a_brawl_specialty():
    text = sheet_text.combat_text(_grog(_brawl("dodging")), DODGE)
    assert "Counted: Brawl specialty +1 Dfn" in text


def test_the_shield_the_specialty_names_is_the_one_fought_with():
    # Single Weapon (round shield): the Round Shield's +2 and the
    # specialty's +1 beat the Heater Shield's +3 alone.
    round_shield = _item("weapon_round_shield", "Round Shield", 0, 0, 2, 0)
    fighter = _grog(
        Ability("Single Weapon", xp=ability_xp(5), specialty="round shield"),
        inventory=(AXE, HEATER, round_shield),
    )
    totals = combat.combat_totals(fighter, AXE)
    assert totals.shield is round_shield
    assert totals.attack is not None and int(totals.attack.total) == 2 + 5 + 4 + 1
    assert int(totals.defence.total) == 2 + 5 + 0 + 2 + 1


def test_the_grizzled_veterans_axe_and_heater_shield():
    # Single Weapon 8 (heater shield): Attack +15, Defence +14; Kick Dfn
    # +5 with Brawl 3 (kicking), no shield (DE p. 31).
    veteran = _veteran()
    totals = combat.combat_totals(veteran, AXE)
    assert totals.shield is HEATER
    assert totals.attack is not None and int(totals.attack.total) == 15
    assert int(totals.defence.total) == 14
    assert _dfn(veteran, KICK) == 5
    text = sheet_text.combat_text(veteran, AXE)
    assert "Attack +15   Defence +14" in text


def test_the_shield_specialty_counts_against_missiles():
    totals = combat.combat_totals(_veteran(), AXE)
    assert totals.missile_defence is not None
    # Qik 2 + Single Weapon 8 + the shield's 3 + the specialty.
    assert int(totals.missile_defence.total) == 2 + 8 + 3 + 1


def test_a_specialty_never_adds_twice():
    # The heater shield fought alone: the specialty names it once.
    assert _dfn(_veteran(), HEATER) == 2 + 8 + 3 + 1
    axe_man = _grog(Ability("Single Weapon", xp=ability_xp(8), specialty="axe"))
    assert _dfn(axe_man, AXE) == 2 + 8 + 0 + 3 + 1


def test_a_shield_specialty_doesnt_reach_a_shield_left_at_home():
    home = _item("weapon_heater_shield", "Heater Shield", 0, 0, 3, 0)
    home.carried = False
    veteran = _grog(
        Ability("Single Weapon", xp=ability_xp(8), specialty="heater shield"),
        inventory=(AXE, home),
    )
    assert _dfn(veteran, AXE) == 2 + 8 + 0
