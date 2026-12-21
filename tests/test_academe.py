"""Art & Academe: the schoolmen's disputatio (the five totals, the
Virtues and Flaws that change them, the exchanges, the over-exertion
check, More's Disputatio keeping it in both Diaries) and a physician's
regimen."""

import random

from ars_magica_manager import disputations, seasons
from ars_magica_manager.commands import Confirm, Form, Refuse
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Covenant,
    Inhabitant,
    Saga,
    ScoredTrait,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import apothecary, covenfolk, disputatio, medicine
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.sheets import character as cs


def _scholar(id_: str, name: str, *virtues: str, artes=4) -> Character:
    scholar = Character(id=id_, name=name, type="companion")
    scholar.characteristics = Characteristics(
        communication=2, perception=1, intelligence=3, presence=1, stamina=1
    )
    scholar.abilities = [Ability("Artes Liberales", xp=ability_xp(artes))]
    scholar.reputations = [
        ScoredTrait("Good Logician", 2, type="Academic"),
        ScoredTrait("Brave", 4, type="Local"),
    ]
    scholar.virtues_flaws = [VirtueFlawInstance(v) for v in virtues]
    return scholar


def test_a_disputer_s_totals():
    side = disputatio.disputer(_scholar("a", "Odo"), "Artes Liberales", "deliberative")
    assert (side.attack, side.defence, side.intelligence, side.resistance) == (
        6,
        5,
        3,
        3,  # Presence 1 + the Academic Reputation 2, not the Local one
    )
    assert disputatio.levels_lost(8, 3) == 1
    assert disputatio.levels_lost(14, 3) == 3
    assert disputatio.levels_lost(3, 3) == 0


def test_virtues_and_flaws_change_the_totals():
    scholar = _scholar(
        "a",
        "Odo",
        "vf_good_teacher",
        "vf_afflicted_tongue",
        "vf_short_attention_span",
        "vf_piercing_gaze",
        "vf_strong_willed",
        "vf_poor_disputer",
        "vf_aristotelian_training",
    )
    side = disputatio.disputer(scholar, "Artes Liberales", "deliberative")
    # Good Teacher +3 and Afflicted Tongue -2, Aristotelian Training +1;
    # its +1 to Artes Liberales for logic and rhetoric too.
    assert side.attack == 6 + 3 - 2 + 1 + 1
    assert side.defence == 5 - 3 + 1 + 1
    assert (side.weakening, side.resistance, side.die) == (4, 3 + 3 + 1, -3)
    epideictic = disputatio.disputer(scholar, "Artes Liberales", "epideictic")
    assert epideictic.attack == side.attack - 3  # Good Teacher: deliberative only
    magus = _scholar("m", "Bonisagus")
    magus.type = "magus"
    assert (
        disputatio.disputer(magus, "Philosophiae", "epideictic", crowd=True).die == -3
    )
    gentle = _scholar("g", "Gentle", "vf_the_gift", "vf_gentle_gift")
    assert (
        disputatio.disputer(gentle, "Philosophiae", "epideictic", crowd=True).die == 0
    )


def test_a_disputatio_runs_until_the_questions_end_or_a_side_falls():
    strong = disputatio.disputer(
        _scholar("a", "Odo", artes=9), "Artes Liberales", "deliberative"
    )
    weak = disputatio.disputer(
        _scholar("b", "Hugh", artes=0), "Artes Liberales", "deliberative"
    )
    result = disputatio.run((strong, weak), 12, random.Random(3))
    assert result.winner == 0 and result.lost[1] == 5
    assert result.exchanges < 12
    # Statements below the judge's Ease Factor go unanswered.
    short = disputatio.run((weak, weak), 1, random.Random(1), ease=99)
    assert short.lost == [0, 0] and short.winner is None
    assert all("short of 99, unanswered" in line for line in short.lines)


def test_the_over_exertion_check():
    side = disputatio.disputer(_scholar("a", "Odo"), "Artes Liberales", "forensic")
    totals = [disputatio.over_exertion(side, 9, random.Random(n)) for n in range(40)]
    assert all(lost == 0 for total, lost, _die in totals if total >= 9)
    assert any(lost >= 1 for _total, lost, _die in totals)
    # A botch totals no more than 0 (DE p. 7), and costs one level more
    # for each 0 on its botch dice (Art & Academe p. 104).
    botched = [(t, lost, d) for t, lost, d in totals if d.botched]
    assert all(t <= 0 and lost == 1 + d.botches for t, lost, d in botched)
    assert disputatio.reward("forensic", "Odo", "Hugh") == "Odo proves the case."


