"""The body's named changes (rules.body): the only code that changes a
character's wounds, a disease's place among them, bruises and the crisis
of an Incapacitating wound (DE pp. 404-407)."""

from __future__ import annotations

import pytest

from ars_magica_manager.models import Disease, Wounds, WoundState
from ars_magica_manager.rules import body


def test_a_wound_taken_then_healed_leaves_the_body_as_it_was():
    wounds = Wounds(light=1, states=[WoundState("light", "disease", 3)])
    body.add_wound(wounds, "heavy", "poison")
    assert wounds.heavy == 1
    assert [(s.severity, s.source) for s in body.states(wounds)] == [
        ("light", "disease"),
        ("heavy", "poison"),
    ]
    body.heal_wound(wounds, "heavy")
    assert wounds.heavy == 0
    assert [(s.severity, s.bonus) for s in body.states(wounds)] == [("light", 3)]


def test_healing_takes_a_plain_wound_before_one_whose_recovery_is_under_way():
    wounds = Wounds(light=2, states=[WoundState("light", "disease", 3)])
    body.heal_wound(wounds, "light")
    assert [(s.source, s.bonus) for s in body.states(wounds)] == [("disease", 3)]


def test_no_wound_of_a_severity_or_source_the_book_lacks():
    with pytest.raises(ValueError):
        body.add_wound(Wounds(), "grievous")
    with pytest.raises(ValueError):
        body.add_wound(Wounds(), "light", "boredom")


def test_the_crisis_of_an_incapacitating_wound_worsens_then_ends():
    """Each roll that neither kills nor improves: a further -1 (DE p. 405)."""
    wounds = Wounds(incapacitated=True)
    body.worsen_crisis(wounds)
    body.worsen_crisis(wounds)
    assert wounds.crisis == 2
    body.end_crisis(wounds)
    assert wounds.crisis == 0
    body.set_crisis(wounds, 4)
    assert wounds.crisis == 4


def test_death_marked_then_cleared_and_a_surgeon_bringing_them_back():
    """A successful surgical intervention: back to an Incapacitating wound
    at its crisis so far (Art & Academe p. 62)."""
    wounds = Wounds(incapacitated=True, crisis=1)
    body.add_wound(wounds, "dead")
    assert wounds.dead
    body.heal_wound(wounds, "dead")
    assert not wounds.dead
    body.die(wounds)
    body.revive(wounds, crisis=3)
    assert not wounds.dead and wounds.crisis == 3


def test_heavy_wounds_and_an_incapacitating_one_from_twilight():
    wounds = Wounds(heavy=1)
    body.add_wounds(wounds, heavy=2, incapacitated=True)
    assert wounds.heavy == 3 and wounds.incapacitated
    body.add_wounds(wounds, heavy=0, incapacitated=True)
    assert wounds.heavy == 3 and wounds.incapacitated


def test_a_disease_is_caught_and_dropped_once_cured():
    wounds = Wounds()
    cough = Disease("Coryza", "Minor")
    fever = Disease("Ague", "Serious")
    body.add_disease(wounds, cough)
    body.add_disease(wounds, fever)
    cough.level = ""
    body.drop_cured(wounds)
    assert wounds.diseases == [fever]


def test_a_bruise_taken_spent_and_taken_back():
    """Bruises and the count of those whose residual wound is already left
    (Lords of Men pp. 131-132)."""
    wounds = Wounds()
    body.add_bruise(wounds, "heavy")
    body.add_bruise(wounds, "heavy", spent=True)
    assert wounds.bruises == {"heavy": 2} and wounds.spent_bruises == {"heavy": 1}
    body.take_bruise(wounds, "heavy", spent=True)
    assert wounds.bruises == {"heavy": 1} and wounds.spent_bruises == {}
    body.take_bruise(wounds, "heavy")
    assert wounds.bruises == {}


def test_bruises_clear_away_with_what_they_spent():
    """Bruises heal within hours (Lords of Men pp. 131-132)."""
    wounds = Wounds(bruises={"light": 2}, spent_bruises={"light": 1})
    body.clear_bruises(wounds)
    assert wounds.bruises == {} and wounds.spent_bruises == {}


def test_magical_aid_is_set_then_changed_for_the_recovery_rolls():
    """Magical aid to every Recovery roll (DE p. 405)."""
    wounds = Wounds()
    body.set_aid(wounds, 9)
    assert wounds.aid == 9
    body.set_aid(wounds, 0)
    assert wounds.aid == 0
