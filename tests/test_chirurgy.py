"""Art & Academe's chirurgy under its medicine option (pp. 59-62): first aid
and palliative care in the Wound Recovery Total, the First Aid roll,
surgery on a disease and surgical intervention, through Recovery Roll."""

from __future__ import annotations

import random

import pytest
from support import everything_saga

from ars_magica_manager import aging_due, health
from ars_magica_manager.commands import Confirm, Form, Refuse
from ars_magica_manager.models import (
    Ability,
    Background,
    Character,
    Characteristics,
    Condition,
    Disease,
    Modifier,
    Wounds,
    WoundState,
)
from ars_magica_manager.rules import (
    body,
    chirurgy,
    conditions,
    dice,
    disease,
    harm,
    recovery,
    roll_engine,
)
from ars_magica_manager.rules.roll_engine import RollContext
from ars_magica_manager.rules.xp import ability_xp


def _die(*values: int):
    """A stress die that shows `values` in turn (0 a botch)."""
    shown = list(values)

    def stress(rng, botch_dice=1, *, saga=None):
        value = shown.pop(0)
        if value == 0:
            return dice.DieResult(0, (0,), botch_faces=(0,) * max(botch_dice, 1))
        return dice.DieResult(value, (value % 10,))

    return stress


def _saga(on: bool = True):
    saga = everything_saga()
    saga.rule_options = {disease.OPTION: on}
    return saga


def _person(id: str, name: str, chirurgy_score: int = 0, specialty=None, **kw):
    abilities = (
        [Ability("Chirurgy", xp=ability_xp(chirurgy_score), specialty=specialty)]
        if chirurgy_score
        else []
    )
    return Character(
        id=id,
        name=name,
        type="companion",
        covenant_id="cov1",
        abilities=abilities,
        **kw,
    )


def _labels(total):
    return {line.label: line.amount for line in total.lines}


def test_the_surgery_roll_runs_on_the_roll_engine():
    """A&A p. 61: Surgery is "Dexterity + Chirurgy + Recovery Modifiers +
    stress die"."""
    patient = _person("p", "Halfgrim")
    medic = _person("m", "Medicus", 3, characteristics=Characteristics(dexterity=2))
    found = roll_engine.run(
        chirurgy.SURGERY_ROLL,
        RollContext(roller=patient),
        chirurgy.Tending(medic, chirurgy.SURGERY, chirurgy.SURGERY_SOURCE),
    )
    assert _labels(found) == {"Dexterity (Medicus)": 2, "Chirurgy": 3}
    assert found.total == 5


def test_half_rounds_up():
    assert [chirurgy.half(n) for n in (0, 1, 2, 3, 5)] == [0, 1, 1, 2, 3]


def test_without_the_option_the_medic_gives_his_whole_chirurgy():
    saga = _saga(on=False)
    patient = _person("p", "Halfgrim", wounds=Wounds(light=1))
    saga.characters += [patient, _person("m", "Medicus", 5)]
    found = _labels(recovery.total(saga, patient, WoundState("light")))
    assert found["Chirurgy (Medicus)"] == 5


def test_palliative_care_gives_half_and_first_aid_the_other_half_capped():
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(light=1))
    saga.characters += [patient, _person("m", "Medicus", 5)]
    # Palliative care alone: half of 5, rounded up.
    found = _labels(recovery.total(saga, patient, WoundState("light")))
    assert found == {"Stamina": 0, "Palliative care (Medicus)": 3}
    # A grog's first aid (Chirurgy 2): +1 more, the book's example.
    found = _labels(recovery.total(saga, patient, WoundState("light", first_aid=2)))
    assert found["First aid"] == 1 and found["Palliative care (Medicus)"] == 3
    # The medicus's own first aid: +3 + 3 is capped at his Chirurgy, 5.
    found = _labels(recovery.total(saga, patient, WoundState("light", first_aid=5)))
    assert found["First aid"] + found["Palliative care (Medicus)"] == 5
    # A disease's wound still takes the physician's Medicine.
    assert "First aid" not in _labels(
        recovery.total(saga, patient, WoundState("light", "disease", first_aid=5))
    )


