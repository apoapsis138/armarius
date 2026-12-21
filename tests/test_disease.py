"""Art & Academe's diseases as a saga option (A&A pp. 45-58)."""

import random

import pytest

from ars_magica_manager import aging_due, health, table_rules
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import advance as advance_forms
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.models import (
    Ability,
    Character,
    Characteristics,
    Condition,
    Covenant,
    Disease,
    Familiar,
    Modifier,
    Neighbour,
    Saga,
    VirtueFlawInstance,
    Wounds,
)
from ars_magica_manager.rules import (
    body,
    derived,
    dice,
    disease,
    harm,
    recovery,
    roll_engine,
)
from ars_magica_manager.rules.breakdown import Breakdown
from ars_magica_manager.rules.roll_engine import RollContext
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.seasons.healing import season_healing


def _saga(*characters: Character) -> Saga:
    saga = Saga(
        id="s",
        name="S",
        characters=list(characters),
        covenants=[Covenant(id="cov", saga_id="s", name="C")],
    )
    saga.books_in_play = ["A&A"]
    saga.rule_options = {disease.OPTION: True}
    return saga


def _person(cid: str = "p", stamina: int = 0, **kw) -> Character:
    return Character(
        id=cid,
        name=cid.title(),
        type="companion",
        covenant_id="cov",
        characteristics=Characteristics(stamina=stamina, intelligence=2),
        **kw,
    )


def test_severity_from_its_parts_and_its_stage():
    # Erysipelas: Minor 6, Month +1, Stable 6 +0, Improve 10 -1 = 6 (p. 47).
    assert disease.severity_of("Minor", "month", 6, 10) == 6
    garotillo = disease.from_def(disease.CATALOG_BY_NAME["Garotillo"])
    garotillo.level = "Major"
    assert disease.severity(garotillo) == 12  # Serious 9, a stage worse
    assert disease.penalty(garotillo) == -5


def test_disease_penalties_add_to_the_wound_penalty_but_not_to_its_own_rolls():
    wounds = Wounds(light=1, diseases=[Disease("Coryza", "Minor")])
    assert derived.wound_penalty(wounds) == -2
    assert derived.wound_penalty(wounds, diseases=False) == -1


def test_the_option_makes_take_harm_catch_a_disease_record():
    patient = _person(stamina=-5)
    saga = _saga(patient)
    done = harm.apply(
        saga, patient, harm.DISEASE, {"aa_disease": "Bloody Flux"}, random.Random(1)
    )
    assert "Disease Avoidance" in done.lines[0]
    assert [d.name for d in patient.wounds.diseases] == ["Bloody Flux"]
    assert patient.wounds.light == 0  # not a wound


def test_medicine_helps_only_when_the_prognosis_beats_the_severity():
    doctor = _person("d")
    doctor.abilities.append(Ability("Medicine", xp=ability_xp(4)))
    patient = _person()
    saga = _saga(doctor, patient)
    flux = disease.from_def(disease.CATALOG_BY_NAME["Bloody Flux"])  # Severity 9
    # Int 2 + Medicine 4 + diet 0 = 6: not over 9.
    assert disease.prognosis(saga, patient, 0).total == 6
    assert "Medicine (D)" not in [
        line.label for line in disease.recovery_total(saga, patient, flux, 0).lines
    ]
    doctor.abilities[0] = Ability("Medicine", xp=ability_xp(8))
    assert "Medicine (D)" in [
        line.label for line in disease.recovery_total(saga, patient, flux, 0).lines
    ]


def test_the_disease_recovery_roll_runs_on_the_roll_engine():
    """A&A p. 47: the Disease Recovery Total is Stamina + Medicine (when
    the prognosis beats the Severity) + Recovery Modifiers + stress die."""
    patient = _person(stamina=2)
    saga = _saga(patient)
    flux = disease.from_def(disease.CATALOG_BY_NAME["Bloody Flux"])
    flux.bonus = 3
    found = roll_engine.run(
        disease.RECOVERY_ROLL,
        RollContext(roller=patient, saga=saga),
        disease.Ailing(flux, living=0),
    )
    assert [(line.label, line.amount) for line in found.lines] == [
        ("Stamina", 2),
        ("Stable rolls", 3),
    ]


