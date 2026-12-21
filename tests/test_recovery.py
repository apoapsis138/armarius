"""Wounds that heal and harm from more than weapons (DE pp. 403-407),
with Lords of Men's bruises: the Recovery Total, the rolls, a season's
healing, Take Harm, and the penalties reaching casting."""

from __future__ import annotations

import random
from copy import deepcopy

import pytest
from support import everything_saga

from ars_magica_manager import health, seasons
from ars_magica_manager.commands import Confirm, Form
from ars_magica_manager.forms import season_dice
from ars_magica_manager.models import (
    Ability,
    AnimalForm,
    Character,
    Characteristics,
    Condition,
    Covenant,
    Disease,
    Familiar,
    Modifier,
    Saga,
    VirtueFlawInstance,
    Wounds,
    WoundState,
)
from ars_magica_manager.models.common import AuraRealm
from ars_magica_manager.rules import (
    battle_transformation,
    body,
    casting,
    conditions,
    derived,
    dice,
    disease,
    fatigue,
    harm,
    recovery,
    sites,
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
    edited = body.with_counts(wounds, light=1, medium=0, heavy=0, incapacitating=0)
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
        body.add_wound(wounds, body.Dealt._make(("dead", "injury", None)))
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
    monkeypatch.setattr(dice, "stress_die", _die(5, 10))
    [worse] = recovery.roll_now(None, patient, random.Random())
    assert isinstance(worse, recovery.Roll)
    assert worse.after == "incapacitating" and patient.wounds.crisis == 1
    [better] = recovery.roll_now(None, patient, random.Random())
    assert isinstance(better, recovery.Roll)
    assert better.after == "heavy"  # 10 - 1 reaches 9
    dying = _patient(stamina=0, incapacitated=True)
    monkeypatch.setattr(dice, "stress_die", _die(0))
    recovery.roll_now(None, dying, random.Random())
    assert dying.wounds.dead


def test_a_death_on_the_recovery_roll_writes_the_dated_entry(monkeypatch):
    dying = _patient(stamina=0, incapacitated=True)
    saga = Saga(id="s", name="S", characters=[dying])
    saga.current_year, saga.current_season = 1220, "Winter"
    monkeypatch.setattr(dice, "stress_die", _die(0))
    recovery.roll_now(saga, dying, random.Random())
    assert [(e.year, e.season, e.name, e.details) for e in dying.diary] == [
        (1220, "Winter", "Died", "An Incapacitating wound")
    ]


@pytest.mark.parametrize("second_die, heavy, dead", [(1, 0, True), (10, 2, False)])
def test_manual_recovery_roll_applies_to_every_incapacitating_wound(
    monkeypatch: pytest.MonkeyPatch, second_die: int, heavy: int, dead: bool
) -> None:
    """One roll for the character: 0 kills and 9 improves all (DE p. 405)."""
    patient = _patient(stamina=0)
    body.add_wounds(patient.wounds, heavy=0, incapacitating=2)
    rng = random.Random()
    monkeypatch.setattr(dice, "stress_die", _die(8, 8))
    assert len(recovery.roll_now(None, patient, rng)) == 1
    assert (patient.wounds.incapacitating, patient.wounds.crisis) == (2, 1)

    monkeypatch.setattr(dice, "stress_die", _die(second_die, second_die))
    assert len(recovery.roll_now(None, patient, rng)) == 1
    assert (patient.wounds.incapacitating, patient.wounds.crisis) == (0, 0)
    assert (patient.wounds.heavy, patient.wounds.dead) == (heavy, dead)


def test_scheduled_recovery_rolls_twice_for_the_character_over_one_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both wounds hold at 8 and improve at 9 on the second roll (DE p. 405)."""
    patient = _patient(stamina=0)
    body.add_wounds(patient.wounds, heavy=0, incapacitating=2)
    monkeypatch.setattr(dice, "stress_die", _die(8, 10, 10, 10))
    played = recovery.advance_recovery(None, patient, 1, random.Random())

    assert played.rolls == ["Day 0.5: Worse (8)", "Day 1: Improves to Heavy (9)"]
    assert (
        patient.wounds.incapacitating,
        patient.wounds.heavy,
        patient.wounds.crisis,
    ) == (0, 2, 0)


def test_a_season_heals_light_wounds_and_rests_fatigue():
    patient = _patient(stamina=3, light=2)
    patient.fatigue_level = "tired"
    patient.long_term_fatigue = 2
    played = recovery.season(None, patient, random.Random(4))
    assert patient.fatigue_level == "fresh" and patient.long_term_fatigue == 0
    assert played.rolls  # weekly rolls were made
    assert patient.wounds.light + patient.wounds.medium <= 2


def test_recovery_carries_partial_intervals_through_a_setback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Wounds recover simultaneously, each at its own interval (DE p. 405)."""
    patient = _patient(stamina=0, light=1, heavy=1)
    saga = Saga(id="s", name="S", characters=[patient])
    monkeypatch.setattr(dice, "stress_die", _die(2))
    rng = random.Random(4)

    assert recovery.advance_recovery(saga, patient, 5, rng).rolls == []
    saga.season_day = 5
    assert recovery.advance_recovery(saga, patient, 5, rng).rolls == [
        "Day 7: Light wound worsens (2)"
    ]
    assert [(state.severity, state.days) for state in body.states(patient.wounds)] == [
        ("medium", 3),
        ("heavy", 10),
    ]


def test_the_troupes_recovery_is_the_same_across_split_day_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All wounds recover on their own intervals (DE p. 405)."""
    first, second = _patient(stamina=0, light=1), _patient(stamina=0, medium=1)
    second.id = "second"
    split = Saga(id="s", name="S", characters=[first, second])
    whole = deepcopy(split)
    monkeypatch.setattr(dice, "stress_die", _die(2, 2))
    rng = random.Random(4)
    seasons.pass_days(split, 5, rng)
    seasons.pass_days(split, 5, rng)
    seasons.pass_days(whole, 10, rng)
    assert split.season_day == whole.season_day == 10
    assert [c.wounds for c in split.characters] == [c.wounds for c in whole.characters]
    assert [
        (s.severity, s.days) for c in split.characters for s in body.states(c.wounds)
    ] == [
        ("medium", 3),
        ("medium", 10),
    ]


def test_a_fatal_crisis_stops_recovery_before_slower_rolls_on_that_tick(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Critical disease rolls twice a day (Art & Academe p. 47)."""
    patient = _patient(stamina=0, light=1, states=[WoundState("light", days=6)])
    patient.wounds.diseases = [Disease("Ague", level="Critical")]
    saga = Saga(id="s", name="S", characters=[patient])
    monkeypatch.setattr(dice, "stress_die", _die(4, 0))

    played = recovery.advance_recovery(saga, patient, 2, random.Random())

    assert played.died and patient.wounds.dead
    assert played.rolls[0].startswith("Day 0.5: Ague, in Crisis:")
    assert played.rolls[1].startswith("Day 1: Ague, in Crisis:")
    assert len(played.rolls) == 2
    assert body.states(patient.wounds)[0].days == 7


def test_each_roll_on_a_shared_day_has_its_own_dice_attribution() -> None:
    patient = _patient(light=2)
    saga = Saga(id="s", name="S", characters=[patient])
    faces = season_dice.Faces(random.Random(4), every=True)
    label = f"{patient.name}'s recovery: light"
    faces.give(season_dice.Row((label, 0), "stress die"), None)
    faces.give(season_dice.Row((label, 1), "stress die"), [6])

    seasons.pass_days(saga, 7, season_dice.SeasonDice(faces))

    first, second, _ = patient.diary[-1].details.splitlines()
    assert first.endswith("(rolled by the app)")
    assert second.endswith("(entered by the storyguide)")


def test_the_diary_keeps_a_run_of_worse_rolls_on_one_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An Incapacitated character rolls twice a day (DE p. 405): a run of
    rolls that leave them no better is one Diary line, not one a roll."""
    patient = _patient(stamina=2, incapacitated=True)
    saga = Saga(id="s", name="S", characters=[patient])
    monkeypatch.setattr(dice, "stress_die", _die(4, 4, 4, 4, 20))

    seasons.pass_days(saga, 3, random.Random(4))

    lines = patient.diary[-1].details.splitlines()
    assert lines[0] == "Days 0.5–2: Worse on 4 rolls (totals 3 to 6)"
    assert lines[1].startswith("Day 2.5: Improves to Heavy")


def test_a_twice_daily_crisis_precedes_another_characters_weekly_roll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recovery is simultaneous (DE p. 405), with a Crisis due twice a day (A&A p. 47)."""
    patient = _patient(stamina=0, light=1, states=[WoundState("light", days=6)])
    medic = Character(
        id="medic",
        name="Medic",
        type="companion",
        covenant_id=patient.covenant_id,
        abilities=[Ability("Chirurgy", xp=ability_xp(6))],
        wounds=Wounds(diseases=[Disease("Ague", level="Critical")]),
    )
    saga = Saga(id="s", name="S", characters=[patient, medic], season_day=6)
    monkeypatch.setattr(dice, "stress_die", _die(5, 0, 4))

    seasons.pass_days(saga, 1, random.Random(4))

    assert medic.wounds.dead
    assert (
        "Day 7: Light wound holds (+3 to its next rolls) (4)"
        in patient.diary[-1].details
    )


def test_a_wound_worsened_to_incapacitating_rolls_on_the_next_half_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two rolls a day start as soon as a wound is Incapacitating (DE p. 405)."""
    patient = _patient(heavy=1, states=[WoundState("heavy", days=90)])
    saga = Saga(id="s", name="S", characters=[patient], season_day=1)
    monkeypatch.setattr(dice, "stress_die", _die(2, 10))
    rng = random.Random()

    assert recovery.advance_recovery(saga, patient, 1, rng).rolls == [
        "Day 2: Heavy wound worsens (3)",
    ]
    assert patient.wounds.incapacitated
    saga.season_day = 2
    assert recovery.advance_recovery(saga, patient, 1, rng).rolls == [
        "Day 2.5: Improves to Heavy (11)",
    ]
    assert [(state.severity, state.days) for state in body.states(patient.wounds)] == [
        ("heavy", 0.5),
    ]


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


@pytest.mark.parametrize(
    "books, content_only, expected",
    [
        ([], [], (2, 0, 0)),
        (["RoP:I"], ["RoP:I"], (2, 0, 0)),
        (["RoP:I"], [], (1, 1, 1)),
    ],
)
def test_shared_recovery_observes_the_infernal_rule_only_when_in_play(
    monkeypatch, books, content_only, expected
):
    saga = everything_saga()
    saga.books_in_play, saga.content_only = books, content_only
    patient = _patient(stamina=0)
    saga.characters.append(patient)
    covenant = saga.covenant("cov1")
    assert covenant is not None
    covenant.aura, covenant.aura_realm, covenant.boons_hooks = 2, "Infernal", []
    for source in ("injury", "disease"):
        body.add_wound(patient.wounds, body.Dealt("incapacitating", source, False))
    patient.wounds.crisis = 1
    monkeypatch.setattr(dice, "stress_die", _die(12))
    [rolled] = recovery.roll_now(saga, patient, random.Random())
    assert isinstance(rolled, recovery.Roll)
    assert rolled.total == (9 if books and not content_only else 11)
    assert (
        patient.wounds.heavy,
        patient.wounds.incapacitating,
        patient.wounds.crisis,
    ) == expected
    if patient.wounds.incapacitating:
        assert body.states(patient.wounds)[-1].source == "disease"


@pytest.mark.parametrize(
    ("realm", "strength", "bonus", "stage"),
    [("Magic", 5, 3, ""), ("Infernal", 3, -3, "Minor"), ("Magic", 0, 0, "")],
)
def test_aura_at_home_affects_disease_recovery(
    monkeypatch: pytest.MonkeyPatch,
    realm: AuraRealm,
    strength: int,
    bonus: int,
    stage: str,
) -> None:
    """Healing and Infernal auras: RoP: Magic p. 16, RoP: The Infernal p. 12."""
    saga = everything_saga()
    patient = _patient(stamina=0, light=1, states=[WoundState("light", "poison")])
    saga.characters.append(patient)
    covenant = saga.covenant("cov1")
    assert covenant is not None
    covenant.aura, covenant.aura_realm, covenant.boons_hooks = strength, realm, []
    if strength and realm == "Magic":
        place = sites.place(saga, "drachenfels")
        assert place is not None
        place.details["alignment"] = "Healing"
        covenant.place_id = place.id
    ailment = Disease("Ague", penalty=False)
    patient.wounds.diseases = [ailment]
    plain = disease.recovery_total(None, patient, ailment, 0).total
    assert disease.recovery_total(saga, patient, ailment, 0).total == plain + bonus

    monkeypatch.setattr(dice, "stress_die", _die(30, 30))
    recovery.advance_recovery(saga, patient, 7, random.Random())
    assert ailment.level == stage
    assert patient.wounds.light == 0


def test_rest_keeps_deprivation_and_sap_the_life_fatigue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Food or water and Sap the Life hold Fatigue (DE p. 407, Against the Dark p. 116)."""
    patient = _patient(stamina=0)
    saga = Saga(id="s", name="S", characters=[patient])
    rng = random.Random()
    monkeypatch.setattr(dice, "stress_die", _die(1, 1))
    harm.apply(saga, patient, harm.DEPRIVATION, {"kind": "food", "periods": 2}, rng)
    patient.wounds.diseases = [disease.from_def(disease.SAP_THE_LIFE)]
    fatigue.tire(patient, 3, long_term=True)

    recovery.advance_recovery(saga, patient, 1, rng)
    assert (patient.fatigue_level, patient.long_term_fatigue) == ("dazed", 4)
    recovery.advance_recovery(saga, patient, 1, rng)
    assert (patient.fatigue_level, patient.long_term_fatigue) == ("dazed", 4)
    fatigue.set_fatigue(patient, "winded")
    assert patient.wounds.deprived_fatigue == 1


def test_rest_clamps_out_of_range_saved_deprivation() -> None:
    patient = Character.from_dict(
        {
            "id": "p",
            "name": "Patient",
            "type": "grog",
            "wounds": {"deprived_fatigue": -1},
        }
    )
    recovery.advance_recovery(None, patient, 1, random.Random(4))
    assert patient.fatigue_level == "fresh"
    assert patient.wounds.deprived_fatigue == 0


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
    # Five Fatigue levels to Unconscious (long-term), then a Light wound
    # that worsens to Medium (DE p. 407).
    assert starving.fatigue_level == "unconscious"
    assert starving.long_term_fatigue == 5
    assert (starving.wounds.light, starving.wounds.medium) == (0, 1)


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
    saga.rule_options[rule_options.BRUISES] = False
    assert harm.BRUISE not in harm.kinds(saga)
    del saga.rule_options[rule_options.BRUISES]
    patient = _patient(stamina=0)
    monkeypatch.setattr(dice, "stress_die", _die(9, 1))
    harm.apply(saga, patient, harm.BRUISE, {"bonus": 5}, random.Random())
    assert patient.wounds.bruises == {"heavy": 1}  # 14 - 1 = 13
    assert derived.wound_penalty(patient.wounds) == -5
    assert body.heal_bruises(patient.wounds) == ["A Heavy Bruise left a Light Wound."]
    assert patient.wounds.light == 1 and not patient.wounds.bruises


def test_day_old_bruises_leave_one_residual_wound() -> None:
    """A Heavy Bruise leaves a Light Wound (Lords of Men p. 132)."""
    patient = _patient(bruises={"heavy": 1})
    rng = random.Random()
    played = recovery.advance_recovery(None, patient, 1, rng)
    assert played.rolls == ["Day 1: A Heavy Bruise left a Light Wound."]
    assert [(state.severity, state.days) for state in body.states(patient.wounds)] == [
        ("light", 0),
    ]
    recovery.advance_recovery(None, patient, 1, rng)
    assert patient.wounds.light == 1 and not patient.wounds.bruises


def test_a_bruise_that_leaves_no_wound_still_gets_a_day_line() -> None:
    """Light bruises clear without residual wounds (Lords of Men p. 132)."""
    patient = _patient(bruises={"light": 1})
    saga = Saga(id="s", name="S", characters=[patient])

    seasons.pass_days(saga, 1, random.Random(4))
    assert not patient.wounds.bruises
    assert "Day 1: A Light Bruise healed." in patient.diary[-1].details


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
    assert body.heal_bruises(patient.wounds) == ["A Medium Bruise healed."]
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
    again = _patient(stamina=0, incapacitated=True)
    again.wounds.bruises = {"fatal": 1}
    monkeypatch.setattr(dice, "stress_die", _die(15))
    assert harm.roll_bruises(None, again, random.Random()) == [
        "Fatal Bruise improves to Incapacitating (15), leaving an Incapacitating Wound"
    ]
    assert again.wounds.incapacitating == 2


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


def test_rapid_convalescence_counts_on_an_incapacitated_characters_roll(monkeypatch):
    # Rapid Convalescence counts on an incapacitated character's roll for
    # survival too (DE p. 405).
    patient = _patient(stamina=0, incapacitated=True)
    patient.virtues_flaws = [VirtueFlawInstance("vf_rapid_convalescence")]
    monkeypatch.setattr(dice, "stress_die", _die(5))
    [rolled] = recovery.roll_now(None, patient, random.Random())
    assert isinstance(rolled, recovery.Roll)
    assert ("Rapid Convalescence", 3) in [(l.label, l.amount) for l in rolled.lines]


class _AppDice(random.Random):
    """Dice the app rolls (5s), counted as under Every die entered."""

    def __init__(self) -> None:
        super().__init__(0)
        self.label = ""
        self.entered_count = 0
        self.app_rolled = 0

    def rolling(self, label: str) -> None:
        self.label = label

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        self.app_rolled += 1
        return 5


def _medic_saga(*others: Character) -> tuple[Saga, Character]:
    patient = _patient(light=1)
    patient.abilities = [Ability("Chirurgy", xp=ability_xp(4))]
    return Saga(id="s", name="S", characters=[patient, *others]), patient


def _skilled(id_: str, score: int, covenant: str = "cov1") -> Character:
    return Character(
        id=id_,
        name=id_.title(),
        type="grog",
        covenant_id=covenant,
        abilities=[Ability("Chirurgy", xp=ability_xp(score))],
    )


def test_the_medic_is_another_covenant_mate():
    saga, patient = _medic_saga(_skilled("stranger", 5, "elsewhere"))
    assert recovery.medic(saga, patient, "Chirurgy", 7) == ("", 0)


def test_the_first_of_two_equal_medics_tends():
    saga, patient = _medic_saga(_skilled("first", 3), _skilled("second", 3))
    assert recovery.medic(saga, patient, "Chirurgy", 7) == ("First", 3)


def test_first_aid_is_spent_only_by_an_injury_s_roll_under_art_and_academe():
    tended = WoundState("light", first_aid=3)
    recovery.roll_wound(None, _patient(), tended, _AppDice())
    assert tended.first_aid == 3
    saga = Saga(id="s", name="S", books_in_play=["A&A"])
    sick = WoundState("light", "disease", first_aid=3)
    recovery.roll_wound(saga, _patient(), sick, _AppDice())
    assert sick.first_aid == 3


def test_an_incapacitated_roll_spends_first_aid_only_under_art_and_academe():
    patient = _patient(stamina=0)
    body.add_wound(patient.wounds, body.Dealt("incapacitating", "injury", False))
    patient.wounds.states[-1].first_aid = 3
    recovery.roll_now(None, patient, _AppDice())
    assert patient.wounds.states[-1].first_aid == 3


def test_a_lifelong_disease_makes_no_recovery_rolls():
    patient = _patient()
    patient.wounds.diseases = [
        Disease("Gout", level="Minor", first_level="Minor", interval=disease.LIFELONG)
    ]
    played = recovery.advance_recovery(None, patient, 7, _AppDice())
    assert played.rolls == []


def test_an_app_rolled_die_is_marked_as_the_app_s():
    patient = _patient(light=1)
    patient.wounds.states = [WoundState("light", days=6.5)]
    played = recovery.advance_recovery(None, patient, 1, _AppDice())
    assert played.dice_marks == {0: (False, True)}


def test_dying_of_an_incapacitating_wound_keeps_the_other_wounds(monkeypatch):
    patient = _patient(stamina=-3, light=1)
    body.add_wound(patient.wounds, body.Dealt("incapacitating", "injury", False))
    monkeypatch.setattr(dice, "stress_die", _die(2))
    recovery.advance_recovery(None, patient, 1, random.Random())
    assert patient.wounds.dead
    assert (patient.wounds.light, patient.wounds.incapacitating) == (1, 0)


def _self_treated(saga: Saga | None) -> list[str]:
    patient = _patient()
    patient.abilities = [Ability("Medicine", xp=ability_xp(8))]
    patient.wounds.diseases = [
        Disease(
            "Ague",
            level="Minor",
            first_level="Minor",
            severity=5,
            stable=6,
            improve=12,
            interval="week",
            days=6.5,
        )
    ]
    if saga is not None:
        saga.characters = [patient]
    return recovery.advance_recovery(saga, patient, 1, _AppDice()).rolls


def test_living_conditions_reach_a_disease_s_prognosis_only_with_a_saga():
    # Int 0 + Medicine 8 - 3 on self = 5 doesn't beat Severity 5; a Summer
    # covenant's +1 does, and the physician's treatment applies.
    assert _self_treated(None) == ["Day 0.5: Ague: 6, holds (+3 to its next rolls)."]
    saga = Saga(
        id="s",
        name="S",
        current_year=1220,
        books_in_play=["A&A"],
        covenants=[
            Covenant(id="cov1", saga_id="s", name="K", covenant_season="Summer")
        ],
    )
    assert _self_treated(saga) == ["Day 0.5: Ague: 11, holds (+3 to its next rolls)."]


def test_a_disease_s_roll_on_the_clock_counts_only_aid_that_held_the_interval():
    def rolled(aided: bool) -> list[str]:
        patient = _patient()
        patient.wounds.diseases = [
            Disease(
                "Ague",
                level="Minor",
                first_level="Minor",
                severity=5,
                stable=6,
                improve=12,
                interval="week",
                days=6.5,
            )
        ]
        if aided:
            patient.conditions = [
                Condition(
                    name="Aid",
                    duration="Moon",
                    modifiers=[Modifier(conditions.MAGICAL_AID, amount=5)],
                )
            ]
        return recovery.advance_recovery(None, patient, 1, _AppDice()).rolls

    assert rolled(True)[0] == rolled(False)[0]


def test_a_wound_s_roll_on_the_clock_counts_only_aid_that_held_the_interval():
    def rolled(aided: bool) -> str:
        patient = _patient(light=1)
        patient.wounds.states = [WoundState("light", days=6.5)]
        if aided:
            patient.conditions = [
                Condition(
                    name="Aid",
                    duration="Moon",
                    modifiers=[Modifier(conditions.MAGICAL_AID, amount=5)],
                )
            ]
        return recovery.advance_recovery(None, patient, 1, _AppDice()).rolls[0]

    assert rolled(True) == rolled(False)


def test_a_cured_disease_left_on_the_sheet_is_not_rolled():
    patient = _patient()
    patient.wounds.diseases = [
        Disease(
            "Ague",
            level="",
            first_level="Minor",
            severity=5,
            stable=6,
            improve=12,
            interval="week",
            days=6.5,
        )
    ]
    assert recovery.advance_recovery(None, patient, 1, _AppDice()).rolls == []


def _heavy(days: float = 0) -> Character:
    patient = _patient(stamina=0, heavy=1)
    patient.wounds.states = [WoundState("heavy", days=days)]
    return patient


def test_a_season_of_recovery_plays_the_whole_season_without_a_saga():
    played = recovery.season(None, _heavy(), _AppDice())
    assert played.rolls[:1] == ["Day 91: Heavy wound worsens (5)"]


def test_a_season_of_recovery_plays_only_the_days_left():
    saga = Saga(id="s", name="S", season_day=1)
    assert recovery.season(saga, _heavy(), _AppDice()).rolls == []
    over = Saga(id="s", name="S", season_day=91)
    assert recovery.season(over, _heavy(days=90.5), _AppDice()).rolls == []