def test_a_specialty_counts_for_its_use():
    nurse = _person("n", "Nurse", 3, specialty="palliative care")
    assert chirurgy.chirurgy(nurse, chirurgy.PALLIATIVE) == 4
    assert chirurgy.chirurgy(nurse, chirurgy.SURGERY) == 3


def test_a_chirurgeon_on_himself_without_instruments_takes_six_off():
    """A&A p. 54's Recovery Modifiers: "No chirurgical instruments (Chirurgy
    rolls only) -3" and "Chirurgy or Medicine performed on self -3", each
    an extra botch die."""
    medic = _person("m", "Medicus", 4, characteristics=Characteristics(dexterity=1))
    alone = chirurgy.Tending(
        medic, chirurgy.FIRST_AID, chirurgy.FIRST_AID_SOURCE, instruments=False
    )
    found = roll_engine.run(chirurgy.FIRST_AID_ROLL, RollContext(roller=medic), alone)
    assert _labels(found) == {
        "Dexterity (Medicus)": 1,
        "Chirurgy": 4,
        "No chirurgical instruments": -3,
        "Chirurgy or Medicine performed on self": -3,
    }
    assert chirurgy.botch_dice(medic, alone) == 3
    patient = _person("p", "Halfgrim")
    helped = chirurgy.Tending(medic, chirurgy.FIRST_AID, chirurgy.FIRST_AID_SOURCE)
    found = roll_engine.run(
        chirurgy.FIRST_AID_ROLL, RollContext(roller=patient), helped
    )
    assert _labels(found) == {"Dexterity (Medicus)": 1, "Chirurgy": 4}
    assert chirurgy.botch_dice(patient, helped) == 1


def test_no_medicinal_herbs_is_a_botch_die_on_medicine_rolls_only(monkeypatch):
    """A&A p. 54: "No medicinal herbs (Medicine rolls only) -3"."""
    patient = _person("p", "Halfgrim", wounds=Wounds(conditions=["no_herbs", "active"]))
    assert disease.botch_dice(patient, medicine=True) == 3
    assert disease.botch_dice(patient, medicine=False) == 2
    tending = chirurgy.Tending(
        _person("m", "Medicus", 4), chirurgy.SURGERY, chirurgy.SURGERY_SOURCE
    )
    assert chirurgy.botch_dice(patient, tending) == 2
    seen: list[int] = []

    def capture(rng, botch_dice=1, *, saga=None):
        seen.append(botch_dice)
        return dice.DieResult(5, (5,))

    monkeypatch.setattr(dice, "stress_die", capture)
    recovery.roll_wound(
        _saga(), patient, WoundState("light", "injury"), random.Random()
    )
    recovery.roll_wound(
        _saga(), patient, WoundState("light", "disease"), random.Random()
    )
    patient.wounds.bruises = {"light": 1}
    harm.roll_bruises(_saga(), patient, random.Random())
    assert seen == [2, 3, 2]


def test_recovery_form_wires_no_instruments_tick(monkeypatch):
    """A&A p. 54: Recovery Roll offers "No chirurgical instruments (-3)" and
    subtracts 3 from the First Aid roll when ticked."""
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(light=1))
    medic = _person("m", "Medicus", 4, characteristics=Characteristics(dexterity=1))
    saga.characters += [patient, medic]
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    tick = next(f for f in form.fields() if f.key == "no_instruments")
    assert tick.label == "No chirurgical instruments (-3)" and not tick.value
    monkeypatch.setattr(dice, "stress_die", _die(7))
    # Dex 1 + Chirurgy 4 - 3 (no instruments) + die 7 = 9 against 10 -> failure.
    shown = form.apply(
        {"which": "first aid", "chirurgeon": "m", "no_instruments": True, "aid": 0}
    )
    assert isinstance(shown, Confirm) and "9 against 10, a failure" in shown.question