def test_recovery_modifiers_and_their_botch_dice():
    patient = _person()
    patient.wounds.conditions = ["noble_diet", "active", "no_herbs"]
    saga = _saga(patient)
    amounts = [line.amount for line in disease.condition_lines(saga, patient)]
    assert amounts == [1, -1, -3]
    assert disease.botch_dice(patient, medicine=True) == 4


def test_a_crisis_ends_in_a_stage_or_a_death():
    patient = _person(stamina=3)
    saga = _saga(patient)
    apoplexy = disease.from_def(disease.CATALOG_BY_NAME["Apoplexy"])
    patient.wounds.diseases = [apoplexy]
    played = recovery.advance_recovery(saga, patient, 91, random.Random(3))
    assert played.rolls
    assert patient.wounds.dead or apoplexy.level != disease.CRITICAL


def test_a_season_rolls_a_disease_at_its_interval_and_cures_it():
    patient = _person(stamina=5)
    patient.wounds.diseases = [disease.from_def(disease.CATALOG_BY_NAME["Coryza"])]
    saga = _saga(patient)
    season_healing(saga, random.Random(2))
    assert not patient.wounds.diseases  # weekly rolls at Stamina 5 cure a cold
    assert patient.diary[-1].name == "Recovery: healed"


def test_edit_wounds_sets_conditions_and_cures_a_disease():
    wounds = Wounds(diseases=[Disease("Coryza")])
    names = [f.key for f in character_forms.wounds_fields(wounds, academe=True)]
    assert "condition_noble_diet" in names and "cured_0" in names
    result = {
        "soak": 0,
        "light": 0,
        "medium": 0,
        "heavy": 0,
        "incapacitating": 0,
        "dead": False,
        "condition_noble_diet": True,
        "cured_0": True,
    }
    after = character_forms.apply_wounds(wounds, result)
    assert (after.conditions, after.diseases) == (["noble_diet"], [])


def test_the_disease_penalty_slows_wound_healing():
    patient = _person()
    patient.wounds = Wounds(light=1, diseases=[Disease("Coryza")])
    state = body.states(patient.wounds)[0]
    labels = [
        line.label for line in recovery.total(_saga(patient), patient, state).lines
    ]
    assert "Disease Penalty" in labels


def test_take_harm_offers_the_books_diseases_with_the_option():
    keys = [f.key for f in health.harm_fields(_saga())]
    assert "aa_disease" in keys


def test_avoidance_meets_or_beats_the_stable_ease_factor():
    # DE p. 7's equals-or-exceeds, over A&A p. 46's "exceed".
    flux = disease.from_def(disease.CATALOG_BY_NAME["Bloody Flux"])  # Stable 6
    assert disease.avoids(6, flux) and not disease.avoids(5, flux)


def test_a_crisis_survived_leaves_an_aging_point_to_place():
    # A&A p. 47: one Aging Point, the storyguide's choice of Characteristic.
    patient = _person(stamina=3)
    saga = _saga(patient)
    patient.aging.aging_due = ["Survived Apoplexy's Crisis"]
    form = advance_forms.play_season(saga)
    assert isinstance(form, Form) and form.title == aging_due.TITLE
    lines = aging_due.place(saga, [patient], {"point_p_0": "stamina"})
    assert patient.aging.aging_points["stamina"] == 1
    assert patient.aging.aging_due == [] and "Stamina" in lines[0]


