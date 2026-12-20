"""Wounds, their penalties and their recovery, as the Definitive Edition,
Lords of Men, Hedge Magic, Realms of Power: The Infernal and Art & Academe
state them:

- Damage Table: a blow that beats Soak by 1 deals a Light wound (DE p. 404).
- Walking: 10 + Quickness - Encumbrance paces a round (DE p. 395).
- Bruises: an Incapacitating bruise leaves the character unconscious, with
  no Bruise Penalty number (Lords of Men p. 131).
- Mastered Rune: all penalties to the casting roll are halved (Hedge Magic
  RE p. 121).
- Form Bonus: the Form score / 5, rounded up (DE p. 206).
- Primitive Equipment: -1 to the Protection of armour that isn't
  Inexpensive (DE p. 141).
- Church officers: Soak gains Magic Resistance / 5; an Archbishop's is 10
  (DE p. 420).
- Wound Recovery: a total that reaches the Improvement Ease Factor improves
  the wound a level; Light wounds 4/10; the roll for doing more than the
  injuries allow is for the most serious wound, and can't improve it or
  give a bonus; an Incapacitated character who rolls 1 to 8 stays
  Incapacitating (DE p. 405).
- Laboratory Health adds to Wound Recovery rolls (DE p. 289).
- Infernal aura: diseases never improve; Improvement counts as Stable
  (Realms of Power: The Infernal p. 12).
- Art & Academe: palliative care adds half the nurse's Chirurgy, rounded up,
  and first aid with it never passes the nurse's Chirurgy (p. 62); no
  medicinal herbs is a Recovery Modifier for Medicine only (p. 54);
  Phlebotomy inflicts a Fatigue level and helps only Severity 5 or less
  (p. 61); a surgical intervention follows a failed Wound Recovery roll, and
  its botch worsens the wound two steps (p. 62).
"""

from __future__ import annotations

from ars_magica_manager.models import (
    Ability,
    Background,
    Character,
    Characteristics,
    Covenant,
    Disease,
    LabCharacteristics,
    Laboratory,
    Possession,
    Saga,
    VirtueFlawInstance,
    Wounds,
    WoundState,
)
from ars_magica_manager.rules import body, chirurgy, derived, recovery
from ars_magica_manager.rules.breakdown import Breakdown
from ars_magica_manager.rules.xp import ability_xp

from .cases import Case, Dice, magus, table


def _person(
    *,
    stamina: int = 0,
    quickness: int = 0,
    dexterity: int = 0,
    chirurgy_score: int = 0,
    id: str = "p",
    name: str = "Patient",
    **kw: object,
) -> Character:
    abilities = (
        [Ability("Chirurgy", xp=ability_xp(chirurgy_score))] if chirurgy_score else []
    )
    return Character(
        id=id,
        name=name,
        type="grog",
        covenant_id="cov1",
        characteristics=Characteristics(
            stamina=stamina, quickness=quickness, dexterity=dexterity
        ),
        abilities=abilities,
        **kw,  # type: ignore[arg-type]
    )


def _saga(*people: Character, books: tuple[str, ...] = (), **covenant: object) -> Saga:
    return Saga(
        id="s",
        name="S",
        books_in_play=list(books),
        covenants=[Covenant(id="cov1", saga_id="s", name="Keep", **covenant)],  # type: ignore[arg-type]
        characters=list(people),
    )


def _labels(found: Breakdown) -> dict[str, float | None]:
    return {line.label: line.amount for line in found.lines}


def _armour(protection: int) -> Possession:
    """A Standard suit (Possession's default quality)."""
    return Possession(
        id="a",
        name="Armour",
        kind="armor",
        armor_protection=protection,
        load=0,
        carried=True,
    )


# -- the body's figures --


WOUND_CASES = [
    Case("beating Soak by 1 deals a Light wound", "DE p. 404", (1, 0), "Light"),
    Case("beating Soak by 0 deals no wound", "DE p. 404", (0, 0), None),
]


@table(WOUND_CASES)
def test_damage_table(case: Case) -> None:
    excess, size = case.inputs
    assert derived.wound_for(excess, size) == case.expected


def _laden(quickness: int, load: int) -> Character:
    person = _person(quickness=quickness)
    person.inventory = [_armour(0)]
    person.inventory[0].load = load
    return person


WALK_CASES = [
    Case(
        "Quickness +1 and Encumbrance 2 walk 9 paces",
        "DE p. 395",
        _laden(1, 3),  # Load 3 -> Burden 2
        9,
    ),
    Case(
        "Quickness -3 and Encumbrance 7 walk 0 paces",
        "DE p. 395",
        _laden(-3, 28),  # Load 28 -> Burden 7
        0,
    ),
]