def test_a_botched_first_aid_provokes_a_recovery_roll_that_may_improve(
    monkeypatch,
):
    """A&A p. 61: "A botched First Aid roll provokes an immediate Wound
    Recovery roll": an ordinary one, not the roll for doing too much."""
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(light=1))
    saga.characters += [patient, _person("g", "Grog", 2)]
    monkeypatch.setattr(dice, "stress_die", _die(0, 10))
    shown = health.recovery_form(saga, patient).apply(
        {"which": "first aid", "chirurgeon": "g", "aid": 0}
    )
    assert "Light wound heals" in shown.question


def test_first_aid_helps_the_next_wound_recovery_roll_only(monkeypatch):
    """A&A p. 61: half the chirurgeon's Chirurgy "to his subsequent Wound
    Recovery roll"; the roll after it has none."""
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(light=1))
    saga.characters.append(patient)
    cut = body.states(patient.wounds)[0]
    body.give_first_aid(cut, 5)
    monkeypatch.setattr(dice, "stress_die", _die(5, 5))
    first = recovery.roll_wound(saga, patient, cut, random.Random())
    assert {line.label: line.amount for line in first.lines}["First aid"] == 3
    second = recovery.roll_wound(saga, patient, cut, random.Random())
    assert "First aid" not in {line.label for line in second.lines}
    assert cut.first_aid == 0


def test_first_aid_through_recovery_roll(monkeypatch):
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(light=1, medium=1))
    grog = _person("g", "Grog", 2, characteristics=Characteristics(dexterity=1))
    saga.characters += [patient, grog]
    monkeypatch.setattr(dice, "stress_die", _die(9))
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    keys = [f.key for f in form.fields()]
    assert "chirurgeon" in keys and "intervene" in keys
    shown = form.apply({"which": "first aid", "chirurgeon": "g", "aid": 0})
    assert isinstance(shown, Confirm)
    # Dexterity 1 + Chirurgy 2 + 9 = 12 against the Medium's 12.
    assert "12 against 12, a success" in shown.question
    assert not any(s.first_aid for s in patient.wounds.states)  # not yet
    shown.apply()
    assert all(s.first_aid == 2 for s in body.states(patient.wounds))
    assert patient.diary[-1].name == "First aid"


def test_a_botched_first_aid_gives_no_bonus_and_an_immediate_roll(monkeypatch):
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(light=1))
    saga.characters += [patient, _person("g", "Grog", 2)]
    monkeypatch.setattr(dice, "stress_die", _die(0, 0, 1))
    found = body.states(patient.wounds)
    rolled, _ = chirurgy.first_aid(
        saga, patient, saga.character("g"), 10, found, random.Random()
    )
    assert rolled is not None and rolled.botched
    assert not any(s.first_aid for s in found)
    shown = health.recovery_form(saga, patient).apply(
        {"which": "first aid", "chirurgeon": "g", "aid": 0}
    )
    assert "Light wound" in shown.question  # the Recovery roll it provoked


def test_surgery_on_a_disease(monkeypatch):
    saga = _saga()
    sick = Disease(
        "Anal Fistula",
        level="Serious",
        first_level="Minor",
        severity=5,
        stable=4,
        improve=10,
        interval="month",
    )
    patient = _person("p", "Patient", wounds=Wounds(diseases=[sick]))
    surgeon = _person("s", "Surgeon", 4, characteristics=Characteristics(dexterity=2))
    saga.characters += [patient, surgeon]
    form = health.recovery_form(saga, patient)
    values = {
        "which": "surgery",
        "chirurgeon": "s",
        "disease": "Anal Fistula",
        "procedure": "Phlebotomy",
        "aid": 0,
    }
    # Severity 8 now: too much for phlebotomy alone.
    assert "Severity 5 or less" in (form.validate(values) or "")
    values["procedure"] = "Removing a gall stone or fistula"
    assert form.validate(values) is None
    monkeypatch.setattr(dice, "stress_die", _die(3))
    shown = form.apply(values)
    shown.apply()
    record = patient.wounds.diseases[0]
    assert record.level == "Minor" and record.surgery == 3
    assert patient.wounds.medium == 1  # the surgery's own wound
    lines = _labels(disease.recovery_total(saga, patient, record, 0))
    assert lines["Surgery"] == 3
    monkeypatch.setattr(dice, "stress_die", _die(5))
    disease.roll(saga, patient, record, 0, random.Random())
    assert record.surgery == 0  # the next roll only


