"""A character's Conditions count on their casting, Penetration and
Certamen totals where the book gives them, each on its own named line
(ADR 0002: every holder feeds rules.scores.sources)."""

from __future__ import annotations

from typing import Unpack

import pytest

from ars_magica_manager import catalog
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Condition,
    Modifier,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import casting, certamen, penetration, scores
from ars_magica_manager.rules import virtue_states as states
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _magus(**kwargs: object) -> Character:
    return Character(
        id="m",
        name="Mira",
        type="magus",
        characteristics=Characteristics(presence=1, perception=1, stamina=1),
        arts={"creo": ArtScore(xp=art_xp(8)), "ignem": ArtScore(xp=art_xp(6))},
        abilities=[
            Ability("Penetration", xp=ability_xp(3)),
            Ability("Parma Magica", xp=ability_xp(2)),
        ],
        **kwargs,  # type: ignore[arg-type]
    )


def _held(name: str, *modifiers: Modifier) -> Condition:
    return Condition(name, modifiers=list(modifiers))


def _score(magus: Character, **terms: Unpack[casting.CastingTerms]) -> int:
    return int(casting.casting_score(magus, "Creo", "Ignem", **terms).total)


def _labels(magus: Character, **terms: Unpack[casting.CastingTerms]) -> list[str]:
    return [
        line.label
        for line in casting.casting_score(magus, "Creo", "Ignem", **terms).lines
    ]


def _catalog_condition(spell_id: str) -> Condition:
    effect = next(
        e
        for e in catalog.load_spell_catalog_by_id()[spell_id].effects
        if e.kind == "condition"
    )
    assert effect.condition is not None
    return _held(effect.condition, *effect.modifiers)


def _attack(magus: Character) -> int:
    return certamen.certamen_totals(magus, "Creo", "Ignem").attack_technique


def test_no_conditions_leave_every_total_as_it_was() -> None:
    magus = _magus()
    assert _score(magus) == 8 + 6 + 1
    assert _attack(magus) == 1 + 8
    assert int(penetration.penetration_bonus(magus).total) == 3


def test_a_condition_on_an_art_counts_on_casting_on_its_own_line() -> None:
    magus = _magus()
    magus.conditions.append(
        _held(
            "Fiery Blessing", Modifier("art_score_effective", amount=2, target="Ignem")
        )
    )
    assert _score(magus) == 8 + 6 + 2 + 1
    breakdown = casting.casting_score(magus, "Creo", "Ignem")
    assert [(line.label, line.amount) for line in breakdown.lines][:3] == [
        ("Creo", 8),
        ("Ignem", 6),
        ("Fiery Blessing", 2),
    ]


def test_a_condition_on_the_penetration_ability_counts_on_its_own_line() -> None:
    magus = _magus()
    magus.conditions.append(
        _held(
            "Piercing Will",
            Modifier("ability_score_effective", amount=2, target="Penetration"),
        )
    )
    bonus = penetration.penetration_bonus(magus)
    assert int(bonus.total) == 3 + 2
    assert [(line.label, line.amount) for line in bonus.lines] == [
        ("Penetration", 3),
        ("Piercing Will", 2),
    ]


def test_a_condition_halving_penetration_counts() -> None:
    magus = _magus()
    weak = _held("Dulled", Modifier("penetration_total", multiplier=0.5))
    assert penetration.penetration_total(20, 4, 10, magus) == 14
    magus.conditions.append(weak)
    assert penetration.penetration_total(20, 4, 10, magus) == 7
    assert penetration.penetration_halved_by(magus) == ["Dulled"]


def test_a_casting_condition_reaches_penetration_through_the_casting_total() -> None:
    magus = _magus()
    before = _score(magus)
    magus.conditions.append(
        _held("Shape of the Siren", Modifier("casting_total", amount=-5))
    )
    after = _score(magus)
    assert after == before - 5
    assert penetration.penetration_total(after, 3, 10, magus) == (
        penetration.penetration_total(before, 3, 10, magus) - 5
    )


def test_a_casting_condition_doesnt_touch_certamen() -> None:
    magus = _magus()
    before = _attack(magus)
    magus.conditions.append(
        _held("Paralysis of the Gift", Modifier("casting_total", amount=-10))
    )
    assert _attack(magus) == before


def test_a_certamen_condition_counts_on_its_own_term() -> None:
    magus = _magus()
    magus.conditions.append(_held("Hornet Fire", Modifier("certamen_total", amount=-3)))
    assert _attack(magus) == 1 + 8 - 3
    terms = certamen.total_terms(magus, "Creo", "Ignem", "Creo", attacking=True)
    assert ("Hornet Fire", -3) in terms


