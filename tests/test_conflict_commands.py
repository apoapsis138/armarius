"""The Conflicts' commands driven as the desktop drives them, through
conflicts.command and conflicts.ops: a fight's list row, its Add, Edit and
Delete, Edit and Remove Combatant, Form and Break up a Group, Restart, and
Combat Options' saddle; a siege's Delete, the Add form's refusal, an
escalade fought as one battle, and a lord's siege shown in full."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import conflicts, fights, sieges
from ars_magica_manager.commands import Act, Choose, Confirm, Form, Refuse
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    Ability,
    Character,
    Combatant,
    Fight,
    FightSide,
    Neighbour,
    Possession,
    Saga,
    Siege,
    SiegeEvent,
)
from ars_magica_manager.rules import siege as siege_rules
from ars_magica_manager.rules.xp import ability_xp
from ars_magica_manager.sections import FIGHTS_SECTION, SIEGES_SECTION


def _typed(name: str) -> Combatant:
    return Combatant(name, id=name.lower())


def _knight() -> Character:
    sword = Possession(id="sword", kind="weapon", name="Sword", weapon_attack=4)
    axe = Possession(id="axe", kind="weapon", name="Axe", weapon_attack=3)
    knight = Character(id="k", name="Sir Aimery", type="grog", inventory=[sword, axe])
    knight.characteristics.dexterity = 2
    knight.characteristics.strength = 1
    knight.abilities.append(Ability("Athletics", xp=ability_xp(3)))
    return knight


def _skirmish() -> Saga:
    """Sir Aimery and a man-at-arms against two brigands."""
    fight = Fight(
        "The ford",
        sides=[
            FightSide(
                "Ours",
                combatants=[
                    Combatant("Sir Aimery", CHARACTER_FIGHTER, "k", "sword", id="k"),
                    _typed("Wat"),
                ],
            ),
            FightSide("Theirs", combatants=[_typed("Hob"), _typed("Dick")]),
        ],
    )
    return Saga(id="s", name="S", fights=[fight], characters=[_knight()])


def _defaults(form: Form, **values: Any) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields() if f.kind != "info"} | values


def _fight_command(saga: Saga, action: str) -> Any:
    return conflicts.command(saga, action, 0)


# -- the fights list --


def test_the_fights_list_shows_each_fights_sides_standing_and_state():
    saga = _skirmish()
    saga.fights[0].sides[1].combatants[1].wounds.dead = True
    assert fights.title(saga) == "Fights (1)"
    row = fights.grid(saga).rows[0]
    assert row[0] == "The ford" and row[2] == "Ours v Theirs"
    assert row[3:] == ["2 v 1", "Not begun"]
    saga.fights[0].round = 3
    assert fights.grid(saga).rows[0][4] == "Round 3"
    saga.fights[0].over = "Ours win"
    assert fights.grid(saga).rows[0][4] == "Ours win"


def test_edit_renames_a_fight_and_delete_takes_it_off_the_list():
    saga = _skirmish()
    edit = conflicts.ops(saga)[FIGHTS_SECTION].edit
    assert edit is not None
    form = edit(0)
    assert isinstance(form, Form)
    form.apply(_defaults(form, name="The ford at dusk"))
    assert saga.fights[0].name == "The ford at dusk"
    remove = conflicts.ops(saga)[FIGHTS_SECTION].remove
    assert remove is not None
    assert isinstance(remove(5), Refuse)
    asked = remove(0)
    assert isinstance(asked, Confirm)
    asked.apply()
    assert saga.fights == []


# -- combatants --


def test_edit_combatant_changes_a_characters_weapon_and_takes_them_out():
    saga = _skirmish()
    chosen = _fight_command(saga, "edit_combatant")
    assert isinstance(chosen, Choose)
    form = chosen.apply("k")
    assert isinstance(form, Form)
    weapon = next(f for f in form.fields() if f.key == "weapon")
    assert weapon.options == [("Sword", "sword"), ("Axe", "axe")]
    form.apply(_defaults(form, weapon="axe", out="Fled"))
    aimery = saga.fights[0].sides[0].combatants[0]
    assert (aimery.weapon_id, aimery.out) == ("axe", "Fled")


def test_remove_combatant_takes_them_out_of_the_fight_its_group_and_order():
    saga = _skirmish()
    fight = saga.fights[0]
    form, filled, _ = _form_group(
        saga, side="1", members=("hob", "dick"), vanguard="hob"
    )
    form.apply(filled)
    fight.order = ["hob", "k", "wat"]
    chosen = _fight_command(saga, "remove_combatant")
    assert isinstance(chosen, Choose)
    assert {c.value for c in chosen.choices()} == {"k", "wat", "hob", "dick"}
    asked = chosen.apply("hob")
    assert isinstance(asked, Confirm) and asked.yes_label == "Remove"
    asked.apply()
    theirs = fight.sides[1]
    assert [c.id for c in theirs.combatants] == ["dick"]
    assert [g.members for g in theirs.groups] == [["dick"]]
    assert fight.order == ["k", "wat"]


def test_with_no_combatants_the_combatant_and_group_commands_refuse():
    saga = Saga(id="s", name="S", fights=[Fight("Empty")])
    for action in ("edit_combatant", "remove_combatant", "form_group", "break_group"):
        assert isinstance(_fight_command(saga, action), Refuse), action


# -- groups --


def _form_group(saga: Saga, *, side: str, members: tuple[str, ...], **values: Any):
    form = _fight_command(saga, "form_group")
    assert isinstance(form, Form)
    index = int(side)
    chosen = {f"member_{m}": True for m in members}
    named = {
        f"vanguard_{index}": values.pop("vanguard"),
        f"leader_{index}": values.pop("leader", ""),
    }
    filled = _defaults(form, side=side, **chosen, **named, **values)
    problem = form.validate(filled) if form.validate else None
    return form, filled, problem


def test_form_a_group_offers_only_the_sides_free_fighters():
    saga = _skirmish()
    form = _fight_command(saga, "form_group")
    assert isinstance(form, Form)
    shown = {f.key: f for f in form.fields()}
    on_their_side = shown["member_hob"].show_if
    assert on_their_side is not None
    assert on_their_side({"side": "1"}) and not on_their_side({"side": "0"})
    assert shown["vanguard_0"].options == [("Sir Aimery", "k"), ("Wat", "wat")]
    _form, filled, problem = _form_group(
        saga, side="1", members=("hob", "dick"), vanguard="hob"
    )
    assert problem is None
    _form.apply(filled)
    again = _fight_command(saga, "form_group")
    assert isinstance(again, Form)
    assert "member_hob" not in {f.key for f in again.fields()}


def test_a_group_needs_its_vanguard_and_leader_among_its_members():
    saga = _skirmish()
    *_, problem = _form_group(saga, side="1", members=(), vanguard="hob")
    assert problem == "A group has one to 6 members."
    *_, problem = _form_group(saga, side="1", members=("dick",), vanguard="hob")
    assert problem == "The vanguard must be one of the group."
    *_, problem = _form_group(
        saga, side="1", members=("dick",), vanguard="dick", leader="hob"
    )
    assert problem == "The leader must be one of the group."


def test_a_trained_group_formed_mid_fight_takes_its_vanguards_place():
    saga = _skirmish()
    fight = saga.fights[0]
    fight.round = 1
    fight.order = ["k", "wat", "hob", "dick"]
    fight.initiative = {"k": 12, "wat": 9, "hob": 7, "dick": 4}
    form, filled, problem = _form_group(
        saga,
        side="0",
        members=("k", "wat"),
        vanguard="wat",
        leader="k",
        name="Aimery's lance",
        bonus_to="defence",
    )
    assert problem is None
    said = form.apply(filled)
    group = fight.sides[0].groups[0]
    assert group.members == ["wat", "k"]
    assert (group.trained, group.leader, group.bonus_to) == (True, "k", "defence")
    assert fight.order == [group.id, "hob", "dick"]
    assert fight.initiative[group.id] == 9
    assert said[0] == "Aimery's lance formed."


def test_breaking_up_a_group_puts_its_members_back_in_its_place():
    saga = _skirmish()
    fight = saga.fights[0]
    form, filled, _ = _form_group(
        saga, side="1", members=("hob", "dick"), vanguard="dick"
    )
    form.apply(filled)
    group = fight.sides[1].groups[0]
    fight.round = 2
    fight.order = ["k", group.id, "wat"]
    fight.initiative[group.id] = 8
    chosen = _fight_command(saga, "break_group")
    assert isinstance(chosen, Choose)
    assert [c.value for c in chosen.choices()] == [group.id]
    done = chosen.apply(group.id)
    assert isinstance(done, Act)
    done.apply()
    assert fight.sides[1].groups == []
    assert fight.order == ["k", "dick", "hob", "wat"]
    assert fight.initiative["dick"] == fight.initiative["hob"] == 8


def test_break_up_a_group_refuses_a_fight_with_none():
    assert isinstance(_fight_command(_skirmish(), "break_group"), Refuse)


# -- restart and Combat Options --


def test_restart_clears_the_order_once_confirmed():
    saga = _skirmish()
    fight = saga.fights[0]
    fight.round, fight.order = 2, ["k", "wat", "hob", "dick"]
    asked = _fight_command(saga, "restart_fight")
    assert isinstance(asked, Confirm) and asked.yes_label == "Restart"
    asked.apply()
    assert (fight.round, fight.order) == (0, [])
    assert isinstance(conflicts.command(saga, "restart_fight", 4), Refuse)


def test_combat_options_work_out_leaping_into_and_out_of_the_saddle():
    saga = _skirmish()
    form = _fight_command(saga, "fight_options")
    assert isinstance(form, Form) and form.live is not None
    said = form.live(_defaults(form, option="saddle", who="k"))
    # Dexterity 2 + Athletics 3 to leap, Strength 1 + Athletics 3 to vault,
    # no load to encumber him.
    assert "Leap from the saddle[/] 5 + die against 9" in said
    assert "Vault into it[/] 4 + die against 6" in said
    nobody = form.live(_defaults(form, option="saddle", who=None))
    assert "Leap from the saddle[/] 0 + die" in nobody


# -- sieges --


def _besieged() -> tuple[Saga, Siege, Neighbour]:
    lord = Neighbour(id="baron", name="Baron Hugo", kind="lord")
    siege = Siege(
        "The siege of Burg",
        castle="Burg",
        besieger_id="baron",
        defenses="Superior",
        garrison=15,
    )
    siege.besieger_walls = [12, 0, 0, 0]
    siege.garrison_walls = [3, 0, 0, 0]
    saga = Saga(id="s", name="S", sieges=[siege], neighbours=[lord])
    return saga, siege, lord


def test_a_siege_cant_have_a_garrison_of_fewer_than_no_groups():
    saga = _besieged()[0]
    add = conflicts.ops(saga)[SIEGES_SECTION].add
    assert add is not None
    form = add()
    assert isinstance(form, Form) and form.validate is not None
    assert form.validate(_defaults(form, name="X", garrison=-1)) == (
        "A garrison can't be fewer than no groups."
    )
    assert form.validate(_defaults(form, name="X", garrison=3)) is None


def test_deleting_a_siege_asks_first():
    saga = _besieged()[0]
    remove = conflicts.ops(saga)[SIEGES_SECTION].remove
    assert remove is not None
    assert isinstance(remove(3), Refuse)
    asked = remove(0)
    assert isinstance(asked, Confirm)
    asked.apply()
    assert saga.sieges == []


def test_an_escalade_fought_as_one_battle_goes_onto_conflicts():
    saga, siege, _ = _besieged()
    form = conflicts.command(saga, "next_siege_event", 0)
    assert isinstance(form, Form)
    values = _defaults(
        form, event=siege_rules.ESCALADE, wall="0", one_battle=True, result="won"
    )
    form.apply(values)
    battle = saga.battles[-1]
    assert battle.name == "The escalade at the North wall: Burg"
    assert [s.groups for s in battle.sides] == [12, 3]
    assert (battle.siege_id, battle.siege_wall) == (siege.id, 0)
    assert battle.siege_weight == 2
    assert "on Conflicts, The escalade at the North wall" in siege.events[-1].text


def test_a_lords_siege_is_shown_in_full_on_his_page():
    saga, siege, lord = _besieged()
    shown = sieges.info_for(saga, lord, 0)
    assert shown.startswith("[b]The siege of Burg[/]")
    assert "15 combat groups (Week, Weight of Numbers +2)" in shown
    assert sieges.info_for(saga, lord, 1) == ""
    siege.events.append(SiegeEvent(3, "story", "The ram is brought up."))
    assert "Day 3: The ram is brought up." in sieges.info_for(saga, lord, 0)
