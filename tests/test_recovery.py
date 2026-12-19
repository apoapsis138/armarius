"""Wounds that heal and harm from more than weapons (DE pp. 403-407),
with Lords of Men's bruises: the Recovery Total, the rolls, a season's
healing, Take Harm, and the penalties reaching casting."""

from __future__ import annotations

import random

import pytest
from support import everything_saga

from ars_magica_manager import health
from ars_magica_manager.commands import Confirm, Form
from ars_magica_manager.models import (
    Ability,
    AnimalForm,
    Character,
    Characteristics,
    Familiar,
    Saga,
    VirtueFlawInstance,
    Wounds,
    WoundState,
)
from ars_magica_manager.rules import (
    battle_transformation,
    body,
    casting,
    derived,
    dice,
    harm,
    recovery,
    virtue_states,
)
from ars_magica_manager.rules import options as rule_options
from ars_magica_manager.rules.xp import ability_xp


def _die(*values: int):
    """A stress die that shows `values` in turn (0 a botch with no dice)."""
    shown = list(values)

    def stress(rng, botch_dice=1, *, saga=None):
        value = shown.pop(0)
        if value == 0:
            return dice.DieResult(0, (0,), botch_faces=(1,) * botch_dice)
        return dice.DieResult(value, (value % 10,))

    return stress


def _patient(stamina=1, **wounds):
    return Character(
        id="p",
        name="Patient",
        type="grog",
        covenant_id="cov1",
        characteristics=Characteristics(stamina=stamina),
        wounds=Wounds(**wounds),
    )


def test_states_line_up_with_the_counts():
    wounds = Wounds(light=2, medium=1, states=[WoundState("light", "disease", 3)])
    found = body.states(wounds)
    assert [(s.severity, s.source, s.bonus) for s in found] == [
        ("light", "disease", 3),
        ("light", "injury", 0),
        ("medium", "injury", 0),
    ]
    # Edit Wounds keeps what the remaining wounds carry.
    edited = wounds.with_counts(light=1, medium=0, heavy=0, incapacitated=False)
    assert body.states(edited)[0].source == "disease"


def test_the_recovery_total_adds_what_the_books_add():
    saga = everything_saga()
    saga.rule_options[rule_options.ART_ACADEME_MEDICINE] = False
    patient = _patient(stamina=2, light=1)
    patient.virtues_flaws = [VirtueFlawInstance("vf_rapid_convalescence")]
    healer = Character(
        id="h",
        name="Brother Anselm",
        type="companion",
        covenant_id="cov1",
        abilities=[
            Ability("Chirurgy", xp=ability_xp(4)),
            Ability("Medicine", xp=ability_xp(2)),
        ],
    )
    saga.characters += [patient, healer]
    patient.wounds.aid = 9  # a Zenodochium
    injury = recovery.total(saga, patient, WoundState("light"))
    terms = {line.label: line.amount for line in injury.lines}
    assert terms["Stamina"] == 2
    assert terms["Chirurgy (Brother Anselm)"] >= 4
    assert terms["Magical aid"] == 9
    assert terms["Rapid Convalescence"] == 3
    disease = recovery.total(saga, patient, WoundState("light", "disease"))
    assert any(
        label.startswith("Medicine (")
        for label in (line.label for line in disease.lines)
    )


def test_a_roll_improves_holds_or_worsens(monkeypatch):
    patient = _patient(stamina=0, medium=1)
    state = body.states(patient.wounds)[0]
    monkeypatch.setattr(dice, "stress_die", _die(7, 3, 12))
    held = recovery.roll_wound(None, patient, state, random.Random())
    assert held.after == "medium" and state.bonus == 3  # 7 reaches 6
    worse = recovery.roll_wound(None, patient, state, random.Random())
    assert worse.after == "medium" and state.bonus == 6  # 3 + 3 reaches 6
    better = recovery.roll_wound(None, patient, state, random.Random())
    assert better.after == "light" and state.bonus == 0  # 12 + 6 reaches 12


