"""The lance's rows: the main row is the lance on foot, wielded as a Long
Spear, and says so; with Ride the Mounted line gives all four figures, as a
Single Weapon with the shield (DE pp. 400-401; Errata p. 65)."""

from typing import Any

from ars_magica_manager import cast_sheet, markdown_sheet, print_layout, sheet_text
from ars_magica_manager.models import (
    Ability,
    Casting,
    Character,
    Characteristics,
    Possession,
    Saga,
    Session,
)
from ars_magica_manager.rules import combat
from ars_magica_manager.rules.xp import ability_xp


def _weapon(gear_id: str, name: str, **kw: Any) -> Possession:
    return Possession(id=gear_id, kind="weapon", name=name, gear_id=gear_id, **kw)


LANCE = _weapon(
    "weapon_lance", "Lance", weapon_init=2, weapon_attack=4, weapon_damage=5
)
HEATER = _weapon("weapon_heater_shield", "Heater Shield", weapon_defense=3)


def _knight(*, ride: int = 0) -> Character:
    abilities = [
        Ability("Single Weapon", xp=ability_xp(5)),
        Ability("Great Weapon", xp=ability_xp(2)),
    ]
    if ride:
        abilities.append(Ability("Ride", xp=ability_xp(ride)))
    return Character(
        id="k",
        name="Knight",
        type="companion",
        characteristics=Characteristics(quickness=1, dexterity=2, strength=3),
        abilities=abilities,
        inventory=[LANCE, HEATER],
    )


def test_the_lance_row_says_it_is_on_foot_as_a_long_spear() -> None:
    assert combat.row_label(LANCE) == "Lance (on foot, as Long Spear)"
    text = sheet_text.combat_text(_knight(), LANCE)
    assert "Lance (on foot, as Long Spear): Initiative" in text


def test_other_weapons_keep_their_names() -> None:
    sword = _weapon("weapon_short_sword", "Short Sword", weapon_attack=3)
    assert combat.row_label(sword) == "Short Sword"


def test_the_printed_lance_row_is_labelled() -> None:
    blocks = print_layout.combat_blocks(_knight())
    [weapons] = [b for b in blocks if isinstance(b, print_layout.Weapons)]
    names = [row.name for row in weapons.rows if row.name]
    assert "Lance (on foot, as Long Spear)" in names
    assert "Heater Shield" in names


def test_the_markdown_lance_row_is_labelled() -> None:
    doc = print_layout.Document("Knight", "", print_layout.combat_blocks(_knight()))
    assert "Lance (on foot, as Long Spear)" in markdown_sheet.render(doc)


def test_the_cast_at_a_glance_labels_the_lance() -> None:
    saga = Saga(id="s", name="Saga")
    saga.characters = [_knight()]
    saga.sessions = [Session("n", castings=[Casting("ana", "k")])]
    [row] = cast_sheet.rows(saga, cast_sheet.session_cast(saga))
    assert row.weapon == "Lance (on foot, as Long Spear)"


def test_the_mounted_shield_s_strength_is_checked() -> None:
    # On foot the lance takes no shield, so only the Mounted line's shield
    # can be too heavy (DE p. 400).
    weak = _knight(ride=3)
    weak.characteristics.strength = -3
    text = sheet_text.combat_text(weak, LANCE)
    assert "Heater Shield needs Strength" in text


def test_the_mounted_line_gives_all_four_figures() -> None:
    # Mounted, a Single Weapon with the heater shield: Init Qik 1 + 2,
    # Atk Dex 2 + 5 + 4 + Ride 3, Dfn Qik 1 + 5 + 3 + Ride 3, Dam Str 3 + 5.
    riding = combat.mounted(_knight(ride=3), LANCE)
    assert riding is not None and riding.shield is not None
    assert riding.shield.name == "Heater Shield"
    assert riding == combat.Mounted(
        ride=3, initiative=3, attack=14, defence=12, damage=8, charge=19
    )
    text = sheet_text.combat_text(_knight(ride=3), LANCE)
    assert (
        "Mounted (Ride +3, with Heater Shield): Initiative +3   Attack +14   "
        "Defence +12   Damage +8; charging, Attack +19" in text
    )
