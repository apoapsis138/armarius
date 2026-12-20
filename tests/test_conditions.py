"""Conditions: a named state a spell leaves on a character or combatant,
holding Modifiers for its Duration (ADR 0002). While it holds, its
Modifiers count on every total they apply to; a Diameter Condition ends by
itself after twenty rounds of its fight (DE p. 304)."""

from __future__ import annotations

import random
from dataclasses import asdict
from typing import Any

import pytest

from ars_magica_manager import fights, players, seat, section_verbs
from ars_magica_manager.actions import SECTION_VERBS
from ars_magica_manager.commands import Choose, Confirm, Form, Refuse
from ars_magica_manager.forms import condition as condition_forms
from ars_magica_manager.models import (
    Character,
    Combatant,
    Condition,
    Fight,
    FightSide,
    Modifier,
    Player,
    Saga,
    SpellEffect,
)
from ars_magica_manager.rules import combat, conditions, derived
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules.fight import bare_hands
from ars_magica_manager.sections import CONDITIONS_SECTION


def _clumsy(duration: str = "Sun", fight_id: str = "", round: int = 0) -> Condition:
    return Condition(
        "Clumsy",
        spell_id="clumsy",
        spell_name="The Clumsy Hand",
        modifiers=[Modifier("combat_attack", amount=-3)],
        duration=duration,
        fight_id=fight_id,
        round=round,
    )


def test_a_condition_loads_with_its_modifiers():
    made = Condition.from_dict(
        {
            "name": "Clumsy",
            "spell_id": "clumsy",
            "modifiers": [{"applies_to": "combat_attack", "amount": -3}],
            "duration": "Diameter",
            "fight_id": "f",
            "round": 2,
        }
    )
    assert made.modifiers == [Modifier("combat_attack", amount=-3)]
    assert (made.duration, made.fight_id, made.round) == ("Diameter", "f", 2)


def test_a_condition_with_an_unknown_modifier_fails_at_load():
    with pytest.raises(ValueError):
        Condition.from_dict(
            {"name": "X", "modifiers": [{"applies_to": "luck", "amount": 1}]}
        )


@pytest.mark.parametrize(
    "modifier",
    [
        {"applies_to": "soak", "multiplier": 2},
        {"applies_to": "soak", "amount": 1, "when": {"realm": "divine"}},
        {"applies_to": "soak", "amount_param": "might"},
        {"applies_to": "soak"},
    ],
)
def test_a_condition_effect_takes_only_plain_amounts(modifier: dict[str, Any]):
    """A Condition has no parameters to read, and its holder's written
    figures only add: so only a plain amount loads."""
    with pytest.raises(ValueError):
        SpellEffect.from_dict(
            {"kind": "condition", "condition": "Odd", "modifiers": [modifier]}
        )


def test_characters_and_combatants_load_without_conditions():
    assert (
        Character.from_dict({"id": "c", "name": "C", "type": "grog"}).conditions == []
    )
    assert Combatant.from_dict({"name": "Brigand"}).conditions == []


def test_conditions_round_trip_on_a_character_and_a_combatant():
    hugo = Character(id="c", name="Hugo", type="grog", conditions=[_clumsy()])
    again = Character.from_dict(_as_dict(hugo))
    assert again.conditions == hugo.conditions
    brigand = Combatant("Brigand", conditions=[_clumsy()])
    assert Combatant.from_dict(_as_dict(brigand)).conditions == brigand.conditions


def _as_dict(record: Character | Combatant) -> dict[str, Any]:
    return asdict(record)


def test_a_conditions_modifiers_count_while_it_holds_and_not_after():
    hugo = Character(id="c", name="Hugo", type="grog")
    before = combat.combat_totals(hugo, bare_hands()).attack
    assert before is not None
    hugo.conditions.append(_clumsy())
    held = combat.combat_totals(hugo, bare_hands()).attack
    assert held is not None
    assert held.total == before.total - 3
    assert any(line.label == "Clumsy" for line in held.lines)
    conditions.end(hugo, hugo.conditions[0].id)
    after = combat.combat_totals(hugo, bare_hands()).attack
    assert after is not None and after.total == before.total


def test_a_condition_counts_on_soak():
    hugo = Character(id="c", name="Hugo", type="grog")
    hugo.conditions.append(
        Condition("Stone skin", modifiers=[Modifier("soak", amount=5)])
    )
    assert derived.soak(hugo).total == 5


def test_a_typed_combatants_conditions_count_on_its_figures():
    brigand = Combatant("Brigand", id="b", attack=6, soak=2)
    brigand.conditions = [
        _clumsy(),
        Condition("Hardened", modifiers=[Modifier("soak", amount=4)]),
    ]
    fighter = rules.Fighter(Saga(id="s", name="S"), brigand)
    figures = fighter.figures()
    assert figures.attack == 3 and figures.soak == 6


# -- Diameter --


