"""A Condition that changes an Art or Ability counts in every roll that
uses that score while it lasts (ADR 0002's Condition amendment): the score
layer (rules.scores) carries it, so a fight, Twilight, a covenant season
and the town court count it as casting does. Season work counts only the
Conditions that last the season."""

from __future__ import annotations

import random
import re

from ars_magica_manager import town_court
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Condition,
    Modifier,
    Possession,
    Saga,
    SeasonPlan,
    XpAllocation,
)
from ars_magica_manager.rules import (
    activities,
    casting,
    combat,
    hedge_casting,
    penetration,
    scores,
    warping,
)
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _on_ability(name: str, amount: int, *, duration: str = "") -> Condition:
    return Condition(
        f"{name} {amount:+d}",
        modifiers=[Modifier("ability_score_effective", amount=amount, target=name)],
        duration=duration,
    )


def _on_art(art: str, amount: int, *, duration: str = "") -> Condition:
    return Condition(
        f"{art} {amount:+d}",
        modifiers=[Modifier("art_score_effective", amount=amount, target=art)],
        duration=duration,
    )


def _magus(*abilities: Ability) -> Character:
    return Character(
        id="m",
        name="Mira",
        type="magus",
        characteristics=Characteristics(stamina=1, intelligence=2),
        arts={"creo": ArtScore(xp=art_xp(8)), "ignem": ArtScore(xp=art_xp(6))},
        abilities=list(abilities),
    )


# -- the score layer --


def test_a_held_condition_counts_in_an_arts_score() -> None:
    magus = _magus()
    assert scores.effective_art(magus, "Creo") == 8
    magus.conditions.append(_on_art("Creo", -2))
    assert scores.effective_art(magus, "Creo") == 6


def test_a_held_condition_counts_in_an_abilitys_score() -> None:
    magus = _magus(Ability("Concentration", xp=ability_xp(3)))
    magus.conditions.append(_on_ability("Concentration", 2))
    assert scores.effective_ability(magus, "Concentration") == 5


def test_a_condition_on_an_ability_that_needs_experience_and_isnt_held() -> None:
    # Magic Theory can't be used without experience (DE p. 157): a
    # Condition doesn't make it usable.
    magus = _magus()
    magus.conditions.append(_on_ability("Magic Theory", 3))
    assert scores.effective_ability(magus, "Magic Theory") == 0


def test_season_work_counts_only_conditions_that_last_the_season() -> None:
    magus = _magus()
    magus.conditions += [
        _on_art("Creo", 2, duration="Year"),
        _on_art("Creo", 5, duration="Diameter"),
    ]
    assert scores.effective_art(magus, "Creo") == 8 + 2 + 5
    assert scores.effective_art(magus, "Creo", season=True) == 8 + 2


def test_the_sheets_score_words_stay_the_xp_and_puissant() -> None:
    magus = _magus(Ability("Concentration", xp=ability_xp(3)))
    magus.conditions.append(_on_ability("Concentration", 2))
    assert scores.ability_words(magus, "Concentration") == "3"


# -- casting counts a Condition once --


def test_the_casting_score_counts_a_condition_once() -> None:
    magus = _magus()
    magus.conditions.append(_on_art("Ignem", 2))
    breakdown = casting.casting_score(magus, "Creo", "Ignem")
    assert int(breakdown.total) == 8 + 6 + 2 + 1
    assert [(line.label, line.amount) for line in breakdown.lines][:3] == [
        ("Creo", 8),
        ("Ignem", 6),
        ("Ignem +2", 2),
    ]


def test_a_condition_on_a_requisite_counts_once_in_the_lowest_art() -> None:
    magus = _magus()
    magus.arts["corpus"] = ArtScore(xp=art_xp(7))
    magus.conditions.append(_on_art("Corpus", -3))
    breakdown = casting.casting_score(magus, "Creo", "Ignem", requisites=("Corpus",))
    # Corpus 7 - 3 = 4 is lower than Ignem 6, so it stands for the Form.
    assert int(breakdown.total) == 8 + 4 + 1


