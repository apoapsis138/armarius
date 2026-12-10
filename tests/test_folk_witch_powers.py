"""A folk witch's powers: Animal Healer's Animal Healing (Hedge Magic RE
p. 35), the vis a healing costs when she casts it (pp. 38, 42), and the
kitchen's Lab Totals for a brew and a familiar (pp. 35, 40, 42)."""

from __future__ import annotations

import pytest

from ars_magica_manager import catalog, tradition_text, vis
from ars_magica_manager.entered_dice import EnteringDice
from ars_magica_manager.forms import hedge_cast
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import creation_access as access
from ars_magica_manager.rules import creation_characteristics as cch
from ars_magica_manager.rules import folk_witches as fw
from ars_magica_manager.rules import hedge_casting as hc
from ars_magica_manager.rules import tradition_seasons as ts
from ars_magica_manager.rules.scores import learned_level
from ars_magica_manager.rules.xp import ability_xp

FOLK = "trad_folk_witches"
ANIMAL_HEALER = "vf_animal_healer"


def _witch(**scores: int) -> tuple[Saga, Character]:
    witch = Character(id="w", name="Grete", type="companion")
    witch.traditions = [FOLK]
    witch.virtues_flaws = [
        VirtueFlawInstance("vf_the_gift"),
        VirtueFlawInstance("vf_folk_witch"),
    ]
    witch.abilities = [
        Ability(name, xp=ability_xp(score)) for name, score in scores.items()
    ]
    return Saga(id="s", name="S", current_year=1220, characters=[witch]), witch


def _take(saga: Saga, witch: Character, vf_id: str) -> VirtueFlawInstance:
    instance = VirtueFlawInstance(vf_id)
    witch.virtues_flaws.append(instance)
    cch.apply_virtue(saga, witch, instance)
    return instance


def _drop(saga: Saga, witch: Character, instance: VirtueFlawInstance) -> None:
    cch.unapply_virtue(saga, witch, instance)
    witch.virtues_flaws.remove(instance)


# -- Animal Healer -------------------------------------------------------------


def test_taking_animal_healer_gives_animal_healing_at_1():
    saga, witch = _witch()
    _take(saga, witch, ANIMAL_HEALER)
    healing = next(a for a in witch.abilities if a.name == "Animal Healing")
    assert healing.category == "Supernatural"
    assert learned_level(witch, "Animal Healing") == 1


def test_removing_animal_healer_takes_animal_healing_back():
    saga, witch = _witch()
    instance = _take(saga, witch, ANIMAL_HEALER)
    _drop(saga, witch, instance)
    assert not any(a.name == "Animal Healing" for a in witch.abilities)


def test_animal_healing_bought_too_keeps_its_own_xp():
    saga, witch = _witch(**{"Animal Healing": 2})
    instance = _take(saga, witch, ANIMAL_HEALER)
    held = next(a for a in witch.abilities if a.name == "Animal Healing")
    assert held.xp == ability_xp(2) + ability_xp(1)
    _drop(saga, witch, instance)
    assert held.xp == ability_xp(2)


def test_removing_animal_healer_keeps_a_specialty_chosen():
    saga, witch = _witch()
    instance = _take(saga, witch, ANIMAL_HEALER)
    held = next(a for a in witch.abilities if a.name == "Animal Healing")
    held.specialty = "horses"
    _drop(saga, witch, instance)
    assert held in witch.abilities and held.xp == 0


def test_animal_healer_lets_her_buy_animal_healing():
    _, witch = _witch()
    witch.virtues_flaws = [VirtueFlawInstance(ANIMAL_HEALER)]
    assert "Animal Healing" in access.granted_supernatural(witch)
    assert access.may_learn(witch, "Animal Healing")


def test_a_folk_witch_casts_and_brews_with_animal_healing():
    tradition = catalog.load_tradition_catalog_by_id()[FOLK]
    _, witch = _witch(**{"Animal Healing": 3})
    powers = next(r for r in tradition.casting if r.name == "Folk witch powers")
    lab = next(r for r in tradition.casting if r.name == fw.LAB_RULE)
    assert "Animal Healing" in [c.label for c in hc.castings(witch, tradition, powers)]
    assert hc.characteristic_for(powers, ["Animal Healing"]) == "Stamina"
    assert "Animal Healing" in [c.label for c in hc.castings(witch, tradition, lab)]