def _fray() -> tuple[Saga, Fight, Character, Combatant]:
    hugo = Character(id="h", name="Hugo", type="grog")
    brigand = Combatant("Brigand", id="b")
    fight = Fight(
        "Fray",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Hugo", "character", "h", id="hc")]
            ),
            FightSide("Theirs", combatants=[brigand]),
        ],
        round=1,
        id="fray",
    )
    saga = Saga(id="s", name="S", fights=[fight], characters=[hugo])
    return saga, fight, hugo, brigand


def test_a_diameter_condition_ends_after_twenty_rounds_of_its_fight():
    saga, fight, hugo, brigand = _fray()
    hugo.conditions.append(_clumsy(duration="Diameter", fight_id="fray", round=1))
    brigand.conditions.append(_clumsy(duration="Diameter", fight_id="fray", round=3))
    fight.round = 20
    assert conditions.lapse(saga, fight) == []
    assert hugo.conditions and brigand.conditions
    fight.round = 21
    assert conditions.lapse(saga, fight) == ["Hugo's Clumsy ends (Diameter)."]
    assert not hugo.conditions and brigand.conditions
    fight.round = 23
    assert conditions.lapse(saga, fight) == ["Brigand's Clumsy ends (Diameter)."]
    assert not brigand.conditions


def test_only_diameter_conditions_of_that_fight_lapse():
    saga, fight, hugo, _ = _fray()
    hugo.conditions = [
        _clumsy(duration="Sun", fight_id="fray", round=1),
        _clumsy(duration="Diameter", fight_id="another", round=1),
    ]
    fight.round = 40
    assert conditions.lapse(saga, fight) == []
    assert len(hugo.conditions) == 2


def test_a_new_round_lapses_diameter_conditions():
    saga, fight, hugo, _ = _fray()
    hugo.conditions.append(_clumsy(duration="Diameter", fight_id="fray", round=1))
    fight.round = 20
    fight.order = ["hc", "b"]
    fight.turn = 2  # both have acted: the next play starts round 21
    rules.play(saga, fight, rules.Blow(rules.WAIT), random.Random(0))
    assert fight.round == 21
    assert not hugo.conditions
    assert any("Clumsy ends" in entry.text for entry in fight.log)


def test_a_decided_fight_ends_its_diameter_conditions():
    saga, fight, hugo, brigand = _fray()
    hugo.conditions = [
        _clumsy(duration="Diameter", fight_id="fray", round=1),
        _clumsy(duration="Sun", fight_id="fray", round=1),
    ]
    brigand.out = "Fled"
    rules.landed(saga, fight, "The spell lands.")
    assert fight.over
    assert [c.duration for c in hugo.conditions] == ["Sun"]
    assert any("Clumsy ends" in entry.text for entry in fight.log)


def test_a_condition_confirmed_after_the_fight_is_over_ends_at_once():
    saga, fight, hugo, _ = _fray()
    fight.over = "The fight goes to Ours."
    hugo.conditions.append(_clumsy(duration="Diameter", fight_id="fray", round=1))
    rules.landed(saga, fight, "The spell lands.")
    assert not hugo.conditions


def test_restarting_a_fight_ends_its_diameter_conditions():
    saga, fight, hugo, brigand = _fray()
    hugo.conditions.append(_clumsy(duration="Diameter", fight_id="fray", round=1))
    brigand.conditions.append(_clumsy(duration="Diameter", fight_id="fray", round=1))
    rules.restart(saga, fight)
    assert not hugo.conditions and not brigand.conditions


def test_the_edit_form_ends_a_typed_combatants_unticked_condition():
    saga, fight, _, brigand = _fray()
    hardened = Condition("Hardened", modifiers=[Modifier("soak", amount=4)])
    brigand.conditions = [_clumsy(), hardened]
    step = fights.edit_combatant(saga, fight)
    assert isinstance(step, Choose)
    form = step.apply(brigand.id)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    key = fights.KEEP_CONDITION + brigand.conditions[0].id
    assert values[key] is True
    values[key] = False
    form.apply(values)
    assert brigand.conditions == [hardened]


def test_a_typed_combatants_conditions_count_on_size_and_missile_defence():
    brigand = Combatant("Brigand", id="b", defence=4, size=0)
    brigand.conditions = [
        Condition(
            "Shrunk",
            modifiers=[
                Modifier("size", amount=-1),
                Modifier("combat_defense", amount=2),
            ],
        )
    ]
    figures = rules.Fighter(Saga(id="s", name="S"), brigand).figures()
    assert figures.size == -1
    assert figures.missile_defence == 6


def test_a_condition_dates_from_only_the_parts_that_are_set():
    saga, fight, _, _ = _fray()
    assert rules.fought_on(saga, fight) == "Spring 1220"
    saga.current_season = ""
    assert rules.fought_on(saga, fight) == "1220"


# -- the sheet's Conditions section --