def test_more_s_disputatio_keeps_it_in_both_diaries():
    odo, hugh = _scholar("a", "Odo", artes=9), _scholar("b", "Hugh", artes=0)
    saga = Saga(id="s", name="S", characters=[odo, hugh])
    assert isinstance(
        disputations.disputatio_form(Saga(id="t", name="T"), None), Refuse
    )
    form = disputations.disputatio_form(saga, odo, random.Random(3))
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()}
    assert values["against"] == "b" and values["subject"] == "Artes Liberales"
    assert "Odo: Attack +11" in form.live(values)  # type: ignore[misc]
    assert form.validate is not None
    assert form.validate(values | {"exchanges": 0})
    keep = form.apply(values)
    assert isinstance(keep, Confirm) and "Odo wins" in keep.question
    keep.apply()
    assert [c.diary[-1].name for c in (odo, hugh)] == [
        "Disputatio in Artes Liberales with Hugh",
        "Disputatio in Artes Liberales with Odo",
    ]


def test_a_physician_s_regimen_raises_living_conditions_after_a_year():

    doctor = _scholar("d", "Galen")
    doctor.abilities.append(Ability("Medicine", xp=ability_xp(5)))
    doctor.abilities.append(Ability("Chirurgy", xp=ability_xp(3)))
    patient = _scholar("p", "Odo")
    saga = Saga(id="s", name="S", characters=[doctor, patient])
    saga.current_year = 1221
    patient.aging.regimen, patient.aging.regimen_by = 3, "d"
    patient.aging.regimen_since = 1221
    assert seasons.living_conditions(saga, patient) == 0  # not a year yet
    assert "from 1222" in cs.aging_text(patient, saga)
    patient.aging.regimen_since = 1220
    # Medicine 5 keeps a +2 regimen, not the +3 asked for.
    assert seasons.living_conditions(saga, patient) == 2
    assert "Medicine 5 keeps +2 at most (+3 needs 7)" in cs.aging_text(patient, saga)
    assert medicine.regimen_level(0, 3) == 0
    patient.aging.regimen_by = "gone"
    assert medicine.regimen_bonus(saga, patient) == 0


def test_a_physician_keeps_one_regimen_for_so_many_clients_with_a_chirurgeon():
    # A&A p. 59: "The number of characters in the care of a physician
    # determines the maximum effect": 2 clients on a +3 regimen lower it to
    # +2 for both; a chirurgeon with Chirurgy 3 is required.
    doctor = _scholar("d", "Galen")
    doctor.abilities.append(Ability("Medicine", xp=ability_xp(7)))
    first, second = _scholar("a", "Ada"), _scholar("b", "Bede")
    saga = Saga(id="s", name="S", characters=[doctor, first, second])
    saga.current_year = 1221
    for patient in (first, second):
        patient.aging.regimen, patient.aging.regimen_by = 3, "d"
        patient.aging.regimen_since = 1200
    assert "no chirurgeon" in medicine.regimen_problems(saga, first)[0]
    doctor.abilities.append(Ability("Chirurgy", xp=ability_xp(3)))
    assert medicine.regimen_bonus(saga, first) == 2
    assert medicine.regimen_bonus(saga, second) == 2
    assert "+2" in medicine.regimen_text(saga, first)
    second.aging.regimen = 1
    assert "keeps a single regimen, +3" in medicine.regimen_problems(saga, second)[0]


