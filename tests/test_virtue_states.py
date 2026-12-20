"""Virtues in a state (ADR 0002): Ríastradh, Dream Magic and Living Ghost
each carry a Condition in the virtue catalog, which the player enters and
leaves; its penalty effect holds only while the Condition does."""

import random
from types import SimpleNamespace

import pytest

from ars_magica_manager import catalog, disputations, health
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.commands import Act, Confirm, Form, Refuse
from ars_magica_manager.forms import certamen_duel
from ars_magica_manager.forms import condition as condition_forms
from ars_magica_manager.forms import galdor as galdor_forms
from ars_magica_manager.forms import heartbeast as heartbeast_forms
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.forms import virtue_states as state_forms
from ars_magica_manager.forms.more import available
from ars_magica_manager.models import (
    IN_HEARTBEAST,
    Ability,
    Character,
    Characteristics,
    Combatant,
    Fight,
    FightSide,
    HeartbeastAnimal,
    Modifier,
    Saga,
    SpellEffect,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import bjornaer as bj
from ars_magica_manager.rules import body, certamen, derived, harm
from ars_magica_manager.rules import fight as fight_rules
from ars_magica_manager.rules import virtue_states as states
from ars_magica_manager.rules.dice import DieResult
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.sheets import character as sheet


def _with(*vf_ids: str) -> Character:
    character = Character(id="c", name="Conall", type="companion")
    character.virtues_flaws = [VirtueFlawInstance(vf_id=v) for v in vf_ids]
    return character


def _penalties(character: Character) -> tuple[int, int]:
    return (
        derived.wound_penalty(
            character.wounds, character.virtues_flaws, conditions=character.conditions
        ),
        derived.fatigue_penalty(
            character.fatigue_level,
            character.virtues_flaws,
            conditions=character.conditions,
        ),
    )


@pytest.mark.parametrize(
    ("vf_id", "condition"),
    [
        ("vf_r_astradh", "Ríastradh"),
        ("vf_dream_magic", "Dream Magic"),
        ("vf_living_ghost", "Living Ghost"),
    ],
)
def test_each_virtue_carries_its_condition_in_the_catalog(
    vf_id: str, condition: str
) -> None:
    state = catalog.load_virtue_flaw_catalog_by_id()[vf_id].state
    assert state is not None
    assert state.kind == "condition"
    assert state.condition == condition


def test_only_the_four_virtues_carry_a_state() -> None:
    assert {v.id for v in catalog.load_virtue_flaw_catalog() if v.state} == {
        "vf_r_astradh",
        "vf_dream_magic",
        "vf_living_ghost",
        "vf_guardian_angel",
    }


def test_a_character_has_the_states_of_their_virtues() -> None:
    assert [v.id for v in states.states(_with("vf_r_astradh", "vf_tough"))] == [
        "vf_r_astradh"
    ]
    assert states.states(_with("vf_tough")) == []


def test_the_riastradh_ignores_fatigue_penalties_only_while_it_holds() -> None:
    conall = _with("vf_r_astradh")
    conall.fatigue_level = "dazed"
    conall.wounds.medium = 1
    assert _penalties(conall) == (-3, -5)
    entered = states.enter(conall, "vf_r_astradh")
    assert entered.name == "Ríastradh"
    assert entered.virtue_id == "vf_r_astradh"
    assert states.holding(conall, "vf_r_astradh") is entered
    assert _penalties(conall) == (-3, 0)
    assert states.leave(conall, "vf_r_astradh") is entered
    assert states.holding(conall, "vf_r_astradh") is None
    assert _penalties(conall) == (-3, -5)


def test_a_dream_traveller_leaves_their_body_s_wounds_and_fatigue_behind() -> None:
    raisa = _with("vf_dream_magic")
    raisa.fatigue_level = "tired"
    raisa.wounds.light = 2
    states.enter(raisa, "vf_dream_magic")
    assert _penalties(raisa) == (0, 0)


def test_a_state_ignores_a_penalty_a_flaw_makes_worse() -> None:
    conall = _with("vf_r_astradh", "vf_low_tolerance")
    conall.fatigue_level = "dazed"
    assert _penalties(conall)[1] < -5
    states.enter(conall, "vf_r_astradh")
    assert _penalties(conall)[1] == 0


@pytest.mark.parametrize(
    ("applies_to", "multiplier"), [("wound_penalty", 0.5), ("soak", 0)]
)
def test_a_condition_ignores_only_a_penalty_and_only_outright(
    applies_to: str, multiplier: float
) -> None:
    with pytest.raises(ValueError, match="ignores a penalty"):
        SpellEffect(
            kind="condition",
            condition="Odd",
            modifiers=[Modifier(applies_to=applies_to, multiplier=multiplier)],
        )


def test_the_conditions_section_says_a_penalty_is_ignored() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    assert condition_forms.table(conall).rows[0][3] == "Fatigue level penalty ignored"


def test_a_state_s_modifiers_are_its_own() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    catalog_state = catalog.load_virtue_flaw_catalog_by_id()["vf_r_astradh"].state
    assert catalog_state is not None
    assert conall.conditions[0].modifiers[0] is not catalog_state.modifiers[0]


def test_a_state_held_after_its_virtue_is_gone_can_still_be_left() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    conall.virtues_flaws = []
    page = _page(conall)
    assert available("virtue_state", page)
    leave = state_forms.state_step(page.saga, conall)
    assert isinstance(leave, Confirm)
    assert (leave.question, leave.yes_label) == ("Leave Ríastradh?", "Leave")
    leave.apply()
    assert conall.conditions == []


def test_a_living_ghost_ignores_wound_and_fatigue_penalties() -> None:
    graculus = _with("vf_living_ghost")
    graculus.fatigue_level = "dazed"
    graculus.wounds.heavy = 3
    graculus.wounds.medium = 2
    states.enter(graculus, "vf_living_ghost")
    assert _penalties(graculus) == (0, 0)


def test_entering_twice_keeps_one_condition() -> None:
    conall = _with("vf_r_astradh")
    first = states.enter(conall, "vf_r_astradh")
    assert states.enter(conall, "vf_r_astradh") is first
    assert len(conall.conditions) == 1


def test_a_virtue_the_character_lacks_has_no_state_to_enter() -> None:
    with pytest.raises(ValueError, match="Ríastradh"):
        states.enter(_with("vf_tough"), "vf_r_astradh")


def test_the_sheet_and_rolls_count_the_state() -> None:
    conall = _with("vf_r_astradh")
    conall.fatigue_level = "dazed"
    conall.characteristics.presence = 9
    before = certamen.certamen_totals(conall, "Creo", "Ignem").attack_technique
    assert ("Dazed", -5, True) in sheet.fatigue_track(conall)
    states.enter(conall, "vf_r_astradh")
    assert ("Dazed", 0, True) in sheet.fatigue_track(conall)
    after = certamen.certamen_totals(conall, "Creo", "Ignem").attack_technique
    assert after == before + 5


def test_leaving_a_state_not_held_does_nothing() -> None:
    assert states.leave(_with("vf_r_astradh"), "vf_r_astradh") is None


def _page(character: Character) -> page_forms.Page:
    saga = Saga(id="s", name="S", characters=[character])
    return page_forms.page_for(saga, NodeKind.CHARACTER, character_id=character.id)


def test_more_offers_the_state_only_to_a_character_with_one() -> None:
    conall = _with("vf_r_astradh")
    page = _page(conall)
    assert available("virtue_state", page)
    assert "virtue_state" not in {i.action for i in menu_forms.placed(page, "Health")}
    conall.virtues_flaws = [VirtueFlawInstance(vf_id="vf_tough")]
    assert not available("virtue_state", page)
    assert isinstance(state_forms.state_step(page.saga, conall), Refuse)


def test_one_state_is_entered_then_left_on_a_yes() -> None:
    conall = _with("vf_r_astradh")
    enter = state_forms.state_step(Saga(id="s", name="S"), conall)
    assert isinstance(enter, Confirm)
    assert (enter.question, enter.yes_label) == ("Enter Ríastradh?", "Enter")
    enter.apply()
    assert states.holding(conall, "vf_r_astradh") is not None
    leave = state_forms.state_step(Saga(id="s", name="S"), conall)
    assert isinstance(leave, Confirm)
    assert (leave.question, leave.yes_label) == ("Leave Ríastradh?", "Leave")
    leave.apply()
    assert conall.conditions == []


def test_with_two_states_the_player_chooses_which() -> None:
    raisa = _with("vf_dream_magic", "vf_living_ghost")
    states.enter(raisa, "vf_living_ghost")
    form = state_forms.state_step(Saga(id="s", name="S"), raisa)
    assert isinstance(form, Form)
    [field] = form.fields()
    assert field.options == [
        ("Enter Dream Magic", "vf_dream_magic"),
        ("Leave Living Ghost", "vf_living_ghost"),
    ]
    assert form.help_id == "virtue-states"
    form.apply({"state": "vf_dream_magic"})
    form.apply({"state": "vf_living_ghost"})
    assert [c.name for c in raisa.conditions] == ["Dream Magic"]


def test_health_offers_the_one_unheld_state_by_name() -> None:
    conall = _with("vf_r_astradh")
    offer = state_forms.health_offer(conall)
    assert offer is not None
    assert offer.label == "Enter Ríastradh"
    act = offer.step()
    assert isinstance(act, Act)
    act.apply()
    assert states.holding(conall, "vf_r_astradh") is not None
    assert state_forms.health_offer(conall) is None


def test_health_offers_a_choice_among_two_unheld_states_only() -> None:
    raisa = _with("vf_dream_magic", "vf_living_ghost", "vf_r_astradh")
    states.enter(raisa, "vf_r_astradh")
    offer = state_forms.health_offer(raisa)
    assert offer is not None
    assert offer.label == "Enter a State"
    form = offer.step()
    assert isinstance(form, Form)
    [field] = form.fields()
    assert field.options == [
        ("Dream Magic", "vf_dream_magic"),
        ("Living Ghost", "vf_living_ghost"),
    ]
    form.apply({"state": "vf_living_ghost"})
    form.apply({"state": "vf_living_ghost"})
    assert [c.name for c in raisa.conditions] == ["Ríastradh", "Living Ghost"]


def test_a_character_without_a_state_has_no_health_offer() -> None:
    assert state_forms.health_offer(_with("vf_tough")) is None


def test_the_held_states_name_their_note_and_leave_them() -> None:
    raisa = _with("vf_dream_magic", "vf_r_astradh")
    assert state_forms.held(raisa) == []
    states.enter(raisa, "vf_r_astradh")
    states.enter(raisa, "vf_dream_magic")
    held = state_forms.held(raisa)
    assert [(h.title, h.note, h.leave_label) for h in held] == [
        ("Ríastradh", "Fatigue level penalty ignored", "Leave Ríastradh"),
        (
            "Dream Magic",
            "Total Wound penalty ignored; Fatigue level penalty ignored",
            "Leave Dream Magic",
        ),
    ]
    held[0].leave.apply()
    [alone] = state_forms.held(raisa)
    assert (alone.title, alone.leave_label) == ("Dream Magic", "Leave")


def _ulf_in_wolf_shape() -> Character:
    ulf = Character(id="u", name="Ulf", type="magus")
    ulf.virtues_flaws = [VirtueFlawInstance(bj.HEARTBEAST)]
    ulf.abilities = [Ability(bj.ABILITY, xp=ability_xp(4))]
    ulf.heartbeast = HeartbeastAnimal(
        species="Wolf", characteristics=Characteristics(2, 0, -1, 3, -2, 0, 2, 2)
    )
    ulf.shape = IN_HEARTBEAST
    return ulf


def test_a_state_held_in_heartbeast_shape_names_itself_on_its_leave() -> None:
    ulf = _ulf_in_wolf_shape()
    ulf.virtues_flaws.append(VirtueFlawInstance("vf_r_astradh"))
    states.enter(ulf, "vf_r_astradh")
    [held] = state_forms.held(ulf)
    assert held.leave_label == "Leave Ríastradh"
    ulf.shape = ""
    [held] = state_forms.held(ulf)
    assert held.leave_label == "Leave"


def test_the_shape_s_band_words_name_it_and_its_casting_penalty() -> None:
    # No words and no gestures in animal shape: rules.casting's WORDS and
    # GESTURES "None", -10 and -5.
    ulf = _ulf_in_wolf_shape()
    assert heartbeast_forms.band_words(ulf) == ("In Wolf Shape", "casting at −15")
    ulf.shape = ""
    assert heartbeast_forms.band_words(ulf) is None


def test_a_state_whose_virtue_is_gone_is_still_held_and_left() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    conall.virtues_flaws = []
    assert state_forms.health_offer(conall) is None
    [held] = state_forms.held(conall)
    held.leave.apply()
    assert conall.conditions == []


def test_the_conditions_section_names_the_virtue_a_state_comes_from() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    assert condition_forms.table(conall).rows[0][1] == "Ríastradh (Virtue)"
    assert "leaves it with Leave, on the state band" in condition_forms.info(conall, 0)


def test_falling_unconscious_ends_the_riastradh_and_says_so() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    conall.fatigue_level = "unconscious"
    assert states.end_at_unconscious(conall) == [
        "Conall's Ríastradh ends (Unconscious)."
    ]
    assert states.holding(conall, "vf_r_astradh") is None
    assert states.end_at_unconscious(conall) == []
    conall.fatigue_level = "dazed"  # the Fatigue taken back: still ended
    assert _penalties(conall)[1] == -5


def test_short_of_unconscious_or_incapacitated_the_riastradh_holds() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    conall.fatigue_level = "dazed"
    body.add_wound(
        conall.wounds, body.Dealt("incapacitating", body.INJURY, crushing=None)
    )
    assert conall.wounds.incapacitated
    assert states.end_at_unconscious(conall) == []
    assert states.holding(conall, "vf_r_astradh") is not None


def test_falling_unconscious_leaves_other_states_alone() -> None:
    raisa = _with("vf_dream_magic", "vf_living_ghost")
    states.enter(raisa, "vf_dream_magic")
    states.enter(raisa, "vf_living_ghost")
    raisa.fatigue_level = "unconscious"
    assert states.end_at_unconscious(raisa) == []
    assert len(raisa.conditions) == 2


def _fight(character: Character) -> tuple[Saga, Fight]:
    fight = Fight(
        "Ford",
        sides=[
            FightSide(
                "Ours",
                combatants=[Combatant("Conall", "character", "c", id="conall")],
            ),
            FightSide("Theirs", combatants=[Combatant("Brigand", id="brigand")]),
        ],
    )
    return Saga(id="s", name="S", fights=[fight], characters=[character]), fight


def test_exertion_to_unconscious_in_a_fight_ends_the_riastradh() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    conall.fatigue_level = "dazed"
    saga, fight = _fight(conall)
    rng = random.Random(1)
    fight_rules.begin(saga, fight, rng)
    if fight_rules.actor(saga, fight).id != "conall":  # type: ignore[union-attr]
        fight_rules.play(saga, fight, fight_rules.Blow(fight_rules.WAIT), rng)
    played = fight_rules.play(
        saga, fight, fight_rules.Blow(fight_rules.EXERTION, "brigand"), rng
    )
    assert played.actor == "conall"
    assert conall.fatigue_level == "unconscious"
    assert "Conall's Ríastradh ends (Unconscious)." in played.lines
    assert states.holding(conall, "vf_r_astradh") is None
    assert any(
        "Conall's Ríastradh ends (Unconscious)." in entry.lines for entry in fight.log
    )


def test_fatigue_lost_out_of_a_fight_to_unconscious_ends_the_riastradh() -> None:
    # Rituals, deprivation, vigils, travel and the rest lose it this way.
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    conall.fatigue_level = "tired"
    said: list[str] = []
    harm.lose_fatigue(conall, long_term=True, said=said)
    assert len(conall.conditions) == 1 and said == []
    harm.lose_fatigue(conall, long_term=True, said=said)
    assert conall.conditions == []
    assert said == ["Conall's Ríastradh ends (Unconscious)."]


def test_fatigue_lost_while_already_unconscious_ends_a_riastradh_still_held() -> None:
    conall = _raging("unconscious")
    said: list[str] = []
    assert harm.lose_fatigue(conall, long_term=False, said=said)
    assert conall.conditions == []
    assert said == ["Conall's Ríastradh ends (Unconscious)."]


def _raging(level: str = "dazed", character: Character | None = None) -> Character:
    raging = character or _with("vf_r_astradh")
    if character is not None:
        raging.virtues_flaws.append(VirtueFlawInstance("vf_r_astradh"))
    states.enter(raging, "vf_r_astradh")
    raging.fatigue_level = level  # type: ignore[assignment]
    return raging


ENDS = "Conall's Ríastradh ends (Unconscious)."


def test_take_harm_cancelled_keeps_the_riastradh_and_kept_says_it_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conall = _raging()
    saga = Saga(id="s", name="S", characters=[conall])
    monkeypatch.setattr(harm, "_stamina_check", lambda *a, **k: ("1", False))
    form = health.take_harm_form(saga, conall)
    assert isinstance(form, Form)
    values = {"kind": harm.DEPRIVATION, "deprived": "air", "periods": 1}
    shown = form.apply(values)
    assert isinstance(shown, Confirm)
    assert ENDS in shown.question
    # Cancelled: nothing changes, the state included.
    assert conall.fatigue_level == "dazed" and len(conall.conditions) == 1
    shown = form.apply(values)
    assert isinstance(shown, Confirm)
    shown.apply()
    assert conall.fatigue_level == "unconscious" and conall.conditions == []
    assert ENDS in conall.diary[-1].details


def test_certamen_lost_to_unconscious_ends_the_riastradh_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conall = _raging(character=Character(id="c", name="Conall", type="magus"))
    rival = Character(id="r", name="Carolus", type="magus")
    saga = Saga(id="s", name="S", characters=[conall, rival])
    played = SimpleNamespace(
        fatigue_lost=(1, 0),
        vis_spent=({}, {}),
        winner=rival,
        how="a fall",
        lines=[],
        rolls=[],
    )
    monkeypatch.setattr(certamen_duel.cd, "play", lambda *a, **k: played)
    said = certamen_duel.duel(
        saga, conall, {"rival": "r", "take_fatigue": True}, random.Random(1)
    )
    assert ENDS in said
    assert conall.conditions == []
    assert ENDS in conall.diary[-1].details


def test_a_disputatio_that_tires_to_unconscious_ends_the_riastradh_in_the_diary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conall = _raging("tired")
    other = Character(id="o", name="Odo", type="companion")
    saga = Saga(id="s", name="S", characters=[conall, other])
    monkeypatch.setattr(
        disputations.disputatio,
        "over_exertion",
        lambda *a, **k: (0, 2, DieResult(value=0, faces=(0,), stress=True)),
    )
    form = disputations.disputatio_form(saga, conall, random.Random(3))
    assert isinstance(form, Form)
    keep = form.apply({f.key: f.value for f in form.fields()})
    assert isinstance(keep, Confirm)
    keep.apply()
    assert conall.conditions == []
    assert ENDS in conall.diary[-1].details


def test_a_galdor_song_held_to_unconscious_ends_the_riastradh_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conall = _raging()
    monkeypatch.setattr(galdor_forms.galdor, "holds_song", lambda *a: (True, True))
    monkeypatch.setattr(
        galdor_forms.dice, "stress_die", lambda *a, **k: DieResult(5, (5,))
    )
    said, _zeroes, held = galdor_forms._hold(Saga(id="s", name="S"), conall, 1, None)  # type: ignore[arg-type]
    assert held and ENDS in said
    assert conall.conditions == []