@table(WALK_CASES)
def test_walking_pace(case: Case) -> None:
    assert derived.walking_pace(case.inputs) == case.expected


def test_an_incapacitating_bruise_has_no_penalty_number() -> None:
    """Lords of Men p. 131: an Incapacitating bruise's "Penalty" is
    Unconscious, so a Light wound's -1 is the whole Wound Penalty."""
    wounds = Wounds(light=1, bruises={"incapacitating": 1})
    assert derived.wound_penalty(wounds) == -1


HALVED_CASES = [
    Case(
        "a Light and a Medium wound take -4 to a roll",
        "DE p. 404",
        False,
        [("Wounds", -4)],
    ),
    Case(
        "a Mastered Rune halves the -4 to -2",
        "Hedge Magic RE p. 121",
        True,
        [("Wounds", -2)],
    ),
]


@table(HALVED_CASES)
def test_wound_penalty_on_a_roll(case: Case) -> None:
    person = _person(wounds=Wounds(light=1, medium=1))
    lines = derived.body_lines(person, halved=case.inputs)
    assert [(line.label, line.amount) for line in lines] == case.expected


FORM_BONUS_CASES = [
    Case("Animal 1 gives a Form Bonus of 1", "DE p. 206", 1, 1),
    Case("Animal 0 gives no Form Bonus", "DE p. 206", 0, 0),
    Case("Animal 6 gives a Form Bonus of 2", "DE p. 206", 6, 2),
]


@table(FORM_BONUS_CASES)
def test_form_bonus(case: Case) -> None:
    caster = magus(arts={"animal": case.inputs})
    assert derived.form_bonus(caster, "animal") == case.expected


def test_primitive_equipment_takes_one_from_standard_armour_s_protection() -> None:
    """DE p. 141: -1 to Protection in armour other than Inexpensive."""
    wearer = _person(stamina=1, inventory=[_armour(3)])
    wearer.virtues_flaws = [VirtueFlawInstance("vf_primitive_equipment")]
    found = derived.soak(wearer)
    assert _labels(found)["Primitive Equipment (armour)"] == -1
    assert found.total == 3  # Stamina 1 + Protection 3 - 1


def test_an_archbishop_s_soak_gains_a_fifth_of_magic_resistance_10() -> None:
    """DE p. 420: an Archbishop's Magic Resistance 10 gives Soak +2."""
    officer = _person(stamina=1, background=Background(church_rank="Archbishop"))
    found = derived.soak(officer)
    assert _labels(found)["Archbishop"] == 2
    assert found.total == 3


# -- Wound Recovery (DE p. 405) --


RECOVERY_CASES = [
    Case(
        "an injury's total of exactly 10 heals a Light wound",
        "DE p. 405",
        ("injury", 1, 9),
        "healed",
    ),
    Case(
        "a disease's total of exactly 10 heals a Light wound outside an Infernal aura",
        "DE p. 405",
        ("disease", 1, 9),
        "healed",
    ),
    Case(
        "a total of 9 holds a Light wound",
        "DE p. 405",
        ("injury", 0, 9),
        "light",
    ),
]


@table(RECOVERY_CASES)
def test_wound_recovery(case: Case) -> None:
    source, stamina, face = case.inputs
    patient = _person(stamina=stamina)
    state = WoundState("light", source)
    rolled = recovery.roll_wound(None, patient, state, Dice([face]))
    assert rolled.after == case.expected


def test_a_disease_never_improves_in_an_infernal_aura_of_1() -> None:
    """RoP: The Infernal p. 12: the aura's 1 comes off the roll, and an
    Improvement result is Stable for a disease."""
    patient = _person(stamina=3, wounds=Wounds(light=1))
    patient.wounds.states = [WoundState("light", "disease")]
    saga = _saga(patient, books=("RoP:I",), aura=1, aura_realm="Infernal")
    state = body.states(patient.wounds)[0]
    rolled = recovery.roll_wound(saga, patient, state, Dice([9]))
    assert rolled.total == 11
    assert (rolled.after, state.bonus) == ("light", 3)