# -- the effect's vis ----------------------------------------------------------


def _healing_values(saga: Saga, witch: Character, **more: object) -> dict:
    fields = {f.key: f for f in hedge_cast.fields(saga, witch)}
    values = {key: f.value for key, f in fields.items()}
    return values | {"casting": "Healing", "level": 6} | more


def test_healing_a_wound_costs_its_corpus_vis():
    assert fw.effect_vis("Healing", 6) == ("Corpus", 3)
    assert fw.effect_vis("Healing", 15) == ("Corpus", 6)
    assert fw.effect_vis("Healing", 9, fatigue=True) == ("Corpus", 2)
    assert fw.effect_vis("Animal Healing", 12) == ("Animal", 5)
    assert fw.effect_vis("Healing", 6, familiar=True) == ("Animal", 3)
    assert fw.effect_vis("Second Sight", 9) is None


def test_healing_with_no_corpus_vis_is_refused():
    saga, witch = _witch(Healing=4)
    witch.raw_vis = {"corpus": 2}
    said = hedge_cast.problem(saga, witch, _healing_values(saga, witch))
    assert said is not None
    assert "3 pawns of Corpus" in said and "no effect" in said


def test_vis_of_the_wrong_art_does_not_pay_for_healing():
    saga, witch = _witch(Healing=4)
    witch.raw_vis = {"animal": 9}
    assert hedge_cast.problem(saga, witch, _healing_values(saga, witch)) is not None


def test_healing_takes_its_vis_from_her_stores():
    saga, witch = _witch(Healing=4)
    witch.characteristics = Characteristics(stamina=2)
    witch.raw_vis = {"corpus": 5}
    values = _healing_values(saga, witch)
    assert hedge_cast.problem(saga, witch, values) is None
    told = hedge_cast.cast(saga, witch, values, EnteringDice((7,)))
    assert isinstance(told, list)
    assert witch.raw_vis == {"corpus": 2}
    assert any("3 pawns of Corpus vis" in line for line in told)


def test_healing_fatigue_costs_less():
    saga, witch = _witch(Healing=4)
    witch.raw_vis = {"corpus": 1}
    values = _healing_values(saga, witch, heals=fw.HEALS_FATIGUE)
    assert hedge_cast.problem(saga, witch, values) is None
    hedge_cast.cast(saga, witch, values, EnteringDice((7,)))
    assert witch.raw_vis == {}


def test_animal_healing_takes_animal_vis():
    saga, witch = _witch(**{"Animal Healing": 2})
    witch.raw_vis = {"animal": 4, "corpus": 9}
    values = _healing_values(saga, witch, casting="Animal Healing", level=9)
    assert hedge_cast.problem(saga, witch, values) is None
    hedge_cast.cast(saga, witch, values, EnteringDice((7,)))
    assert witch.raw_vis == {"corpus": 9}


def test_healing_her_familiar_takes_animal_vis():
    saga, witch = _witch(Healing=4)
    witch.raw_vis = {"animal": 3}
    values = _healing_values(saga, witch, on_familiar=True)
    assert hedge_cast.problem(saga, witch, values) is None
    hedge_cast.cast(saga, witch, values, EnteringDice((7,)))
    assert witch.raw_vis == {}


def test_every_folk_witch_tradition_s_healing_takes_its_vis():
    # The Bedouin hakima are folk witches too: Folk Witch Magic's healing.
    saga, witch = _witch(**{"Animal Healing": 2})
    witch.traditions = ["trad_bedouin_hakima"]
    witch.raw_vis = {"animal": 4}
    values = _healing_values(saga, witch, casting="Animal Healing", level=9)
    assert hedge_cast.problem(saga, witch, values) is None
    hedge_cast.cast(saga, witch, values, EnteringDice((7,)))
    assert witch.raw_vis == {}


