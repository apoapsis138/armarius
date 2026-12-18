"""A botched roll's total, wherever a roll is totalled: never above 0,
and a negative modifier stays as the total (DE p. 7), unless the roll's
own book says otherwise."""

from __future__ import annotations

from ars_magica_manager import commands
from ars_magica_manager.forms import covers
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Combatant,
    Disease,
    Fight,
    FightSide,
    Saga,
    Wounds,
)
from ars_magica_manager.rules import (
    body,
    disease,
    disputatio,
    fight,
    harm,
    realm_warping,
    recovery,
    warping,
)
from ars_magica_manager.rules.xp import ability_xp

from .cases import Dice

#: A stress die's first 0, then a 0 on its one botch die.
BOTCH = [0, 0]


def _sturdy() -> Character:
    return Character(
        id="p",
        name="Patient",
        type="grog",
        characteristics=Characteristics(stamina=3),
    )


def test_a_botched_roll_for_an_incapacitating_wound_kills() -> None:
    """DE p. 405: on a roll of 0 or less the character dies; a botch
    totals 0 at most (DE p. 7), whatever their Stamina."""
    patient = _sturdy()
    patient.wounds = Wounds(incapacitated=True)
    state = body.states(patient.wounds)[0]
    rolled = recovery.roll_incapacitated(None, patient, state, Dice(BOTCH))
    assert (rolled.after, patient.wounds.dead) == ("dead", True)


def test_a_botched_wound_recovery_roll_totals_zero() -> None:
    """DE pp. 7, 405: a Light wound's roll, Stamina 3, botched: 0, so the
    wound worsens."""
    patient = _sturdy()
    patient.wounds = Wounds(light=1)
    state = body.states(patient.wounds)[0]
    rolled = recovery.roll_wound(None, patient, state, Dice(BOTCH))
    assert (rolled.total, rolled.after) == (0, "medium")


def test_a_botched_faerie_calling_totals_zero() -> None:
    """RoP: Faerie p. 120 gives the roll and no botch rule, so DE p. 7's
    holds: Perception 3 and a botch total 0, a good Calling from Faerie
    Rank 5 against Warping Score 4."""
    person = Character(
        id="p",
        name="Brigid",
        type="companion",
        characteristics=Characteristics(perception=3),
    )
    person.aging.warping_score = 4
    called = realm_warping.faerie_calling(person, 0, 0, Dice(BOTCH), None, False)
    assert "stress die 0 (botched)" in called.notes[1]
    assert "Faerie Rank of 5 or more" in called.notes[1]


def test_a_botched_disguise_fails_whatever_the_score() -> None:
    """HoH:S p. 87 gives the Disguise roll and no botch rule, so DE p. 7's
    holds: a botch totals 0 and the disguise fails against Ease 9."""
    magus = Character(id="m", name="Carolus", type="magus")
    magus.hermetic.house = covers.TYTALUS
    magus.characteristics = Characteristics(intelligence=3)
    magus.abilities.append(Ability("Guile", "General", xp=105))
    saga = Saga(id="s", name="S", characters=[magus])
    add = covers.ops(magus).add
    assert add is not None
    form = add()
    assert isinstance(form, commands.Form)
    form.apply({"kind": "cover", "name": "Reynard"})
    rolled = covers.disguise_form(saga, magus, rng=Dice(BOTCH))
    assert isinstance(rolled, commands.Form)
    said = rolled.apply({"questioned": False})
    assert said == ["Disguise 0 against 9: the disguise fails."]
    talked = covers.disguise_form(saga, magus, rng=Dice(BOTCH))
    assert isinstance(talked, commands.Form)
    seen = talked.apply({"roll": covers.TALKS, "against": -6})
    assert seen == ["Presence + Guile 0 against -1: they see through it."]


def test_a_botched_statement_in_a_disputatio_goes_unanswered() -> None:
    """A&A p. 104 gives no botch rule for a statement, so DE p. 7's holds:
    Attack 9 and a botch total 0, short of Ease 6."""
    speaker = disputatio.Disputer("Anna", 9, 9, 0, 0, 0)
    held = disputatio.run((speaker, speaker), 1, Dice(BOTCH), ease=6)
    assert held.lines[0].startswith("1. Anna 0: short of 6, unanswered.")