def test_regimen_is_gated_by_art_and_academe_medicine():
    """A&A pp. 58-59: regimens apply only while Art & Academe medicine is on,
    including covenfolk points, apothecary drain, the Aging form, and
    client ceilings."""
    doctor = _scholar("d", "Galen")
    doctor.covenant_id = "cov"
    doctor.abilities = [
        Ability("Medicine", xp=ability_xp(4)),
        Ability("Chirurgy", xp=ability_xp(3)),
        Ability("Profession: Apothecary", xp=ability_xp(2)),
    ]
    patients = [_scholar(f"p{i}", f"P{i}") for i in range(5)]
    for p in patients:
        p.covenant_id = "cov"
        p.aging.regimen, p.aging.regimen_by, p.aging.regimen_since = 3, "d", 1200
    cov = Covenant(
        id="cov",
        saga_id="s",
        name="C",
        inhabitants=[
            Inhabitant("companion", p.name, character_id=p.id) for p in patients
        ],
    )
    saga = Saga(id="s", name="S", characters=[doctor, *patients], covenants=[cov])
    saga.current_year = 1221
    saga.books_in_play = ["A&A"]
    # Medicine 4 caps +3 to +2, and 5 clients (> 4) lower it to +1 for all.
    assert medicine.on(saga) and medicine.regimen_bonus(saga, patients[0]) == 1
    text = medicine.regimen_text(saga, patients[0])
    assert "Medicine 4 keeps +2" in text and "5 clients lower it to +1" in text
    assert covenfolk.regimen_points(saga, cov) > 0
    assert apothecary.physicians_supplied(saga, doctor) == [doctor]
    assert "regimen" in {
        f.key for f in character_forms._regimen_fields(patients[0].aging, saga)
    }
    # Off when A&A medicine is switched off or A&A is out of play.
    saga.rule_options = {"art_academe_medicine": False}
    assert not medicine.on(saga)
    assert medicine.regimen_bonus(saga, patients[0]) == 0
    assert medicine.regimen_text(saga, patients[0]) == ""
    assert covenfolk.regimen_points(saga, cov) == 0
    assert apothecary.physicians_supplied(saga, doctor) == []
    assert character_forms._regimen_fields(patients[0].aging, saga) == []
    saga.rule_options = {}
    saga.books_in_play = []
    assert not medicine.on(saga)
    assert medicine.regimen_bonus(saga, patients[0]) == 0
    # Exceeding even the +1 client ceiling (Medicine 1 -> at most 5 clients).
    small_doc = _scholar("sd", "Small")
    small_doc.abilities = [
        Ability("Medicine", xp=ability_xp(1)),
        Ability("Chirurgy", xp=ability_xp(3)),
    ]
    six = [_scholar(f"q{i}", f"Q{i}") for i in range(6)]
    for q in six:
        q.aging.regimen, q.aging.regimen_by, q.aging.regimen_since = 1, "sd", 1200
    full_saga = Saga(id="s2", name="S2", characters=[small_doc, *six])
    full_saga.current_year = 1221
    assert medicine.regimen_bonus(full_saga, six[0]) == 0
    assert "at most 5 client(s)" in medicine.regimen_problems(full_saga, six[0])[0]


def test_a_regimen_multiplier_below_plus_1_or_past_plus_3():
    assert medicine.regimen_multiplier(0) == medicine.regimen_multiplier(-1) == 1.0
    assert medicine.regimen_multiplier(4) == 2.5


def _galen(medicine_score: int = 7, chirurgy: int = 3) -> Character:
    doctor = _scholar("d", "Galen")
    doctor.abilities += [
        Ability("Medicine", xp=ability_xp(medicine_score)),
        Ability("Chirurgy", xp=ability_xp(chirurgy)),
    ]
    return doctor


def test_a_physician_with_no_clients_yet_keeps_the_level_for_one():
    doctor = _galen()
    assert medicine.active_level(
        Saga(id="s", name="S", characters=[doctor]), doctor, 3
    ) == (3, 1)


def test_no_regimen_or_no_physician_has_no_problems():
    doctor = _galen(chirurgy=0)
    patient = _scholar("p", "Odo")
    saga = Saga(id="s", name="S", characters=[doctor, patient])
    patient.aging.regimen_by = "d"
    assert medicine.regimen_problems(saga, patient) == []
    patient.aging.regimen, patient.aging.regimen_by = 3, "gone"
    assert medicine.regimen_problems(saga, patient) == []


def test_the_regimen_line_says_what_stops_or_delays_it():
    doctor = _galen()
    patient = _scholar("p", "Odo")
    saga = Saga(id="s", name="S", characters=[doctor, patient])
    saga.current_year = 1221
    patient.aging.regimen, patient.aging.regimen_by = 3, "d"
    line = "Regimen by Galen: +3 to Living Conditions for aging"
    assert medicine.regimen_text(saga, patient) == line + "; type the year it began."
    patient.aging.regimen_since = 1220
    assert medicine.regimen_text(saga, patient) == line
    patient.aging.regimen_since = 1222
    assert medicine.regimen_text(saga, patient) == line + ", from 1223"
    doctor.abilities[-1] = Ability("Chirurgy", xp=ability_xp(2))
    assert medicine.regimen_text(saga, patient) == (
        line + "; it gives nothing: no chirurgeon with Chirurgy 3 to bleed them "
        "(A&A p. 59)."
    )