def test_prognosis_takes_recovery_modifiers_and_self_treatment_penalty(monkeypatch):
    """A&A pp. 54, 58: Recovery Modifiers apply to all Medicine rolls and
    totals, including Prognosis; performing Medicine on self is -3 (and an
    extra botch die on the Disease Recovery roll), skipped if Medicine <= 3
    so self-treatment never leaves the patient worse off."""
    doctor = _person("d")
    doctor.abilities.append(Ability("Medicine", xp=ability_xp(6)))
    patient = _person()
    patient.wounds.conditions = ["no_herbs", "noble_diet"]
    saga = _saga(doctor, patient)
    # Int 2 + Med 6 + Living 0 - 3 (no herbs) + 1 (noble diet) = 6.
    found = disease.prognosis(saga, patient, 0)
    assert found.total == 6
    labels = {line.label: line.amount for line in found.lines}
    assert labels["No medicinal herbs"] == -3
    assert labels["A noble's or magus's diet"] == 1
    # Treating oneself: Int 2 + Med 6 + Living 0 - 3 (on self) = 5 > Coryza (4).
    solo_saga = _saga(doctor)
    solo = disease.prognosis(solo_saga, doctor, 0)
    assert solo.total == 5
    assert {line.label: line.amount for line in solo.lines}[
        "Chirurgy or Medicine performed on self"
    ] == -3
    coryza = disease.from_def(disease.CATALOG_BY_NAME["Coryza"])
    rec_labels = {
        line.label: line.amount
        for line in disease.recovery_total(solo_saga, doctor, coryza, 0).lines
    }
    assert rec_labels["Medicine (D)"] == 6
    assert rec_labels["Chirurgy or Medicine performed on self"] == -3
    seen: list[int] = []

    def capture(rng, botch_dice=1, *, saga=None):
        seen.append(botch_dice)
        return dice.DieResult(5, (5,))

    monkeypatch.setattr(dice, "stress_die", capture)
    disease.roll(solo_saga, doctor, coryza, 0, random.Random())
    assert seen == [2]  # base 1 + 1 for self-treatment
    # Medicine 2 would net -1 on self: not applied.
    novice = _person("n")
    novice.abilities.append(Ability("Medicine", xp=ability_xp(2)))
    assert disease.prognosis(_saga(novice), novice, 0).total == 0