def test_a_certamen_condition_on_one_art_counts_only_with_it() -> None:
    magus = _magus()
    magus.conditions.append(
        _held("Ember", Modifier("certamen_total", amount=2, target="Ignem"))
    )
    totals = certamen.certamen_totals(magus, "Creo", "Ignem")
    assert totals.attack_technique == 1 + 8
    assert totals.attack_form == 1 + 6 + 2


def test_an_art_condition_counts_in_certamen_on_its_own_term() -> None:
    magus = _magus()
    magus.conditions.append(
        _held(
            "Fiery Blessing", Modifier("art_score_effective", amount=2, target="Ignem")
        )
    )
    terms = certamen.total_terms(magus, "Creo", "Ignem", "Ignem", attacking=True)
    assert terms[1:3] == [("Ignem", 6), ("Fiery Blessing", 2)]


def test_two_conditions_on_one_total_each_count_and_are_named() -> None:
    magus = _magus()
    before = _score(magus)
    magus.conditions += [
        _held("Shape of the Siren", Modifier("casting_total", amount=-5)),
        _held("Blessing of Mercury", Modifier("casting_total", amount=3)),
    ]
    assert _score(magus) == before - 2
    labels = _labels(magus)
    assert "Shape of the Siren" in labels and "Blessing of Mercury" in labels


def test_a_spoken_casting_condition_spares_a_silent_casting() -> None:
    magus = _magus()
    magus.conditions.append(
        _held(
            "Curse of the Unruly Tongue",
            Modifier("casting_total", amount=-6, activity="spoken"),
        )
    )
    plain = _magus()
    assert _score(magus) == _score(plain) - 6
    assert _score(magus, words="None") == _score(plain, words="None")
    assert _score(magus, spontaneous=True) == _score(plain, spontaneous=True)


def test_a_spoken_spontaneous_condition_counts_with_words() -> None:
    magus = _magus()
    magus.conditions.append(
        _held(
            "Curse of the Unruly Tongue",
            Modifier("spontaneous_total", amount=-6, activity="spoken"),
        )
    )
    plain = _magus()
    assert _score(magus, spontaneous=True) == _score(plain, spontaneous=True) - 6
    assert _score(magus, spontaneous=True, words="None") == _score(
        plain, spontaneous=True, words="None"
    )


def test_a_conditions_botch_dice_count_on_casting() -> None:
    magus = _magus()
    assert casting.botch_dice(magus=magus) == 1
    magus.conditions.append(_held("Hornet Fire", Modifier("botch_dice", amount=2)))
    assert casting.botch_dice(magus=magus) == 3
    assert scores.botch_dice_change(magus, ("casting",)) == (2, ["Hornet Fire"])


def test_a_conditions_words_change_counts() -> None:
    magus = _magus()
    plain = _score(magus)
    magus.conditions.append(_held("Hushed", Modifier("casting_words", amount=-5)))
    assert _score(magus) == plain - 5


def test_a_grog_holding_a_condition_counts_it_on_an_ability_bonus() -> None:
    grog = Character(
        id="g",
        name="Hob",
        type="grog",
        abilities=[Ability("Brawl", xp=ability_xp(2))],
    )
    grog.conditions.append(
        _held("Fury", Modifier("ability_score_effective", amount=1, target="Brawl"))
    )
    assert scores.ability_bonus(grog, "Brawl") == (1, ["Fury"])


def test_an_art_condition_stays_out_of_the_score_other_totals_read() -> None:
    # The lab, study and the sheet's figure move onto Conditions later; till
    # then only the casting, Penetration and Certamen lines count one.
    magus = _magus()
    magus.conditions.append(
        _held(
            "Fiery Blessing", Modifier("art_score_effective", amount=2, target="Ignem")
        )
    )
    assert scores.effective_art(magus, "Ignem") == 6
    assert scores.art_score(magus, "Ignem") == (6, 0)


def test_a_conditions_spoken_botch_die_spares_a_silent_casting() -> None:
    magus = _magus()
    magus.conditions.append(_catalog_condition("spell_curse_of_the_unruly_tongue"))
    assert casting.botch_dice(magus=magus) == 2
    assert casting.botch_dice(magus=magus, spoken=False) == 1


def test_a_mute_caster_takes_no_spoken_only_penalty() -> None:
    mute = _magus(virtues_flaws=[VirtueFlawInstance("vf_mute")])
    before = _score(mute)
    mute.conditions.append(_catalog_condition("spell_curse_of_the_unruly_tongue"))
    assert _score(mute) == before