def test_the_section_lists_each_condition_with_its_spell_and_duration():
    hugo = Character(id="h", name="Hugo", type="grog")
    hugo.conditions.append(_clumsy(duration="Diameter"))
    assert condition_forms.title(hugo) == "Conditions (1)"
    table = condition_forms.table(hugo)
    assert table.rows == [
        ["Clumsy", "The Clumsy Hand", "Diameter", "Attack total in combat -3"]
    ]
    assert "Attack total in combat -3" in condition_forms.info(hugo, 0)


def test_end_takes_the_condition_off_and_there_is_no_add():
    saga = Saga(id="s", name="S")
    hugo = Character(id="h", name="Hugo", type="grog", conditions=[_clumsy()])
    saga.characters = [hugo]
    ops = section_verbs.ops_of(saga, hugo)[CONDITIONS_SECTION]
    assert ops.add is None and ops.remove is not None
    assert ops.rows() == ["Clumsy"]
    step = ops.remove(0)
    assert isinstance(step, Confirm)
    assert step.yes_label == "End" and "End Clumsy?" in step.question
    step.apply()
    assert hugo.conditions == []
    assert SECTION_VERBS[CONDITIONS_SECTION] == frozenset({"edit", "remove"})


def _aid() -> Condition:
    return Condition(
        "Magical aid",
        spell_id="purification",
        spell_name="Purification of the Festering Wounds",
        modifiers=[Modifier(conditions.MAGICAL_AID, amount=9)],
        duration="Moon",
    )


def test_edit_keeps_a_spells_aid_up_past_its_duration():
    """A spell cast again and again keeps its aid up all season (DE p. 406):
    the storyguide ticks Kept up, and the aid counts on every roll."""
    saga = Saga(id="s", name="S")
    hugo = Character(id="h", name="Hugo", type="grog", conditions=[_aid()])
    saga.characters = [hugo]
    ops = section_verbs.ops_of(saga, hugo)[CONDITIONS_SECTION]
    assert ops.edit is not None
    form = ops.edit(0)
    assert isinstance(form, Form)
    assert [f.key for f in form.fields()] == ["kept_up"]
    form.apply({"kept_up": True})
    assert hugo.conditions[0].kept_up
    assert "Kept up" in condition_forms.info(hugo, 0)
    form.apply({"kept_up": False})
    assert not hugo.conditions[0].kept_up


def test_a_momentary_condition_cannot_be_kept_up():
    saga = Saga(id="s", name="S")
    brief = Condition(name="Momentary", spell_name="Flash", duration="Momentary")
    hugo = Character(id="h", name="Hugo", type="grog", conditions=[brief])
    saga.characters = [hugo]
    edit = section_verbs.ops_of(saga, hugo)[CONDITIONS_SECTION].edit
    assert edit is not None
    assert isinstance(edit(0), Refuse)


def test_only_the_storyguide_ends_a_condition():
    saga = Saga(id="s", name="S")
    hugo = Character(id="h", name="Hugo", type="grog", conditions=[_clumsy()])
    saga.characters = [hugo]
    player = Player("p", "Ada", role=players.PLAYER)
    saga.players = [player]
    hugo.background.player_ids = ["p"]  # Hugo is Ada's own character
    seat.sign_in(saga, player)
    try:
        ops = section_verbs.ops_of(saga, hugo)[CONDITIONS_SECTION]
        assert ops.remove is None and ops.edit is None
    finally:
        seat.sign_out()
    assert section_verbs.ops_of(saga, hugo)[CONDITIONS_SECTION].remove is not None


def test_an_unnamed_condition_reads_the_same_on_every_front_end():
    hugo = Character(id="h", name="Hugo", type="grog", conditions=[Condition("")])
    assert conditions.name(hugo.conditions[0]) == "(unnamed)"
    assert condition_forms.table(hugo).rows[0][0] == "(unnamed)"


def test_only_magical_aid_counts_as_aid():
    hugo = Character(id="h", name="Hugo", type="grog")
    hugo.conditions = [
        Condition("Clumsy", modifiers=[Modifier("combat_attack", amount=7)])
    ]
    assert conditions.magical_aid(hugo, 0) == 0


def test_casting_a_spell_again_replaces_its_condition_and_no_other():
    hugo = Character(id="h", name="Hugo", type="grog", conditions=[_aid()])
    again = _aid()
    assert conditions.refresh(hugo, again) is not None
    assert hugo.conditions == [again] and not again.kept_up
    other = _clumsy()
    assert conditions.refresh(hugo, other) is None
    assert hugo.conditions == [again, other]


def test_a_condition_put_back_replaces_only_its_own():
    first, second, back = _aid(), _clumsy(), _clumsy()
    hugo = Character(id="h", name="Hugo", type="grog", conditions=[first, second])
    conditions.swap(hugo, second.id, back)
    assert hugo.conditions == [first, back]
    conditions.swap(hugo, "ended", _aid())
    assert hugo.conditions == [first, back]