def test_surgery_only_helps_diseases_whose_description_allows_it():
    """A&A p. 61: "Not all diseases are amenable to surgical intervention;
    the descriptions of diseases above indicate whether surgery can assist."
    Phlebotomy, cautery and cupping help any trivial disease (Severity 5 or
    less)."""
    ague = disease.from_def(disease.CATALOG_BY_NAME["The Ague"])
    assert "doesn't allow surgery" in (
        chirurgy.surgery_problem(ague, "Trepanation") or ""
    )
    stones = disease.from_def(disease.CATALOG_BY_NAME["Stones"])
    assert chirurgy.surgery_problem(stones, "Removing a gall stone or fistula") is None
    coryza = disease.from_def(disease.CATALOG_BY_NAME["Coryza"])  # Severity 4
    assert chirurgy.surgery_problem(coryza, "Phlebotomy") is None
    assert "doesn't allow surgery" in (
        chirurgy.surgery_problem(coryza, "Trepanation") or ""
    )
    custom = Disease("Marsh Fever", level="Serious", severity=9)
    assert chirurgy.surgery_problem(custom, "Trepanation") is None


def test_surgery_never_worsens_an_improved_disease(monkeypatch):
    """A&A p. 61: "On a success, the disease returns to its starting Severity
    (if it had worsened)." """
    saga = _saga()
    stones = Disease(
        "Stones",
        level="Minor",
        first_level="Serious",
        severity=11,
        stable=9,
        improve=15,
        interval="week",
    )
    patient = _person("p", "Patient", wounds=Wounds(diseases=[stones]))
    surgeon = _person("s", "Surgeon", 5, characteristics=Characteristics(dexterity=2))
    saga.characters += [patient, surgeon]
    monkeypatch.setattr(dice, "stress_die", _die(5))
    done = chirurgy.surgery(
        saga,
        patient,
        surgeon,
        stones,
        "Removing a gall stone or fistula",
        random.Random(),
    )
    assert done.rolled.success
    assert stones.level == "Minor" and stones.surgery == 3
    assert "back to" not in done.lines[0]


def test_a_failed_surgery_still_wounds_and_a_botch_wounds_worse(monkeypatch):
    saga = _saga()
    patient = _person(
        "p", "Patient", wounds=Wounds(diseases=[Disease("Quinsy", severity=6)])
    )
    saga.characters += [patient, _person("s", "Surgeon", 1)]
    record = patient.wounds.diseases[0]
    monkeypatch.setattr(dice, "stress_die", _die(2))
    done = chirurgy.surgery(
        saga,
        patient,
        saga.character("s"),
        record,
        "Removing a rotten tooth",
        random.Random(),
    )
    assert not done.rolled.success and done.wound == "light"
    monkeypatch.setattr(dice, "stress_die", _die(0))
    done = chirurgy.surgery(
        saga, patient, saga.character("s"), record, "Phlebotomy", random.Random()
    )
    assert done.rolled.botched and done.wound == "light"  # a Fatigue level, worse


def test_surgical_intervention_holds_a_failing_wound(monkeypatch):
    saga = _saga()
    patient = _person(
        "p", "Halfgrim", wounds=Wounds(medium=1), background=Background(year_born=1190)
    )
    surgeon = _person("s", "Surgeon", 5, characteristics=Characteristics(dexterity=2))
    saga.characters += [patient, surgeon]
    # The Recovery roll fails (Palliative +3, die 1: 4 < 6); the surgery
    # roll is 2 + 5 + 3 = 10 against 9.
    monkeypatch.setattr(dice, "stress_die", _die(1, 3))
    shown = health.recovery_form(saga, patient).apply(
        {"which": "all", "intervene": True, "location": "head", "chirurgeon": "s"}
    )
    assert "the wound holds instead" in shown.question
    assert "Two Aging Points" in shown.question
    shown.apply()
    found = body.states(patient.wounds)
    assert [(s.severity, s.bonus) for s in found] == [("medium", 3)]
    assert len(patient.aging.aging_due) == 2
    assert "(suggested: Intelligence)" in patient.aging.aging_due[0]