def test_hornet_fire_from_the_catalog_reaches_casting_certamen_and_botches() -> None:
    magus = _magus()
    plain = certamen.certamen_totals(magus, "Creo", "Ignem")
    before = _score(magus)
    magus.conditions.append(_catalog_condition("spell_hornet_fire"))
    stung = certamen.certamen_totals(magus, "Creo", "Ignem")
    assert _score(magus) == before - 3
    assert "Hornet Fire" in _labels(magus)
    assert casting.botch_dice(magus=magus) == 3
    # "All rolls" (DE p. 345): every certamen roll.
    assert stung.attack_technique == plain.attack_technique - 3
    assert stung.defence_form == plain.defence_form - 3
    assert stung.initiative == plain.initiative - 3
    assert stung.weakening_base == plain.weakening_base - 3
    assert stung.resistance == plain.resistance - 3
    assert ("Hornet Fire", -3) in certamen.initiative_terms(magus)


def test_a_certamen_focus_doubles_an_art_condition_and_says_so() -> None:
    magus = _magus()
    magus.hermetic.house = certamen.TREMERE
    magus.conditions.append(
        _held(
            "Fiery Blessing", Modifier("art_score_effective", amount=1, target="Ignem")
        )
    )
    terms = certamen.total_terms(magus, "Creo", "Ignem", "Ignem", attacking=True)
    assert terms[1:3] == [
        ("Ignem (doubled by the certamen Focus)", 12),
        ("Fiery Blessing (doubled by the certamen Focus)", 2),
    ]


def test_a_bare_list_of_virtues_counts_as_a_holder_without_conditions() -> None:
    held = [VirtueFlawInstance("vf_puissant_art", {"art": "Creo"})]
    magus = _magus(virtues_flaws=list(held))
    magus.conditions.append(
        _held("Bright", Modifier("art_score_effective", amount=1, target="Creo"))
    )
    alone, _ = scores.art_bonus(held, "Creo")
    assert alone > 0
    assert scores.art_bonus(magus, "Creo")[0] == alone + 1


def test_the_riastradh_spares_casting_and_penetration_the_fatigue_penalty() -> None:
    magus = _magus(
        virtues_flaws=[VirtueFlawInstance("vf_r_astradh")], fatigue_level="dazed"
    )
    tired = _score(magus)
    states.enter(magus, "vf_r_astradh")
    assert _score(magus) == tired + 5
    assert "Fatigue" not in _labels(magus)


@pytest.mark.parametrize(
    ("spell_id", "spoken"),
    [
        ("spell_face_of_molded_clay", True),
        ("spell_befuddled_speaker", True),
        ("spell_curse_of_the_unruly_tongue", True),
        ("spell_shape_of_the_siren", False),
        ("spell_paralysis_of_the_gift", False),
        ("spell_hornet_fire", False),
    ],
)
def test_a_catalog_casting_condition_is_spoken_only_where_the_book_says(
    spell_id: str, spoken: bool
) -> None:
    effect = next(
        e
        for e in catalog.load_spell_catalog_by_id()[spell_id].effects
        if e.kind == "condition"
    )
    casting_mods = [
        m
        for m in effect.modifiers
        if m.applies_to in ("casting_total", "spontaneous_total")
    ]
    assert casting_mods
    assert {m.activity for m in casting_mods} == {"spoken" if spoken else None}


@pytest.mark.parametrize(
    ("spell_id", "certamen_amount", "botch"),
    [
        # "All rolls" (DE p. 345): Certamen too, and two botch dice.
        ("spell_hornet_fire", -3, 2),
        # "Most other rolls" (DE p. 337): Certamen is one of them.
        ("spell_despair_of_the_quivering_manacles", -1, 0),
        # Spoken casting only, and a botch die (HP p. 84; DE p. 337).
        ("spell_befuddled_speaker", 0, 1),
        ("spell_curse_of_the_unruly_tongue", 0, 1),
        # Casting Totals only (HP p. 86).
        ("spell_paralysis_of_the_gift", 0, 0),
    ],
)
def test_a_catalog_condition_reaches_certamen_and_botches_by_the_book(
    spell_id: str, certamen_amount: int, botch: int
) -> None:
    effect = next(
        e
        for e in catalog.load_spell_catalog_by_id()[spell_id].effects
        if e.kind == "condition"
    )
    found = {m.applies_to: m.amount for m in effect.modifiers}
    assert found.get("certamen_total", 0) == certamen_amount
    assert found.get("botch_dice", 0) == botch