def test_self_treatment_that_does_not_beat_the_severity_adds_no_botch_die(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A&A pp. 47, 58: treatment counts only when the Prognosis Total beats
    the Severity, so failed self-treatment carries no extra botch die."""
    doctor = _person("d")
    doctor.abilities.append(Ability("Medicine", xp=ability_xp(4)))
    flux = disease.from_def(disease.CATALOG_BY_NAME["Bloody Flux"])  # Severity 9
    seen: list[int] = []

    def capture(
        rng: random.Random, botch_dice: int = 1, *, saga: Saga | None = None
    ) -> dice.DieResult:
        seen.append(botch_dice)
        return dice.DieResult(5, (5,))

    monkeypatch.setattr(dice, "stress_die", capture)
    disease.roll(_saga(doctor), doctor, flux, 0, random.Random())
    assert seen == [1]


def test_the_self_treatment_botch_die_follows_the_rolls_own_lines():
    """The die hangs on the Breakdown's self-treatment line, so the count
    can't disagree with the total by working out the healer again."""
    doctor = _person("d")
    doctor.abilities.append(Ability("Medicine", xp=ability_xp(6)))
    saga = _saga(doctor)
    coryza = disease.from_def(disease.CATALOG_BY_NAME["Coryza"])
    context = RollContext(roller=doctor, saga=saga)
    ailing = disease.Ailing(coryza, living=0)
    count = disease.RECOVERY_ROLL.botch_dice
    assert callable(count)
    found = roll_engine.run(disease.RECOVERY_ROLL, context, ailing)
    assert count(context, ailing, found) == 2
    assert count(context, ailing, Breakdown(total=0, lines=[])) == 1


def test_disease_recovery_counts_fragile_constitution_bronze_cord_and_auras():
    """DE p. 131 (Fragile Constitution -3 on wounds and diseases), DE p. 267
    (Bronze Cord on healing rolls), RoP: Magic p. 16 (Healing Magic aura
    ceil(aura/2)), RoP: The Infernal p. 12 (-Infernal aura)."""
    magus = _person("m", stamina=2)
    magus.type = "magus"
    magus.virtues_flaws.append(VirtueFlawInstance("vf_fragile_constitution"))
    saga = _saga(magus)
    saga.covenants[0].aura_realm = "Magic"
    saga.covenants[0].aura = 5
    saga.covenants[0].place_id = "pl"
    saga.neighbours.append(
        Neighbour(
            id="pl",
            name="Spring",
            kind="place",
            realm="Magic",
            details={"alignment": "Healing", "aura": 5},
        )
    )
    saga.familiars.append(Familiar(id="f", character_id="m", name="Owl", bronze_cord=2))
    flux = disease.from_def(disease.CATALOG_BY_NAME["Bloody Flux"])
    labels = {
        line.label: line.amount
        for line in disease.recovery_total(saga, magus, flux, 0).lines
    }
    assert labels["Fragile Constitution"] == -3
    assert labels["Bronze Cord"] == 2
    assert labels["Healing aura"] == 3
    # Infernal aura subtracts its strength.
    saga.covenants[0].place_id = ""
    saga.covenants[0].aura_realm = "Infernal"
    saga.covenants[0].aura = 3
    assert all(
        line.label != "Infernal aura"
        for line in disease.recovery_total(saga, magus, flux, 0).lines
    )
    assert saga.books_in_play is not None
    saga.books_in_play.append("RoP:I")
    inf_labels = {
        line.label: line.amount
        for line in disease.recovery_total(saga, magus, flux, 0).lines
    }
    assert inf_labels["Infernal aura"] == -3


def test_sap_the_life_may_be_treated_with_faerie_lore():
    """Against the Dark p. 116: "Either Faerie Lore or Medicine may be used
    to treat the effects." """
    scholar = _person("f")
    scholar.characteristics.intelligence = 3
    scholar.abilities.append(Ability("Faerie Lore", xp=ability_xp(13)))
    patient = _person()
    saga = _saga(scholar, patient)
    sap = disease.from_def(disease.CATALOG_BY_NAME["Sap the Life"])  # Severity 15
    # Int 3 + Faerie Lore 13 = 16 > 15.
    planned = disease.prognosis(saga, patient, 0, record=sap)
    assert planned.total == 16
    labels = {
        line.label: line.amount
        for line in disease.recovery_total(saga, patient, sap, 0).lines
    }
    assert labels["Faerie Lore (F)"] == 13
    # Faerie Lore does not treat ordinary diseases.
    flux = disease.from_def(disease.CATALOG_BY_NAME["Bloody Flux"])
    assert disease.prognosis(saga, patient, 0, record=flux).total == 0
    assert "p. 116" in disease.SAP_THE_LIFE.note


def test_a_critical_disease_bars_all_actions_and_has_no_numeric_penalty():
    """A&A p. 46 Disease Table: Critical has no numeric Disease Penalty —
    "May not take any action"."""
    patient = _person()
    apoplexy = disease.from_def(disease.CATALOG_BY_NAME["Apoplexy"])
    patient.wounds.diseases = [apoplexy]
    assert derived.disease_penalty(patient.wounds) == 0
    assert disease.penalty(apoplexy) == 0
    assert "no actions" in disease.describe(apoplexy)
    why = table_rules.why_not_act(patient)
    assert why is not None and "Apoplexy" in why
    # Once it eases to Major, the character may act again at -5.
    apoplexy.level = "Major"
    assert derived.disease_penalty(patient.wounds) == -5
    assert table_rules.why_not_act(patient) is None


def test_city_and_guild_disease_presets_cover_ague_air_and_st_anthonys_fire():
    """City & Guild pp. 27-28: Ague Ease Factor 3, 6 or 9 by the air,
    continual fever Heavy, other fevers Light or Medium; St. Anthony's Fire
    wounds each season, Light rising to Fatal in the fifth."""
    by_name = {name: (ease, wound) for name, ease, wound in harm.DISEASES}
    assert by_name["The Ague, continual fever (bad air 3)"] == (3, "heavy")
    assert by_name["The Ague, continual fever (bad air 9)"] == (9, "heavy")
    assert by_name["The Ague, other fever, Light (bad air 3)"] == (3, "light")
    assert by_name["The Ague, other fever, Medium (bad air 9)"] == (9, "medium")
    stages = [
        by_name[
            f"St. Anthony's Fire, season {n}" + (" (magical attack)" if n == 1 else "")
        ]
        for n in range(1, 6)
    ]
    assert stages == [
        (9, "light"),
        (None, "medium"),
        (None, "heavy"),
        (None, "incapacitating"),
        (None, "dead"),
    ]
    patient = _person()
    saga = _saga(patient)
    saga.rule_options = {disease.OPTION: False}
    done = harm.apply(
        saga,
        patient,
        harm.DISEASE,
        health._values(
            {"kind": harm.DISEASE, "disease": "St. Anthony's Fire, season 5"}
        ),
        random.Random(1),
    )
    assert patient.wounds.dead and "Killed outright." in done.lines
    assert [e.details for e in patient.diary if e.name == "Died"] == [
        "Killed outright (disease)"
    ]


def test_a_death_in_crisis_writes_the_dated_entry(monkeypatch):
    patient = _person(stamina=3)
    saga = _saga(patient)
    apoplexy = disease.from_def(disease.CATALOG_BY_NAME["Apoplexy"])
    apoplexy.level = disease.CRITICAL
    patient.wounds.diseases = [apoplexy]
    monkeypatch.setattr(
        dice, "stress_die", lambda *a, **k: dice.DieResult(0, (0,), botch_faces=(0,))
    )
    disease.roll(saga, patient, apoplexy, 0, random.Random())
    assert patient.wounds.dead
    assert [
        (e.year, e.season, e.details) for e in patient.diary if e.name == "Died"
    ] == [(saga.current_year, saga.current_season, "Apoplexy")]


def _rolls(monkeypatch: pytest.MonkeyPatch, value: int) -> None:
    monkeypatch.setattr(
        dice, "stress_die", lambda *a, **k: dice.DieResult(value, (value % 10,))
    )


def test_severity_parts_missing_from_the_tables_add_nothing():
    assert disease.severity_of("Minor", "fortnight", 6, 12) == 6
    assert disease.severity_of("Minor", "week", None, None) == 6
    assert disease.severity_of("", "week", 6, 12) == 0


def test_describe_says_the_stage_its_rolls_and_its_notes():
    flux = disease.from_def(disease.CATALOG_BY_NAME["Bloody Flux"])
    flux.bonus = 3
    assert disease.describe(flux) == (
        "Bloody Flux: Serious, Severity 9, -3; rolls weekly, Stable 6, "
        "Improve 12; +3 from stable rolls."
    )
    fit = Disease("Fit", "Critical", "Critical", 15, 6, 12)
    assert disease.describe(fit) == (
        "Fit: Critical, Severity 15, no actions; rolls weekly, Stable 6, "
        "Improve 12; in Crisis: two rolls a day."
    )
    fit.crisis = 2
    assert disease.describe(fit).endswith("in Crisis: two rolls a day, -2.")
    itch = Disease("Itch", penalty=False, interval="lifelong", stable=None)
    assert (
        disease.describe(itch)
        == "Itch: Minor, Severity 6, no Disease Penalty; lifelong."
    )
    cough = Disease("Cough", notes="Winded")
    assert disease.describe(cough) == (
        "Cough: Minor, Severity 6, -1; rolls weekly, Stable 6, Improve 12; Winded."
    )


def test_a_critical_disease_caught_worse_stays_critical_and_flaws_give_no_penalty():
    apoplexy = disease.from_def(disease.CATALOG_BY_NAME["Apoplexy"], worse=True)
    assert apoplexy.level == disease.CRITICAL
    assert disease.penalty(Disease("Itch", penalty=False)) == 0


def test_the_ability_line_cites_the_book_that_lets_it_treat():
    scholar = _person("f", abilities=[Ability("Faerie Lore", xp=ability_xp(13))])
    doctor = _person("d", abilities=[Ability("Medicine", xp=ability_xp(5))])
    patient = _person()
    sap = disease.from_def(disease.CATALOG_BY_NAME["Sap the Life"])
    sources = {
        line.label: line.source
        for line in disease.prognosis(
            _saga(scholar, patient), patient, 0, record=sap
        ).lines
    }
    assert sources["Faerie Lore"] == disease.SAP_SOURCE
    sources = {
        line.label: line.source
        for line in disease.prognosis(_saga(doctor, patient), patient, 0).lines
    }
    assert sources["Medicine"] == disease.PROGNOSIS_SOURCE


def _healer(saga: Saga, patient: Character) -> str:
    lines = disease.prognosis(saga, patient, 0).lines
    return lines[0].label if lines else ""


def _medic(cid: str, medicine: int, wounds: Wounds | None = None) -> Character:
    medic = Ability("Medicine", xp=ability_xp(medicine))
    return _person(cid, abilities=[medic], wounds=wounds or Wounds())


def test_the_healer_is_the_best_after_the_self_treatment_penalty():
    # Medicine 6 on oneself nets 3: a tie goes to the covenant-mate.
    patient = _medic("p", 6)
    assert _healer(_saga(patient, _medic("d", 3)), patient) == "Intelligence (D)"
    # Medicine 7 nets 4, over the covenant-mate's 3.
    patient = _medic("p", 7)
    assert _healer(_saga(patient, _medic("d", 3)), patient) == "Intelligence (P)"
    # Medicine 5 nets 2, under it.
    patient = _medic("p", 5)
    assert _healer(_saga(patient, _medic("d", 3)), patient) == "Intelligence (D)"
    # A covenant-mate's Medicine 1 still treats.
    patient = _person()
    assert disease.prognosis(_saga(patient, _medic("d", 1)), patient, 0).total == 3


def test_with_no_covenant_a_living_patient_may_treat_themself():
    assert disease.prognosis(None, _medic("p", 6), 0).total == 2 + 6 - 3
    dead = _medic("p", 6, wounds=Wounds(dead=True))
    assert disease.prognosis(None, dead, 0).lines == []


def test_a_dead_or_distant_physician_doesnt_treat():
    patient = _person()
    gone = _medic("d", 8, wounds=Wounds(dead=True))
    away = _medic("e", 8)
    away.covenant_id = "elsewhere"
    assert disease.prognosis(_saga(patient, gone, away), patient, 0).lines == []


def _apothecary(cid: str, score: int, wounds: Wounds | None = None) -> Character:
    profession = Ability("Profession: Apothecary", xp=ability_xp(score))
    return _person(cid, abilities=[profession], wounds=wounds or Wounds())


def _no_herbs(saga: Saga | None, patient: Character) -> int:
    patient.wounds.conditions = ["no_herbs"]
    return int(disease.condition_lines(saga, patient)[0].amount or 0)


def test_only_a_living_covenant_mate_s_store_eases_no_herbs():
    patient = _person()
    dead = _apothecary("a", 3, wounds=Wounds(dead=True))
    away = _apothecary("b", 3)
    away.covenant_id = "elsewhere"
    assert _no_herbs(_saga(patient, dead, away), patient) == -3
    assert (
        _no_herbs(_saga(patient, _apothecary("a", 1), _apothecary("b", 2)), patient)
        == -1
    )
    own = _apothecary("p", 2)
    assert _no_herbs(_saga(own), own) == -3
    assert _no_herbs(None, _person()) == -3
    alone, loner = _person(), _apothecary("a", 2)
    alone.covenant_id = loner.covenant_id = None
    assert _no_herbs(_saga(alone, loner), alone) == -3


def _hindered(cid: str, *abilities: str) -> Character:
    """A covenant-mate with each of `abilities` at 1 under a -2 Condition:
    -1 in all."""
    worse = Condition(
        "Hurt",
        modifiers=[
            Modifier("ability_score_effective", amount=-2, target=ability)
            for ability in abilities
        ],
    )
    return _person(
        cid,
        abilities=[Ability(ability, xp=ability_xp(1)) for ability in abilities],
        conditions=[worse],
    )


def test_a_helper_below_zero_takes_nothing_off():
    patient = _person()
    saga = _saga(patient, _hindered("a", "Profession: Apothecary"))
    assert _no_herbs(saga, patient) == -3
    # A physician treating themself, so the one covenant-mate is the only
    # helper, at -1 in both.
    physician = _medic("p", 6)
    physician.wounds.conditions = ["no_herbs"]
    saga = _saga(physician, _hindered("a", "Profession: Apothecary", "Chirurgy"))
    found = disease.prognosis(saga, physician, 0)
    # Int 2 + Medicine 6 - 3 (no herbs) - 3 (on self), nothing off for helpers.
    assert found.total == 2
    labels = [line.label for line in found.lines]
    assert "Apothecary" not in labels
    assert "Chirurgeon" not in labels


def test_with_no_ease_factors_or_no_improvement_one_over_stable_improves(
    monkeypatch: pytest.MonkeyPatch,
):
    patient = _person()
    odd = Disease("Odd", "Serious", "Serious", stable=None, improve=None)
    _rolls(monkeypatch, 1)
    disease.roll(None, patient, odd, 0, random.Random())
    assert odd.level == "Minor"
    for total, level in ((7, "Minor"), (6, "Serious")):
        flux = Disease("Flux", "Serious", "Serious", stable=6, improve=None)
        _rolls(monkeypatch, total)
        disease.roll(None, patient, flux, 0, random.Random())
        assert flux.level == level