# -- every roll that uses the score --


AXE = Possession(
    id="axe",
    kind="weapon",
    name="Axe",
    gear_id="weapon_axe",
    weapon_init=1,
    weapon_attack=4,
    weapon_defense=0,
    weapon_damage=6,
)


def _attack(grog: Character) -> int:
    attack = combat.combat_totals(grog, AXE).attack
    assert attack is not None
    return int(attack.total)


def test_a_fight_counts_a_condition_on_the_combat_ability() -> None:
    grog = Character(
        id="g",
        name="Grog",
        type="grog",
        characteristics=Characteristics(dexterity=2),
        abilities=[Ability("Single Weapon", xp=ability_xp(4))],
        inventory=[AXE],
    )
    before = _attack(grog)
    grog.conditions.append(_on_ability("Single Weapon", 2, duration="Diameter"))
    assert _attack(grog) == before + 2


def _resist(character: Character) -> int:
    result = warping.twilight(character, 1, 0, random.Random(7))
    note = next(n for n in result.notes if n.startswith("Avoiding Twilight"))
    found = re.match(r"Avoiding Twilight: (-?\d+)", note)
    assert found is not None
    return int(found.group(1))


def test_twilight_counts_a_condition_on_concentration() -> None:
    magus = _magus(Ability("Concentration", xp=ability_xp(2)))
    before = _resist(magus)
    magus.conditions.append(_on_ability("Concentration", 3))
    assert _resist(magus) == before + 3


def test_the_town_court_counts_a_condition_on_the_law() -> None:
    law = "Civil and Canon Law"
    arguer = Character(
        id="a",
        name="Arnau",
        type="companion",
        abilities=[Ability(law, xp=ability_xp(3))],
    )
    saga = Saga(id="s", name="S", characters=[arguer])
    before = town_court.plea(saga, {"arguer": "a", "law": "civil"}).total
    arguer.conditions.append(_on_ability(law, 2))
    assert town_court.plea(saga, {"arguer": "a", "law": "civil"}).total == before + 2


def test_magic_resistance_counts_a_condition_on_the_form_and_on_parma() -> None:
    magus = _magus(Ability("Parma Magica", xp=ability_xp(2)))
    assert penetration.magic_resistance(magus, "Ignem").total == 6 + 10
    magus.conditions += [_on_art("Ignem", 2), _on_ability("Parma Magica", 1)]
    assert penetration.magic_resistance(magus, "Ignem").total == 8 + 15


def test_a_hedge_casting_score_counts_a_condition() -> None:
    witch = Character(
        id="w",
        name="Wenna",
        type="companion",
        abilities=[Ability("Healing", xp=ability_xp(3))],
    )
    witch.conditions.append(_on_ability("Healing", 2))
    assert hedge_casting.score(witch, "Healing") == 5


def _research_note(saga: Saga, ana: Character) -> str:
    plan = SeasonPlan(
        "ana",
        1220,
        "Spring",
        "library_research",
        allocations=[XpAllocation("ability:Philosophiae")],
    )
    notes = activities.outcome(ana, plan, saga).notes
    return next(n for n in notes if n.startswith("Research roll"))


def test_a_covenant_season_counts_a_season_lasting_condition_only() -> None:
    ana = Character(id="ana", name="Ana", type="companion")
    ana.characteristics.intelligence = 2
    ana.abilities = [Ability("Philosophiae", xp=ability_xp(3))]
    saga = Saga(id="s", name="S", characters=[ana])
    assert "= 5 + a die" in _research_note(saga, ana)
    ana.conditions.append(_on_ability("Philosophiae", 4, duration="Diameter"))
    assert "= 5 + a die" in _research_note(saga, ana)
    ana.conditions.append(_on_ability("Philosophiae", 1, duration="Year"))
    assert "= 6 + a die" in _research_note(saga, ana)