def test_a_recovery_roll_s_outcome_is_a_named_change_of_the_wound() -> None:
    """Holding adds +3 to its next rolls; improving or worsening moves it a
    level and loses them (DE p. 405)."""
    state = WoundState("medium", bonus=3)
    body.hold_wound(state)
    assert (state.severity, state.bonus) == ("medium", 6)
    body.improve_wound(state)
    assert (state.severity, state.bonus) == ("light", 0)
    body.hold_wound(state)
    body.worsen_wound(state)
    assert (state.severity, state.bonus) == ("medium", 0)


def test_death_is_never_a_wound_to_add_or_heal() -> None:
    wounds = Wounds(incapacitated=True, crisis=2)
    with pytest.raises(ValueError):
        body.add_wound(wounds, "dead")  # type: ignore[arg-type]
    body.die(wounds)
    with pytest.raises(ValueError):
        body.heal_wound(wounds, "dead")  # type: ignore[arg-type]
    body.clear_death(wounds)
    assert not wounds.dead and wounds.crisis == 2


def test_a_fatal_poison_kills(monkeypatch: pytest.MonkeyPatch) -> None:
    """A poison whose wound is the Damage Table's Fatal kills a character
    who fails the Stamina check (DE pp. 404, 406)."""
    poisoned = _patient(stamina=0)
    monkeypatch.setattr(dice, "stress_die", _die(1))
    done = harm.apply(
        None, poisoned, harm.POISON, {"ease": 9, "wound": "dead"}, random.Random()
    )
    assert poisoned.wounds.dead
    assert done.lines[-1] == "Killed outright."


