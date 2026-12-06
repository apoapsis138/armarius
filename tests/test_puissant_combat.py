"""Combat, travel, battle and Hermetic project rolls use an Ability's value
in use, so Puissant adds its 2 (DE p. 105), and an Ability anyone may try
counts at 0 plus the bonus with no score (DE p. 157)."""

from __future__ import annotations

import random
from collections.abc import Callable

import pytest

from ars_magica_manager import battle_muster, combat_options_form, sheet_text
from ars_magica_manager import hermetic_projects as hpc
from ars_magica_manager.commands import Form
from ars_magica_manager.form_spec import DialogField
from ars_magica_manager.forms import tunnel as tunnel_forms
from ars_magica_manager.models import (
    Ability,
    Character,
    Combatant,
    Covenant,
    Fight,
    FightSide,
    HermeticProject,
    KnownSpell,
    Possession,
    Saga,
    Siege,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import fight as fight_rules
from ars_magica_manager.rules import hermetic_projects as hp
from ars_magica_manager.rules import siege, tournament, travel, turbulence
from ars_magica_manager.rules.xp import ability_xp


def _character(ability: str, level: int | None, *, puissant: bool) -> Character:
    """Clara with `ability` at `level` (none held for None), and Puissant in
    it when asked."""
    clara = Character(id="c", name="Clara", type="companion")
    if level is not None:
        clara.abilities = [Ability(ability, xp=ability_xp(level))]
    if puissant:
        clara.virtues_flaws = [
            VirtueFlawInstance("vf_puissant_ability", {"ability": ability})
        ]
    return clara


class Six(random.Random):
    def randrange(self, *_a, **_k):  # type: ignore[override]
        return 6


def _ally(c: Character) -> int:
    saga = Saga(id="s", name="S", characters=[c])
    return battle_muster.ally_total(saga, {"commander": c.id})[0]


def _expert(c: Character) -> int:
    saga = Saga(id="s", name="S", characters=[c])
    found = Siege("Burg")
    found.experts = {"gunner": c.id}
    return siege.expert(saga, found, "gunner").total


def _tower_saga(c: Character) -> tuple[Saga, HermeticProject]:
    project = HermeticProject(id="t", name="Tower", mason_id=c.id)
    covenant = Covenant(id="dam", saga_id="s", name="Dam", hermetic_projects=[project])
    return Saga(id="s", name="S", characters=[c], covenants=[covenant]), project


def _mason(c: Character) -> int:
    saga, project = _tower_saga(c)
    found = hp.mason_of(saga, project, "dam")
    assert found is not None
    return found.workshop_total


def _stress(c: Character) -> int:
    saga, project = _tower_saga(c)
    return hp.stress_check(saga, project).total


def _concentration_line(c: Character) -> str:
    """The line a magus amid a battle rolls Concentration on, a 6 rolled."""
    me = Combatant("Clara", "character", c.id)
    fight = Fight("Melee", sides=[FightSide("Us", combatants=[me]), FightSide("Them")])
    saga = Saga(id="s", name="S", characters=[c], fights=[fight])
    unit = fight_rules.units(saga, fight)[me.id]
    lines: list[str] = []
    fight_rules._battle_concentration(
        saga, unit, fight_rules.Blow(fight_rules.CAST), Six(), lines
    )
    return lines[0]


def _concentration(c: Character) -> int:
    # "... + stress die 6 = <total> against 12"
    return int(_concentration_line(c).rsplit("= ", 1)[1].split()[0])


def _shock(c: Character) -> int:
    rider = Combatant("Clara", "character", c.id, mounted=True)
    fight = Fight(
        "Joust",
        sides=[
            FightSide("A", combatants=[Combatant("Knight")]),
            FightSide("B", combatants=[rider]),
        ],
    )
    saga = Saga(id="s", name="S", characters=[c], fights=[fight])
    unit = fight_rules.units(saga, fight)[rider.id]
    told = fight_rules.shock_of_the_charge(
        saga, fight_rules.Blow("Charge", horse_size=5), unit, 30, Six()
    )
    # "Shock of the charge: Clara <base> + stress die = ..."
    return int(told[0].split("Clara ", 1)[1].split()[0])


#: (Ability, the total, how much each point of the Ability adds to it).
CASES: list[tuple[str, Callable[[Character], int], int]] = [
    ("Leadership", _ally, 1),
    (
        "Area Lore: Black Forest",
        lambda c: battle_muster.deployment_total(c, "Black Forest"),
        1,
    ),
    ("Area Lore: Black Forest", lambda c: battle_muster.deployment_total(c, ""), 1),
    ("Single Weapon", tournament.weapon_score, 1),
    ("Great Weapon", tournament.weapon_score, 1),
    ("Athletics", travel.forced_march, 2),
    ("Ride", travel.forced_ride, 2),
    ("Siege Weapon", _expert, 1),
    ("Penetration", lambda c: turbulence.penetration(c, 1), 2),
    ("Finesse", hp.finesse_score, 1),
    ("Craft: Mason", _mason, 1),
    ("Craft: Mason", _stress, 1),
    ("Concentration", _concentration, 1),
    ("Ride", _shock, 1),
]


@pytest.mark.parametrize(
    ("ability", "total", "per_point"),
    CASES,
    ids=[f"{a}-{getattr(t, '__name__', 'total')}" for a, t, _ in CASES],
)
def test_each_total_adds_puissant(
    ability: str, total: Callable[[Character], int], per_point: int
):
    plain = total(_character(ability, 3, puissant=False))
    assert total(_character(ability, 3, puissant=True)) == plain + 2 * per_point


@pytest.mark.parametrize("puissant", [False, True])
def test_a_rider_who_lacks_ride_is_unskilled_even_with_puissant(puissant: bool):
    # Grogs p. 52: one who lacks the Ride Ability is limited to 20 miles.
    clara = _character("Ride", None, puissant=puissant)
    assert travel.forced_ride(clara) == travel.UNSKILLED_RIDER


def test_a_miner_needs_a_score_to_run_a_mine():
    # Lords of Men p. 114: characters with Profession: Miner may mine.
    clara = _character("Profession: Miner", None, puissant=True)
    saga = Saga(id="s", name="S", characters=[clara])
    found = Siege("Burg")
    found.experts = {"sapper": clara.id}
    assert siege.expert(saga, found, "sapper").problem
    clara.abilities = [Ability("Profession: Miner", xp=ability_xp(2))]
    assert siege.expert(saga, found, "sapper") == siege.Expert(4, 3)


def test_the_mounted_cap_on_ride_applies_after_puissant():
    # DE p. 397: Ride adds at most +3 mounted; Ride 2 + Puissant is +3.
    clara = _character("Ride", 2, puissant=True)
    rider = Combatant("Clara", "character", clara.id, mounted=True)
    fight = Fight("Joust", sides=[FightSide("A", combatants=[rider]), FightSide("B")])
    saga = Saga(id="s", name="S", characters=[clara], fights=[fight])
    fighter = fight_rules.units(saga, fight)[rider.id].vanguard
    assert fight_rules.ride_bonus(fighter) == 3
    clara.abilities = [Ability("Ride", xp=ability_xp(1))]
    assert fight_rules.ride_bonus(fighter) == 3


def test_the_better_weapon_is_picked_by_its_value_in_use():
    clara = _character("Great Weapon", 3, puissant=True)
    clara.abilities.append(Ability("Single Weapon", xp=ability_xp(4)))
    assert tournament.weapon_score(clara) == 5


def test_a_sapper_still_needs_a_score():
    # Lords of Men p. 114: Profession: Sapper can't be used untrained.
    saga = Saga(id="s", name="S", characters=[])
    clara = _character("Profession: Sapper", None, puissant=True)
    saga.characters.append(clara)
    found = Siege("Burg")
    found.experts = {"sapper": clara.id}
    assert siege.expert(saga, found, "sapper").problem


# -- the lines that show the score --------------------------------------------


def test_the_ally_roll_shows_puissant_leadership():
    clara = _character("Leadership", 3, puissant=True)
    saga = Saga(id="s", name="S", characters=[clara])
    assert "Leadership 3+2" in battle_muster.ally_total(saga, {"commander": "c"})[1]


def test_the_charge_option_adds_puissant():
    clara = _character("Single Weapon", 3, puissant=True)
    text = combat_options_form._charge(clara, {"ability": "Single Weapon"})
    assert "+5 to the Attack (Single Weapon 3+2)" in text


def test_battle_concentration_shows_puissant():
    clara = _character("Concentration", 2, puissant=True)
    assert "Concentration 2+2" in _concentration_line(clara)


def test_the_sheet_breakage_and_clash_rolls_add_puissant():
    clara = _character("Single Weapon", 3, puissant=True)
    sword = Possession(id="w", kind="weapon", name="Sword", gear_id="weapon_long_sword")
    clara.inventory = [sword]
    text = sheet_text.combat_text(clara, sword)
    assert "stress die +5 against" in text
    assert "Clash of Weapons, stress die +5" in text


def test_the_tunnel_shows_puissant_penetration():
    corvinus = _character("Penetration", 2, puissant=True)
    corvinus.type = "magus"
    corvinus.spells_known = [KnownSpell("spell_the_curs_d_day")]
    saga = Saga(id="s", name="S", characters=[corvinus])
    form = tunnel_forms.tunnel_form(saga, corvinus, Six())
    assert isinstance(form, Form) and form.live is not None
    values = {f.key: f.value for f in form.fields() if isinstance(f, DialogField)}
    values.update(level=25, lasts="Years or decades", sympathy_5=True)
    text = form.live(values)
    # (2 + 2) x (1 + 3 + 2) = 24.
    assert "Penetration 2+2 x 6" in text and "+24" in text


def test_the_tower_lines_show_puissant():
    mason = _character("Craft: Mason", 3, puissant=True)
    saga, project = _tower_saga(mason)
    assert "Craft: Mason 3+2" in hp.stress_check(saga, project).parts
    assert "Craft: Mason 3+2" in hpc.mason_text(saga, saga.covenants[0], project)


def test_the_conjuring_shows_puissant_finesse():
    caster = _character("Finesse", 3, puissant=True)
    caster.type = "magus"
    saga, project = _tower_saga(caster)
    covenant = saga.covenants[0]
    caster.covenant_id = covenant.id
    fields = hpc.conjure_fields(saga, covenant, project)
    assert any("Finesse 3+2" in label for f in fields for label, _ in (f.options or []))
    text = hpc.conjure_live(saga, covenant, project)(
        {"ritual": "conjuring", "caster": caster.id}
    )
    assert "Finesse 3+2" in text


def test_the_conjured_work_shows_intelligence_and_puissant_finesse():
    caster = _character("Finesse", 3, puissant=True)
    caster.type = "magus"
    caster.characteristics.intelligence = 2
    saga, project = _tower_saga(caster)
    covenant = saga.covenants[0]
    caster.covenant_id = covenant.id
    form = hpc._conjure_on(saga, covenant, project, Six())
    form.apply({"ritual": "conjuring", "caster": caster.id})
    assert "Int +2 + Finesse 3+2 + stress die 6 = 13" in project.works[-1].details