def test_healing_needs_one_of_the_book_s_ease_factors():
    saga, witch = _witch(Healing=4)
    witch.raw_vis = {"corpus": 9}
    said = hedge_cast.problem(saga, witch, _healing_values(saga, witch, level=7))
    assert said is not None and "6, 9, 12 or 15" in said


def test_a_power_with_no_effect_vis_takes_none():
    saga, witch = _witch(**{"Second Sight": 3})
    witch.raw_vis = {"vim": 2}
    values = _healing_values(saga, witch, casting="Second Sight", level=9)
    assert hedge_cast.problem(saga, witch, values) is None
    hedge_cast.cast(saga, witch, values, EnteringDice((7,)))
    assert witch.raw_vis == {"vim": 2}


def test_the_effect_s_vis_fields_show_only_for_a_healing():
    saga, witch = _witch(Healing=4, **{"Second Sight": 3})
    fields = {f.key: f for f in hedge_cast.fields(saga, witch)}
    shown = fields["heals"].show_if
    assert shown is not None
    values = _healing_values(saga, witch)
    assert shown(values)
    assert not shown(values | {"casting": "Second Sight"})
    assert fields["effect_vis_from"].value == vis.CHARACTER


def test_the_familiar_choice_shows_only_for_healing():
    saga, witch = _witch(Healing=4, **{"Animal Healing": 2})
    fields = {f.key: f for f in hedge_cast.fields(saga, witch)}
    shown = fields["on_familiar"].show_if
    assert shown is not None
    values = _healing_values(saga, witch)
    assert shown(values)
    assert not shown(values | {"casting": "Animal Healing"})


def test_vis_the_seat_may_not_spend_is_refused(monkeypatch: pytest.MonkeyPatch):
    saga, witch = _witch(Healing=4)
    witch.raw_vis = {"corpus": 9}
    values = _healing_values(saga, witch, effect_vis_from=vis.CHARACTER)
    monkeypatch.setattr(
        hedge_cast.cast_ritual.seat, "may_change", lambda _saga, _record: False
    )
    said = hedge_cast.problem(saga, witch, values)
    assert said is not None and "isn't theirs to spend" in said


def test_vis_gone_by_the_time_the_dice_are_entered_has_no_effect():
    saga, witch = _witch(Healing=4)
    witch.raw_vis = {"corpus": 3}
    values = _healing_values(saga, witch)
    assert hedge_cast.problem(saga, witch, values) is None
    witch.raw_vis = {"corpus": 1}
    told = hedge_cast.cast(saga, witch, values, EnteringDice((7,)))
    assert isinstance(told, list)
    assert witch.raw_vis == {"corpus": 1}
    assert any("no effect" in line for line in told)


# -- the Seasons lines ---------------------------------------------------------


def _seasons(witch: Character) -> str:
    tradition = catalog.load_tradition_catalog_by_id()[FOLK]
    return tradition_text.seasons_text(Saga(id="x", name="X"), witch, tradition)


def test_a_brew_s_best_lab_total_counts_expert_potion_brewer():
    _, witch = _witch(**{"Healing": 5, "Animal Ken": 2, fw.THEORY: 4})
    assert "Best Folk witch Lab Total: 9 (Healing)." in _seasons(witch)
    witch.virtues_flaws.append(VirtueFlawInstance(fw.EXPERT_BREWER))
    text = _seasons(witch)
    brew = next(line for line in text.splitlines() if "Brew a potion" in line)
    assert "Best Folk witch Lab Total: 14 (Healing)." in brew


def test_binding_a_familiar_uses_the_animal_ken_lab_total():
    _, witch = _witch(**{"Healing": 5, "Animal Ken": 2, fw.THEORY: 4})
    text = _seasons(witch)
    bind = next(line for line in text.splitlines() if "Bind a familiar" in line)
    assert "Best Folk witch Lab Total: 6 (Animal Ken)." in bind


def test_a_witch_with_no_animal_ken_has_no_binding_total():
    _, witch = _witch(**{"Healing": 5, fw.THEORY: 4})
    tradition = catalog.load_tradition_catalog_by_id()[FOLK]
    assert (
        ts.activity_total(
            witch, tradition, "folk_witch_familiar", "", 0, "Magic", saga=None
        )
        is None
    )