def test_the_characteristic_hurt_is_asked_by_the_place(monkeypatch):
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(medium=1))
    saga.characters += [patient, _person("s", "Surgeon", 5)]
    fields = {f.key: f for f in health.recovery_fields(patient, saga)}
    limbs = fields["characteristic_limbs"]
    assert limbs.label == "Characteristic hurt"
    assert [v for _, v in limbs.options or []] == ["dexterity", "quickness"]
    assert limbs.placeholder == "(the storyguide picks, by the place)"
    assert "(A&A p. 62)" in limbs.hint
    shown = {"which": "all", "intervene": True, "location": "limbs"}
    assert limbs.show_if is not None and limbs.show_if(shown)
    assert not limbs.show_if({**shown, "location": "head"})
    assert not limbs.show_if({**shown, "intervene": False})


@pytest.mark.parametrize(
    ("chosen", "suggested"), [("presence", "Presence"), ("strength", "Intelligence")]
)
def test_the_characteristic_hurt_takes_the_aging_points(monkeypatch, chosen, suggested):
    """A Characteristic the place doesn't hold falls back to its first."""
    saga = _saga()
    patient = _person(
        "p", "Halfgrim", wounds=Wounds(medium=1), background=Background(year_born=1190)
    )
    surgeon = _person("s", "Surgeon", 5, characteristics=Characteristics(dexterity=2))
    saga.characters += [patient, surgeon]
    monkeypatch.setattr(dice, "stress_die", _die(1, 3))
    health.recovery_form(saga, patient).apply(
        {
            "which": "all",
            "intervene": True,
            "location": "head",
            "characteristic_head": chosen,
            "chirurgeon": "s",
        }
    ).apply()
    assert len(patient.aging.aging_due) == 2
    assert all(f"(suggested: {suggested})" in p for p in patient.aging.aging_due)


def test_a_surgery_s_aging_point_cites_its_page():
    person = _person("p", "Halfgrim")
    person.aging.aging_due = [
        f"{chirurgy.INTERVENTION_POINT} on the head, Winter 1220 (suggested: Presence)"
    ]
    [field] = aging_due.fields([person])
    assert "(Art & Academe p. 62)" in field.hint


def test_a_botched_intervention_worsens_two_steps(monkeypatch):
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(heavy=1))
    saga.characters += [patient, _person("s", "Surgeon", 1)]
    monkeypatch.setattr(dice, "stress_die", _die(1, 0))
    lines = recovery.roll_now(
        saga, patient, random.Random(), surgeon=chirurgy.Surgeon(saga.character("s"))
    )
    assert patient.wounds.dead
    assert "botched" in lines[-1] and "Minor Flaw" in lines[-1]
    assert _died(patient, saga) == [
        (saga.current_year, saga.current_season, "A botched surgical intervention")
    ]


def _died(patient, saga):
    return [(e.year, e.season, e.details) for e in patient.diary if e.name == "Died"]


@pytest.mark.parametrize(
    "surgery, dead, count, crisis", [(3, False, 2, 1), (0, True, 0, 0)]
)
def test_one_intervention_answers_a_shared_incapacitation_roll(
    monkeypatch, surgery, dead, count, crisis
):
    saga = _saga()
    patient = _person("p", "Halfgrim")
    surgeon = _person("s", "Surgeon", 5, characteristics=Characteristics(dexterity=2))
    saga.characters += [patient, surgeon]
    body.add_wounds(patient.wounds, heavy=0, incapacitating=2)
    patient.wounds.crisis = 1
    monkeypatch.setattr(dice, "stress_die", _die(1, surgery))
    lines = recovery.roll_now(
        saga, patient, random.Random(), surgeon=chirurgy.Surgeon(surgeon)
    )
    assert (
        patient.wounds.dead,
        patient.wounds.incapacitating,
        patient.wounds.crisis,
    ) == (dead, count, crisis)
    assert sum("Major Flaw" in line for line in recovery.texts(lines)) == 1
    # A patient left dead has the dated entry; one the surgeon saved has none.
    assert [d for _, _, d in _died(patient, saga)] == (
        ["A botched surgical intervention"] if dead else []
    )