def test_the_roll_against_the_divine_ascent_cannot_botch() -> None:
    """RoP: The Divine p. 63 rolls the Warping's side with a "stress die (no
    botch)": its 0 counts as 0, with no botch dice thrown, so Presence 3 and
    a 3 hold against 2 Warping Points."""
    holy = Character(
        id="h",
        name="Agnes",
        type="companion",
        characteristics=Characteristics(presence=3),
    )
    held = realm_warping.divine_ascent(holy, 2, 0, Dice([3, 0]), None, False)
    assert held.notes[0] == (
        "Divine Ascension: 6 (Presence + Concentration or Meditation) "
        "against 2 (True Faith 0, aura 0)."
    )


def test_botched_twilight_rolls_total_zero() -> None:
    """DE p. 228 gives the avoidance and comprehension rolls their botch
    dice but no total, so DE p. 7's holds: Stamina 3 and Intelligence 3,
    each botched, show 0."""
    magus = Character(
        id="m",
        name="Tiro",
        type="magus",
        characteristics=Characteristics(stamina=3, intelligence=3),
    )
    went = warping.twilight(magus, 2, 0, Dice([*BOTCH, 5, 5, *BOTCH]))
    assert went.notes[0].startswith("Avoiding Twilight: 0 (")
    assert "(0 against" in went.notes[1]


def test_a_botched_roll_against_vituperation_totals_zero() -> None:
    """RoP: The Infernal p. 95 gives the roll one botch die and no total,
    so DE p. 7's holds: Stamina 3 and a botch show 0."""
    infernalist = Character(
        id="i",
        name="Malo",
        type="companion",
        characteristics=Characteristics(stamina=3),
    )
    torn = realm_warping.vituperation(infernalist, 2, 0, Dice(BOTCH), None, False)
    assert torn.notes[0].startswith("Resisting Vituperation: 0 (")


def test_a_botched_recovery_roll_in_crisis_kills() -> None:
    """A&A p. 47 gives no botch rule for Disease Recovery, so DE p. 7's
    holds: a botch totals 0 at most, and in Crisis 0 or less is death."""
    patient = _sturdy()
    record = Disease("Flux", level=disease.CRITICAL, stable=0, improve=9)
    patient.wounds.diseases.append(record)
    said = disease.roll(None, patient, record, 0, Dice(BOTCH))
    assert (said, patient.wounds.dead) == (
        "Flux, in Crisis: 0, the terminal stage: dies.",
        True,
    )


def test_a_botched_disease_avoidance_totals_zero() -> None:
    """A&A p. 46: a botch catches the disease a stage worse, and its total
    is 0 at most (DE p. 7), not Stamina 3."""
    patient = _sturdy()
    values = {"name": "Flux", "level": "Minor", "stable": 3, "improve": 9}
    caught = harm.catch_disease(None, patient, values, Dice(BOTCH))
    assert "Disease Avoidance 0 against 3" in caught.lines[0]


def test_a_botched_bruise_recovery_totals_zero() -> None:
    """Lords of Men p. 131 gives no botch rule for a bruise's Recovery roll,
    so DE p. 7's holds."""
    patient = _sturdy()
    patient.wounds.bruises = {"light": 1}
    assert harm.roll_bruises(None, patient, Dice(BOTCH)) == ["Light Bruise holds (0)"]


def _charged(dexterity: int, ride: int) -> list[str]:
    rider = Character(
        id="c",
        name="Clara",
        type="companion",
        characteristics=Characteristics(dexterity=dexterity),
        abilities=[Ability("Ride", xp=ability_xp(ride))],
    )
    mounted = Combatant("Clara", "character", rider.id, mounted=True)
    fought = Fight(
        "Joust",
        sides=[
            FightSide("A", combatants=[Combatant("Knight")]),
            FightSide("B", combatants=[mounted]),
        ],
    )
    saga = Saga(id="s", name="S", characters=[rider], fights=[fought])
    unit = fight.units(saga, fought)[mounted.id]
    return fight.shock_of_the_charge(
        saga, fight.Blow("Charge", horse_size=5), unit, 3, Dice(BOTCH)
    )


def test_a_botched_roll_against_the_shock_of_a_charge_totals_zero() -> None:
    """Lords of Men p. 127 gives no botch rule for resisting a charge, so
    DE p. 7's holds: Dexterity 2 + Ride 5 and a botch total 0."""
    told = _charged(2, 5)
    assert told[0].startswith("Shock of the charge: Clara 7 + stress die = 0 against 8")


def test_a_botch_keeps_a_negative_modifier_as_its_total() -> None:
    """DE p. 7: a botch's total is the modifiers when they are below 0, so
    Dexterity -3 and no Ride, botched, total -3, not 0."""
    told = _charged(-3, 0)
    assert told[0].startswith("Shock of the charge: Clara -3 + stress die = -3 against")