def test_an_incapacitating_disease_never_improves_in_an_infernal_aura_of_1() -> None:
    """RoP: The Infernal p. 12 with DE p. 405: a 9 or more would improve an
    Incapacitating wound to Heavy, but not a disease's."""
    patient = _person(stamina=3)
    body.add_wound(patient.wounds, body.Dealt("incapacitating", "disease", False))
    saga = _saga(patient, books=("RoP:I",), aura=1, aura_realm="Infernal")
    [rolled] = recovery.roll_now(saga, patient, Dice([9]))
    assert isinstance(rolled, recovery.Roll)
    assert rolled.total == 11
    assert (patient.wounds.heavy, patient.wounds.incapacitating) == (0, 1)


def test_an_incapacitated_character_who_rolls_5_stays_incapacitated() -> None:
    """DE p. 405: 1 to 8 neither kills nor improves; the wound stays."""
    patient = _person()
    body.add_wound(patient.wounds, body.Dealt("incapacitating", "injury", False))
    [rolled] = recovery.roll_now(None, patient, Dice([5]))
    assert isinstance(rolled, recovery.Roll)
    assert rolled.after == "incapacitating"
    assert not patient.wounds.dead
    assert patient.wounds.incapacitating == 1


def test_doing_more_than_the_wounds_allow_rolls_for_the_most_serious_only() -> None:
    """DE p. 405: an immediate roll for the most serious wound, which can
    worsen but gets no bonus or improvement."""
    patient = _person(stamina=3, wounds=Wounds(light=2, medium=1))
    said = recovery.roll_now(None, patient, Dice([9]), worst_only=True)
    assert [(r.before, r.after) for r in said if isinstance(r, recovery.Roll)] == [
        ("medium", "medium")
    ]
    assert [s.bonus for s in body.states(patient.wounds)] == [0, 0, 0]
    assert (patient.wounds.light, patient.wounds.medium) == (2, 1)


def test_each_wound_rolls_and_a_healed_light_wound_is_gone() -> None:
    """DE p. 405: one roll per wound; Light 10 improves (heals), Medium 6
    holds."""
    patient = _person(stamina=1, wounds=Wounds(light=1, medium=1))
    said = recovery.roll_now(None, patient, Dice([9, 5]))
    assert [(r.before, r.after) for r in said if isinstance(r, recovery.Roll)] == [
        ("light", "healed"),
        ("medium", "medium"),
    ]
    assert (patient.wounds.light, patient.wounds.medium) == (0, 1)


def test_laboratory_health_adds_to_the_recovery_total() -> None:
    """DE p. 289: the Health score adds to any Wound Recovery roll."""
    patient = _person(assigned_lab_id="lab", wounds=Wounds(light=1))
    lab = Laboratory(
        id="lab",
        name="Lab",
        covenant_id="cov1",
        owner_id="p",
        characteristics=LabCharacteristics(health=2),
    )
    saga = _saga(patient)
    saga.laboratories = [lab]
    found = recovery.total(saga, patient, WoundState("light"))
    assert _labels(found)["Laboratory Health"] == 2


# -- Art & Academe's chirurgy --


def test_first_aid_and_care_from_chirurgy_1_add_only_1() -> None:
    """A&A p. 62: half of 1 rounded up for each, but together no more than
    the nurse's Chirurgy 1."""
    lines = chirurgy.care_lines(1, "Nurse", 1)
    assert [(line.label, line.amount) for line in lines] == [
        ("Palliative care (Nurse)", 1)
    ]


NURSE_CASES = [
    Case(
        "a nurse of Chirurgy 1 adds 1",
        "A&A p. 62",
        (1,),
        ("Palliative care (Nurse 1)", 1),
    ),
    Case(
        "the medicus of Chirurgy 5, not the grog of 2, adds 3",
        "A&A p. 62",
        (2, 5),
        ("Palliative care (Nurse 5)", 3),
    ),
]


@table(NURSE_CASES)
def test_palliative_care(case: Case) -> None:
    patient = _person(wounds=Wounds(light=1))
    nurses = [
        _person(id=f"n{score}", name=f"Nurse {score}", chirurgy_score=score)
        for score in case.inputs
    ]
    saga = _saga(patient, *nurses, books=("A&A",))
    found = recovery.total(saga, patient, WoundState("light"))
    label, amount = case.expected
    assert _labels(found).get(label) == amount
    assert [k for k in _labels(found) if k.startswith("Palliative")] == [label]


HERBS_CASES = [
    Case("a disease's wound takes -3 without herbs", "A&A p. 54", "disease", -3),
    Case("an injury doesn't take the herbs' -3", "A&A p. 54", "injury", None),
]


