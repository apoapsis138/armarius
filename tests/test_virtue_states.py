"""Virtues in a state (ADR 0002): Ríastradh, Dream Magic and Living Ghost
each carry a Condition in the virtue catalog, which the player enters and
leaves; its penalty effect holds only while the Condition does."""

import pytest

from ars_magica_manager import catalog
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.commands import Confirm, Form, Refuse
from ars_magica_manager.forms import condition as condition_forms
from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import page as page_forms
from ars_magica_manager.forms import virtue_states as state_forms
from ars_magica_manager.forms.more import available
from ars_magica_manager.models import (
    Character,
    Modifier,
    Saga,
    SpellEffect,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import certamen, derived
from ars_magica_manager.rules import virtue_states as states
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


def test_only_the_three_virtues_carry_a_state() -> None:
    assert {v.id for v in catalog.load_virtue_flaw_catalog() if v.state} == {
        "vf_r_astradh",
        "vf_dream_magic",
        "vf_living_ghost",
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
    assert "virtue_state" in {i.action for i in menu_forms.placed(page, "Health")}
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


def test_the_conditions_section_names_the_virtue_a_state_comes_from() -> None:
    conall = _with("vf_r_astradh")
    states.enter(conall, "vf_r_astradh")
    assert condition_forms.table(conall).rows[0][1] == "Ríastradh (Virtue)"
    assert "leaves it with Enter or Leave a State" in condition_forms.info(conall, 0)