@pytest.mark.parametrize("book_live", [False, True])
@pytest.mark.parametrize("aid_first", [False, True])
def test_first_aid_contributes_once_to_the_shared_roll(
    monkeypatch, book_live, aid_first
):
    saga = _saga()
    saga.books_in_play = ["A&A"] if book_live else []
    patient = _person("p", "Halfgrim")
    saga.characters.append(patient)
    aid = (5, 3) if aid_first else (3, 5)
    body.set_states(
        patient.wounds, [WoundState("incapacitating", first_aid=n) for n in aid]
    )
    monkeypatch.setattr(dice, "stress_die", _die(6))
    [rolled] = recovery.roll_now(saga, patient, random.Random())
    assert isinstance(rolled, recovery.Roll)
    assert rolled.total == (9 if book_live else 6)
    assert patient.wounds.heavy == (2 if book_live else 0)
    if book_live:
        assert all(not state.first_aid for state in body.states(patient.wounds))


def test_switching_off_art_and_academe_before_recovery_prevents_intervention(
    monkeypatch,
):
    saga = _saga()
    patient = _person("p", "Halfgrim")
    surgeon = _person("s", "Surgeon", 5)
    saga.characters += [patient, surgeon]
    body.add_wounds(patient.wounds, heavy=0, incapacitating=2)
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    saga.content_only = ["A&A"]
    monkeypatch.setattr(dice, "stress_die", _die(1))
    shown = form.apply({"which": "all", "intervene": True, "chirurgeon": "s"})
    assert isinstance(shown, Confirm)
    assert "Major Flaw" not in shown.question
    shown.apply()
    assert (patient.wounds.incapacitating, patient.wounds.crisis) == (2, 1)


@pytest.mark.parametrize("book", ["In play", "Content only", "Out of play"])
def test_saved_recovery_conditions_need_art_and_academe(monkeypatch, book):
    saga = _saga()
    saga.content_only = ["A&A"] if book == "Content only" else []
    saga.books_in_play = ["A&A"] if book != "Out of play" else []
    patient = _person("p", "Halfgrim", wounds=Wounds(conditions=["poor_living"]))
    saga.characters.append(patient)
    body.add_wounds(patient.wounds, heavy=0, incapacitating=2)
    seen = []

    def stress(rng, botch_dice=1, *, saga=None):
        seen.append(botch_dice)
        return dice.DieResult(9, (9,))

    monkeypatch.setattr(dice, "stress_die", stress)
    [rolled] = recovery.roll_now(saga, patient, random.Random())
    assert isinstance(rolled, recovery.Roll)
    expected = (8, 2, 0) if book == "In play" else (9, 1, 2)
    assert (rolled.total, *seen, patient.wounds.heavy) == expected


@pytest.mark.parametrize("which", [health.FIRST_AID, health.SURGERY])
def test_stale_chirurgy_actions_are_refused_before_rolling(monkeypatch, which):
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(incapacitating=2))
    surgeon = _person("s", "Surgeon", 5)
    saga.characters += [patient, surgeon]
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    saga.content_only = ["A&A"]
    monkeypatch.setattr(dice, "stress_die", _die())
    values = {"which": which, "chirurgeon": "s", "aid": 3}
    assert "Art & Academe" in (form.validate(values) or "")
    assert isinstance(form.apply(values), Refuse)
    assert (patient.wounds.incapacitating, patient.wounds.aid) == (2, 0)