@table(HERBS_CASES)
def test_no_medicinal_herbs(case: Case) -> None:
    patient = _person(wounds=Wounds(light=1, conditions=["no_herbs"]))
    saga = _saga(patient, books=("A&A",))
    found = recovery.total(saga, patient, WoundState("light", case.inputs))
    assert _labels(found).get("No medicinal herbs") == case.expected


def _ill(severity: int) -> Disease:
    return Disease("Ague", level="Minor", first_level="Minor", severity=severity)


SURGERY_PROBLEM_CASES = [
    Case("Phlebotomy helps a disease of Severity 5", "A&A p. 61", 5, False),
    Case("Phlebotomy can't help a disease of Severity 6", "A&A p. 61", 6, True),
]


@table(SURGERY_PROBLEM_CASES)
def test_trivial_surgery(case: Case) -> None:
    problem = chirurgy.surgery_problem(_ill(case.inputs), "Phlebotomy")
    assert (problem is not None) == case.expected


SURGERY_WOUND_CASES = [
    Case("Phlebotomy inflicts a Fatigue level", "A&A p. 61", "Phlebotomy", "fatigue"),
    Case(
        "removing a rotten tooth inflicts a Light Wound",
        "A&A p. 61",
        "Removing a rotten tooth",
        "light",
    ),
]


@table(SURGERY_WOUND_CASES)
def test_surgery_wound(case: Case) -> None:
    patient = _person()
    medic = _person(id="m", name="Medicus", chirurgy_score=1)
    done = chirurgy.surgery(None, patient, medic, _ill(5), case.inputs, Dice([2]))
    assert done.wound == case.expected
    said = "a Fatigue level." if case.expected == "fatigue" else "a Light Wound."
    assert done.lines[-1] == f"It leaves {said}"


INTERVENTION_CASES = [
    Case("a Surgery roll of 9 or more succeeds", "A&A p. 62", [9], "success"),
    Case("a Surgery roll under 9 fails", "A&A p. 62", [2], "failure"),
    Case("a botched Surgery roll is a botch", "A&A p. 62", [0, 0], "botch"),
]


@table(INTERVENTION_CASES)
def test_surgical_intervention_outcome(case: Case) -> None:
    patient = _person()
    surgeon = chirurgy.Surgeon(_person(id="m", name="Medicus", chirurgy_score=1))
    outcome, _ = chirurgy.intervene(None, patient, surgeon, "medium", Dice(case.inputs))
    assert outcome == case.expected


def _tended(*states: WoundState) -> tuple[Saga, Character, chirurgy.Surgeon]:
    patient = _person(wounds=Wounds(light=len(states)))
    patient.wounds.states = list(states)
    surgeon = chirurgy.Surgeon(
        _person(id="m", name="Medicus", dexterity=3, chirurgy_score=5)
    )
    return _saga(patient, books=("A&A",)), patient, surgeon


def test_a_botched_intervention_worsens_a_light_wound_two_steps() -> None:
    """A&A p. 62: two steps worse, a Light wound to Heavy; DE p. 405: a
    worsened wound keeps no +3s."""
    saga, patient, surgeon = _tended(WoundState("light", bonus=3))
    said = recovery.roll_now(saga, patient, Dice([0, 5, 0, 0]), surgeon=surgeon)
    assert len(said) == 2
    [state] = body.states(patient.wounds)
    assert (state.severity, state.bonus) == ("heavy", 0)


def test_an_intervention_on_the_roll_for_doing_too_much_gives_no_bonus() -> None:
    """DE p. 405 with A&A p. 62: the success holds the wound, but that roll
    gives no bonus."""
    saga, patient, surgeon = _tended(WoundState("light"))
    said = recovery.roll_now(
        saga, patient, Dice([2, 9]), worst_only=True, surgeon=surgeon
    )
    assert len(said) == 2
    [state] = body.states(patient.wounds)
    assert (state.severity, state.bonus) == ("light", 0)


NO_INTERVENTION_CASES = [
    Case("a Recovery roll that holds isn't a failure", "A&A p. 62", 5, "light"),
    Case("a Recovery roll that heals isn't a failure", "A&A p. 62", 10, "healed"),
]


@table(NO_INTERVENTION_CASES)
def test_only_a_failed_recovery_roll_takes_an_intervention(case: Case) -> None:
    saga, patient, surgeon = _tended(WoundState("light"))
    face = case.inputs
    said = recovery.roll_now(
        saga, patient, Dice([1, face // 2] if face > 9 else [face]), surgeon=surgeon
    )
    assert [r.after for r in said if isinstance(r, recovery.Roll)] == [case.expected]
    assert len(said) == 1
    assert surgeon.consequences == []