def test_the_recovery_roll_shows_each_wound_s_working(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each wound's outcome in bold, its Recovery Total worked out below in
    italics: Stamina 1 and a 7 make 8, which holds a Light wound (Stable 4,
    DE p. 405)."""
    patient = _patient(stamina=1, light=1)
    saga = Saga(id="s", name="S", characters=[patient])
    monkeypatch.setattr(dice, "stress_die", _die(7))
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    shown = form.apply({"which": "all", "aid": 0})
    assert isinstance(shown, Confirm)
    assert shown.question == (
        "[b]Light wound holds[/] (+3 to its next rolls):\n"
        "[i]Recovery Total 8 (die 7 + Stamina 1)[/]"
    )


def _working_shown(
    monkeypatch: pytest.MonkeyPatch, stamina: int, die: dice.DieResult
) -> str:
    """The italic Recovery Total line for one Light wound."""
    patient = _patient(stamina=stamina, light=1)
    saga = Saga(id="s", name="S", characters=[patient])
    monkeypatch.setattr(dice, "stress_die", lambda *_a, **_k: die)
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    shown = form.apply({"which": "all", "aid": 0})
    assert isinstance(shown, Confirm)
    return shown.question.splitlines()[1]


def test_a_recovery_total_takes_a_negative_stamina_away(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stamina -2 and a 7 make 5 (DE p. 405)."""
    working = _working_shown(monkeypatch, stamina=-2, die=dice.DieResult(7, (7,)))
    assert working == "[i]Recovery Total 5 (die 7 − Stamina 2)[/]"


def test_a_botched_recovery_total_shows_the_botch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A botch totals no more than 0 (DE p. 7), whatever the Stamina."""
    botch = dice.DieResult(0, (0,), botch_faces=(0,))
    working = _working_shown(monkeypatch, stamina=3, die=botch)
    assert working == "[i]Recovery Total 0 (botch)[/]"


def test_an_incapacitated_character_lives_or_dies(monkeypatch):
    patient = _patient(stamina=0, incapacitated=True)
    state = body.states(patient.wounds)[0]
    monkeypatch.setattr(dice, "stress_die", _die(5, 10))
    worse = recovery.roll_incapacitated(None, patient, state, random.Random())
    assert worse.after == "incapacitating" and patient.wounds.crisis == 1
    better = recovery.roll_incapacitated(None, patient, state, random.Random())
    assert better.after == "heavy"  # 10 - 1 reaches 9
    dying = _patient(stamina=0, incapacitated=True)
    monkeypatch.setattr(dice, "stress_die", _die(0))
    recovery.roll_incapacitated(
        None, dying, body.states(dying.wounds)[0], random.Random()
    )
    assert dying.wounds.dead


def test_a_season_heals_light_wounds_and_rests_fatigue():
    patient = _patient(stamina=3, light=2)
    patient.fatigue_level = "tired"
    patient.long_term_fatigue = 2
    played = recovery.season(None, patient, random.Random(4))
    assert patient.fatigue_level == "fresh" and patient.long_term_fatigue == 0
    assert played.rolls  # weekly rolls were made
    assert patient.wounds.light + patient.wounds.medium <= 2


def test_an_infernal_aura_stops_a_disease_improving(monkeypatch):
    saga = everything_saga()
    patient = _patient(stamina=0, light=1, states=[WoundState("light", "disease")])
    saga.characters.append(patient)
    covenant = saga.covenant("cov1")
    assert covenant is not None
    covenant.aura, covenant.aura_realm, covenant.boons_hooks = 2, "Infernal", []
    monkeypatch.setattr(dice, "stress_die", _die(30))
    state = body.states(patient.wounds)[0]
    rolled = recovery.roll_wound(saga, patient, state, random.Random())
    assert rolled.after == "light"  # it held, though 30 - 2 beats 10


def test_injury_poison_and_deprivation(monkeypatch):
    patient = _patient(stamina=0)
    # Boiling oil on a limb: +12 + 5 against Soak 0 + 2, 15: Heavy.
    monkeypatch.setattr(dice, "stress_die", _die(5, 2))
    done = harm.apply(
        None, patient, harm.INJURY, {"bonus": 6, "coverage": 2}, random.Random()
    )
    assert done.wounds == ["heavy"] and patient.wounds.heavy == 1
    poisoned = _patient(stamina=0)
    monkeypatch.setattr(dice, "stress_die", _die(4))
    harm.apply(
        None, poisoned, harm.POISON, {"ease": 9, "wound": "heavy"}, random.Random()
    )
    assert body.states(poisoned.wounds)[0].source == "poison"
    starving = _patient(stamina=0)
    monkeypatch.setattr(dice, "stress_die", _die(1, 1, 1, 1, 1, 1, 1))
    harm.apply(
        None,
        starving,
        harm.DEPRIVATION,
        {"kind": "food", "periods": 7},
        random.Random(),
    )
    # Five Fatigue levels to Unconscious (long-term), then a Light and a
    # Medium wound.
    assert starving.fatigue_level == "unconscious"
    assert starving.long_term_fatigue == 5
    assert (starving.wounds.light, starving.wounds.medium) == (1, 1)


def test_a_botched_damage_roll_does_no_damage_against_a_negative_soak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ "On a botch, the attack does no damage" (DE p. 407), however low the
    Soak: a Stamina of -3 leaves a Soak below the botched roll's zero."""
    frail = _patient(stamina=-3)
    shown = [dice.DieResult(0, (0,), botch_faces=(0,)), dice.DieResult(1, (1,))]
    monkeypatch.setattr(dice, "stress_die", lambda *_a, **_k: shown.pop(0))
    hit, soaked, wound = harm.damage(frail, 0, random.Random())
    assert (hit, soaked, wound) == (0, -2, None)


def test_bruises_need_their_option_and_leave_a_residual_wound(monkeypatch):
    saga = everything_saga()
    saga.rule_options[harm.BRUISES_OPTION] = False
    assert harm.BRUISE not in harm.kinds(saga)
    del saga.rule_options[harm.BRUISES_OPTION]
    patient = _patient(stamina=0)
    monkeypatch.setattr(dice, "stress_die", _die(9, 1))
    harm.apply(saga, patient, harm.BRUISE, {"bonus": 5}, random.Random())
    assert patient.wounds.bruises == {"heavy": 1}  # 14 - 1 = 13
    assert derived.wound_penalty(patient.wounds) == -5
    assert harm.heal_bruises(patient) == ["A Heavy Bruise left a Light Wound."]
    assert patient.wounds.light == 1 and not patient.wounds.bruises


def test_a_knock_out_bruise_from_take_harm_ends_the_riastradh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The Contested Isle p. 121: Ríastradh ends when the character loses
    # consciousness "from Fatigue or other means"; an Incapacitating Bruise
    # leaves its bearer Unconscious (Lords of Men p. 131).
    saga = everything_saga()
    patient = _patient(stamina=0)
    patient.virtues_flaws.append(VirtueFlawInstance(battle_transformation.RIASTRADH))
    virtue_states.enter(patient, battle_transformation.RIASTRADH)
    monkeypatch.setattr(dice, "stress_die", _die(9, 1))
    done = harm.apply(saga, patient, harm.BRUISE, {"bonus": 12}, random.Random())
    assert patient.wounds.bruises == {"incapacitating": 1}  # 21 - 1 = 20
    assert "An Incapacitating Bruise." in done.lines
    assert "Patient's Ríastradh ends (Unconscious)." in done.lines
    assert patient.conditions == []


def test_a_recovery_roll_improves_a_bruise_leaving_one_residual_wound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Lords of Men p. 131: a Recovery roll for each Bruise; meeting its
    # Improvement Ease Factor (Incapacitating 15, Heavy 15, Medium 12)
    # improves it a category; the residual wound comes with the first
    # improvement, and a Bruise leaves only one.
    patient = _patient(stamina=0)
    patient.wounds.bruises = {"incapacitating": 1}
    monkeypatch.setattr(dice, "stress_die", _die(15))
    lines = harm.roll_bruises(None, patient, random.Random())
    assert lines == [
        "Incapacitating Bruise improves to Heavy (15), leaving a Medium Wound"
    ]
    assert patient.wounds.bruises == {"heavy": 1}
    assert patient.wounds.medium == 1
    monkeypatch.setattr(dice, "stress_die", _die(15))
    harm.roll_bruises(None, patient, random.Random())
    assert patient.wounds.bruises == {"medium": 1}
    assert (patient.wounds.light, patient.wounds.medium) == (0, 1)
    # The season's healing leaves no second wound either.
    assert harm.heal_bruises(patient) == []
    assert (patient.wounds.light, patient.wounds.medium) == (0, 1)


def test_a_bruise_short_of_its_ease_factor_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patient = _patient(stamina=0)
    patient.wounds.bruises = {"medium": 1, "light": 1}
    monkeypatch.setattr(dice, "stress_die", _die(11, 10))
    lines = harm.roll_bruises(None, patient, random.Random())
    assert lines == ["Medium Bruise holds (11)", "Light Bruise heals (10)"]
    assert patient.wounds.bruises == {"medium": 1}


def test_the_recovery_roll_form_rolls_bruises_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = everything_saga()
    patient = saga.characters[0]
    patient.wounds = Wounds(bruises={"heavy": 1})
    monkeypatch.setattr(dice, "stress_die", _die(30))
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    shown = form.apply({"which": "all", "aid": 0})
    assert isinstance(shown, Confirm)
    assert "Heavy Bruise improves to Medium" in shown.question
    shown.apply()
    assert patient.wounds.bruises == {"medium": 1}
    assert patient.wounds.light == 1


def test_the_worst_roll_leaves_bruises_alone_and_is_not_offered_for_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saga = everything_saga()
    patient = saga.characters[0]
    patient.wounds = Wounds(bruises={"heavy": 1})
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    which = next(f for f in form.fields() if f.key == "which")
    assert "worst" not in [value for value, _ in which.options or []]
    # With a wound too, the worst roll is the wound's alone.
    patient.wounds = Wounds(light=1, bruises={"heavy": 1})
    monkeypatch.setattr(dice, "stress_die", _die(30))
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    shown = form.apply({"which": "worst", "aid": 0})
    assert isinstance(shown, Confirm)
    assert "Bruise" not in shown.question
    shown.apply()
    assert patient.wounds.bruises == {"heavy": 1}


def test_all_rolls_both_wounds_and_bruises(monkeypatch: pytest.MonkeyPatch) -> None:
    saga = everything_saga()
    patient = saga.characters[0]
    patient.wounds = Wounds(medium=1, bruises={"light": 1})
    monkeypatch.setattr(dice, "stress_die", _die(30, 30))
    form = health.recovery_form(saga, patient)
    assert isinstance(form, Form)
    shown = form.apply({"which": "all", "aid": 0})
    assert isinstance(shown, Confirm)
    shown.apply()
    assert (patient.wounds.light, patient.wounds.medium) == (1, 0)
    assert patient.wounds.bruises == {}


def test_a_dead_character_s_bruises_are_not_rolled() -> None:
    patient = _patient(stamina=0, dead=True)
    patient.wounds.bruises = {"heavy": 1}
    assert harm.roll_bruises(None, patient, random.Random()) == []
    assert patient.wounds.light == 0


def test_a_fatal_bruise_improves_to_an_incapacitating_one_still_knocked_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    patient = _patient(stamina=0)
    patient.wounds.bruises = {"fatal": 1}
    monkeypatch.setattr(dice, "stress_die", _die(15))
    lines = harm.roll_bruises(None, patient, random.Random())
    assert lines == [
        "Fatal Bruise improves to Incapacitating (15), leaving an Incapacitating Wound"
    ]
    assert patient.wounds.incapacitated and harm.knocked_out(patient.wounds)
    # An Incapacitating wound already there is the one it leaves.
    again = _patient(stamina=0, incapacitated=True)
    again.wounds.bruises = {"fatal": 1}
    monkeypatch.setattr(dice, "stress_die", _die(15))
    assert harm.roll_bruises(None, again, random.Random()) == [
        "Fatal Bruise improves to Incapacitating (15)"
    ]


def test_an_older_save_s_bruises_have_left_no_wound() -> None:
    wounds = Wounds.from_dict({"bruises": {"heavy": 1}})
    assert wounds.spent_bruises == {}


def test_take_harm_is_kept_only_when_confirmed(monkeypatch):
    saga = everything_saga()
    patient = saga.characters[0]
    monkeypatch.setattr(dice, "stress_die", _die(9, 1))
    form = health.take_harm_form(saga, patient)
    assert isinstance(form, Form)
    shown = form.apply({"kind": harm.INJURY, "bonus": 6, "coverage": "1"})
    assert isinstance(shown, Confirm)
    assert not body.states(patient.wounds)  # not yet
    shown.apply()
    assert body.states(patient.wounds) or patient.wounds.dead
    assert patient.diary[-1].name.startswith("An injury")


def test_wounds_and_fatigue_reach_the_casting_score():
    saga = everything_saga()
    magus = next(c for c in saga.characters if c.type == "magus")
    before = casting.casting_score(magus, "Creo", "Ignem").total
    magus.wounds = Wounds(medium=1)
    magus.fatigue_level = "weary"
    after = casting.casting_score(magus, "Creo", "Ignem")
    labels = {line.label: line.amount for line in after.lines}
    assert labels["Wounds"] == -3 and labels["Fatigue"] == -1
    assert after.total == before - 4


def test_an_animal_s_natural_protection_is_in_its_soak():
    hound = Character(
        id="d", name="Fang", type="grog", animal=AnimalForm(species="Dog")
    )
    lines = {line.label: line.amount for line in derived.soak(hound).lines}
    assert lines["Natural Protection"] == 1


def test_a_familiar_s_bronze_cord_and_the_lab_s_health_help():
    saga = everything_saga()
    magus = next(c for c in saga.characters if c.type == "magus")
    familiar = saga.familiar_of(magus.id)
    if familiar is None:
        familiar = Familiar(id="fam", name="Corvus", character_id=magus.id)
        saga.familiars.append(familiar)
    familiar.bronze_cord = 2
    terms = {
        line.label: line.amount
        for line in recovery.total(saga, magus, WoundState("light")).lines
    }
    assert terms["Bronze Cord"] == 2


def test_the_season_writes_each_wounded_character_s_recovery():
    from ars_magica_manager.seasons.healing import season_healing

    saga = everything_saga()
    patient = saga.characters[0]
    patient.wounds = Wounds(light=1)
    lines = season_healing(saga, random.Random(2))
    assert [line.character_id for line in lines] == [patient.id]
    assert patient.diary[-1].name.startswith("Recovery: ")
