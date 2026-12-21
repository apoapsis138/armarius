"""What rules.harm promises its callers beyond the books: blank form
fields, the Take Harm list, bruises taken back, and the disease a troupe
types in."""

from __future__ import annotations

from ars_magica_manager.models import (
    ArtScore,
    Character,
    Characteristics,
    Saga,
    Wounds,
)
from ars_magica_manager.rules import disease, harm
from ars_magica_manager.rules.xp import art_xp
from tests.rules_books.cases import Dice, magus


def _person(stamina: int = 0) -> Character:
    return Character(
        id="p",
        name="Pia",
        type="companion",
        characteristics=Characteristics(stamina=stamina),
    )


def test_an_ease_of_0_is_checked_as_0():
    done = harm.HARMS[harm.POISON](
        None, _person(), {"ease": 0, "wound": "light"}, Dice([5])
    )
    assert done.lines[0] == "Stamina check 5 against 0"


def test_a_resident_disease_is_named_or_called_a_disease():
    resident = {"ease": None, "wound": "medium"}
    named = harm.HARMS[harm.DISEASE](
        None, _person(), {**resident, "disease": "Worms"}, Dice()
    )
    unnamed = harm.HARMS[harm.DISEASE](None, _person(), resident, Dice())
    assert (named.lines[0], unnamed.lines[0]) == ("Worms", "A disease")


def test_armour_counts_unless_unticked_or_under_deep_lava():
    assert harm.armour_counts({})
    assert harm.armour_counts({"preset": harm.LAVA})
    assert not harm.armour_counts({"preset": harm.LAVA, "coverage": 3})


def test_a_blank_bonus_is_0_and_a_blank_coverage_1():
    pia = _person(stamina=3)
    assert harm.injury(None, pia, {}, Dice([5, 2])).lines[0] == (
        "Damage 5 against Soak 5"
    )
    assert harm.bruise(None, pia, {}, Dice([5, 2])).lines[0] == (
        "Damage 5 against Soak 5"
    )


def test_a_blank_period_count_is_one_period():
    done = harm.deprivation(None, _person(), {"kind": "air"}, Dice([9]))
    assert done.lines == ["Period 1: 9 against 3, holds out."]


def test_bruises_are_offered_only_with_their_option():
    plain = [harm.INJURY, harm.POISON, harm.DISEASE, harm.DEPRIVATION]
    assert harm.kinds(None) == plain
    bruising = Saga(id="s", name="S", rule_options={"bruises": True})
    assert harm.kinds(bruising) == [*plain, harm.BRUISE]


def test_bruise_counts_lists_the_held_severities_lightest_first():
    wounds = Wounds(bruises={"heavy": 2, "light": 1})
    assert harm.bruise_counts(wounds) == [("light", 1), ("heavy", 2)]


def test_taking_back_a_bruise_that_is_gone_does_nothing():
    wounds = Wounds()
    harm.remove_bruise(wounds, "heavy")
    assert (wounds.bruises, wounds.spent_bruises) == ({}, {})


def test_taking_back_a_bruise_none_of_whose_kind_is_spent():
    wounds = Wounds(bruises={"heavy": 1})
    harm.remove_bruise(wounds, "heavy")
    assert (wounds.bruises, wounds.spent_bruises) == ({}, {})


def test_taking_back_an_unspent_bruise_leaves_the_spent_count():
    wounds = Wounds(bruises={"heavy": 2}, spent_bruises={"heavy": 1})
    harm.remove_bruise(wounds, "heavy")
    assert (wounds.bruises, wounds.spent_bruises) == ({"heavy": 1}, {"heavy": 1})


def test_taking_back_the_last_spent_bruise_takes_its_spent_mark():
    wounds = Wounds(bruises={"heavy": 1}, spent_bruises={"heavy": 1})
    harm.remove_bruise(wounds, "heavy")
    assert (wounds.bruises, wounds.spent_bruises) == ({}, {})


def test_taking_back_a_wound_or_a_death():
    pia = _person()
    harm.take_wound(pia, "light", crushing=None, when=None)
    harm.take_wound(pia, harm.DEAD, crushing=None, when=None)
    harm.take_back_wound(pia, harm.DEAD)
    assert (pia.wounds.dead, pia.wounds.light) == (False, 1)
    harm.take_back_wound(pia, "light")
    assert pia.wounds.light == 0


def test_a_disease_typed_in_blank_is_a_minor_weekly_disease():
    pia = _person()
    done = harm.catch_disease(None, pia, {}, Dice())
    assert done.lines[0] == "A disease can't be avoided."
    [caught] = pia.wounds.diseases
    assert (caught.name, caught.level, caught.interval) == (
        "A disease",
        "Minor",
        "week",
    )


def test_a_disease_typed_in_keeps_its_fields_and_a_lifelong_one_never_improves():
    typed = {"name": "Marsh fever", "level": "Serious", "interval": "month"}
    pia = _person()
    harm.catch_disease(None, pia, {**typed, "stable": 6, "improve": 12}, Dice([5]))
    harm.catch_disease(
        None, pia, {**typed, "interval": disease.LIFELONG, "improve": 15}, Dice()
    )
    found = [(d.name, d.level, d.interval, d.improve) for d in pia.wounds.diseases]
    assert found == [
        ("Marsh fever", "Serious", "month", 12),
        ("Marsh fever", "Serious", disease.LIFELONG, None),
    ]


ILL_SUITED = (
    "The place is ill-suited to their temperament: worth a roll or two in "
    "their first season there (A&A p. 46)."
)
FEVER = {"name": "Marsh fever", "stable": 6, "improve": 12}


def test_the_ill_suited_note_follows_an_avoided_or_caught_disease():
    avoided = harm.catch_disease(
        None, _person(), {**FEVER, "ill_suited": True}, Dice([6])
    )
    caught = harm.catch_disease(
        None, _person(), {**FEVER, "ill_suited": True}, Dice([5])
    )
    assert avoided.lines == ["Disease Avoidance 6 against 6", "Avoided.", ILL_SUITED]
    assert caught.lines[-1] == ILL_SUITED


def test_without_the_ill_suited_tick_no_note():
    avoided = harm.catch_disease(None, _person(), dict(FEVER), Dice([6]))
    caught = harm.catch_disease(None, _person(), dict(FEVER), Dice([5]))
    assert avoided.lines == ["Disease Avoidance 6 against 6", "Avoided."]
    assert ILL_SUITED not in caught.lines


def test_with_no_saga_a_magus_has_no_aura_to_resist_a_blight():
    bare = magus(arts={})
    harm.catch_disease(
        None, bare, {"aa_disease": disease.CORPUS_PESTILENCE.name}, Dice()
    )
    assert [d.name for d in bare.wounds.diseases] == [disease.CORPUS_PESTILENCE.name]


def test_anyone_with_arts_resists_a_blight_with_them():
    hedge = _person()
    hedge.arts = {"corpus": ArtScore(xp=art_xp(5))}
    done = harm.catch_disease(
        None, hedge, {"aa_disease": disease.CORPUS_PESTILENCE.name}, Dice()
    )
    assert "stops the blight" in done.lines[0]