def test_supplied_surgeon_needs_art_and_academe(monkeypatch):
    saga = _saga()
    saga.books_in_play = []
    patient = _person("p", "Halfgrim", wounds=Wounds(incapacitating=2))
    surgeon = _person("s", "Surgeon", 5)
    saga.characters += [patient, surgeon]
    monkeypatch.setattr(dice, "stress_die", _die(1))
    [rolled] = recovery.roll_now(
        saga, patient, random.Random(), surgeon=chirurgy.Surgeon(surgeon)
    )
    assert isinstance(rolled, recovery.Roll)
    assert (patient.wounds.incapacitating, patient.wounds.crisis) == (2, 1)


def test_a_light_wound_s_intervention_makes_an_aging_roll(monkeypatch):
    saga = _saga()
    patient = _person(
        "p", "Halfgrim", wounds=Wounds(light=1), background=Background(year_born=1190)
    )
    saga.characters += [patient, _person("s", "Surgeon", 5)]
    # Recovery botches (3 < 4), surgery 5 + 4 = 9, then the aging die.
    monkeypatch.setattr(dice, "stress_die", _die(0, 4, 1))
    shown = health.recovery_form(saga, patient).apply(
        {"which": "all", "intervene": True, "location": "limbs", "chirurgeon": "s"}
    )
    shown.apply()
    assert any(e.name.startswith("Aging (surgery)") for e in patient.diary)


def test_chirurgeons_are_the_living_with_chirurgy_most_skilled_first():
    saga = _saga()
    patient = _person("p", "Halfgrim", 3)
    peer = _person("q", "Peer", 3)
    best = _person("b", "Best", 5)
    novice = _person("n", "Novice", 1)
    dead = _person("d", "Dead", 6)
    dead.wounds.dead = True
    saga.characters += [patient, _person("x", "Unskilled"), novice, peer, best, dead]
    found = chirurgy.chirurgeons(saga, patient)
    assert [c.name for c in found] == ["Best", "Peer", "Halfgrim", "Novice"]


@pytest.mark.parametrize(
    ("severity", "location", "said"),
    [
        (
            "heavy",
            "head",
            "A Minor Flaw fitting the head: Disfigured, Missing Eye or Missing Ear.",
        ),
        (
            "incapacitating",
            "torso",
            "A Major Flaw fitting the torso: Crippled or Enfeebled.",
        ),
        (
            "medium",
            "limbs",
            "Two Aging Points in a Characteristic fitting the limbs (Dexterity, Quickness)",
        ),
    ],
)
def test_an_intervention_s_consequence_names_the_place_s_list(severity, location, said):
    assert chirurgy.Consequence(severity, location).text().startswith(said)


def test_magical_aid_held_now_counts_on_the_first_aid_roll():
    saga = _saga()
    patient = _person("p", "Halfgrim")
    patient.conditions = [
        Condition(
            name="Aid",
            duration="Diameter",
            modifiers=[Modifier(conditions.MAGICAL_AID, amount=5)],
        )
    ]
    medic = _person("m", "Medicus", 3)
    found = _labels(chirurgy.first_aid_total(saga, patient, medic))
    assert found["Magical aid"] == 5


@pytest.mark.parametrize(
    "state",
    [WoundState("light", "disease"), WoundState("light", first_aid=3)],
    ids=["disease", "already tended"],
)
def test_first_aid_tends_only_injuries_not_yet_tended(state):
    medic = _person("m", "Medicus", 5)
    before = state.first_aid
    _, lines = chirurgy.first_aid(
        None, _person("p", "Halfgrim"), medic, None, [state], random.Random()
    )
    assert state.first_aid == before
    assert lines == ["No injury left without first aid: no further bonus."]


def test_a_patient_without_a_covenant_has_no_nurse():
    saga = _saga()
    patient = _person("p", "Halfgrim", wounds=Wounds(light=1))
    patient.covenant_id = None
    nurse = _person("n", "Nurse", 5)
    nurse.covenant_id = None
    saga.characters += [patient, nurse]
    found = _labels(recovery.total(saga, patient, WoundState("light")))
    assert not any(label.startswith("Palliative") for label in found)
