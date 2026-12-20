"""Bruises in a Fight, with Lords of Men's option on (pp. 131-132): a
Scuffle bruises instead of costing Fatigue, a weapon blow may be pulled to
bruise at -3 to Attack, and a blunted weapon (a tournament lance) always
bruises with no penalty. With the option off, blows wound as before. The
dice are scripted: each test says what each d10 shows."""

from collections.abc import Sequence
from dataclasses import asdict
from typing import cast

from test_fights import Scripted, typed

from ars_magica_manager import chronicle, fight_turns, fights, storage
from ars_magica_manager.commands import Choose, Form, Then
from ars_magica_manager.forms import action_card
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.models import (
    Character,
    Combatant,
    Fight,
    FightGroup,
    FightSide,
    Possession,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.remote import acting
from ars_magica_manager.rules import (
    battle_transformation,
    options,
    spell_effects,
    virtue_states,
)
from ars_magica_manager.rules import fight as rules

BRUISES = {"bruises": True}


def fight_of(first: list[Combatant], second: list[Combatant]) -> Fight:
    return Fight(
        "Joust",
        sides=[
            FightSide("Ours", combatants=first),
            FightSide("Theirs", combatants=second),
        ],
    )


def saga_with(
    fight: Fight, *, bruises: bool = True, characters: Sequence[Character] = ()
) -> Saga:
    return Saga(
        id="s",
        name="S",
        fights=[fight],
        characters=list(characters),
        rule_options=dict(BRUISES) if bruises else {"bruises": False},
    )


def knight(*, blunted: bool) -> Character:
    """Sir Aimery with his lance, blunted or not."""
    lance = Possession(
        id="lance",
        kind="weapon",
        name="Lance",
        weapon_attack=5,
        weapon_damage=0,
        blunted=blunted,
    )
    return Character(id="aimery", name="Sir Aimery", type="grog", inventory=[lance])


def aimery_fighter() -> Combatant:
    return Combatant("Sir Aimery", "character", "aimery", "lance", id="aimery")


def aimery_against(target: Combatant, *, blunted: bool) -> tuple[Saga, Fight]:
    """Sir Aimery, quick, against `target`."""
    sir = knight(blunted=blunted)
    fight = fight_of([aimery_fighter()], [target])
    return saga_with(fight, characters=[sir]), fight


def test_a_scuffle_bruises_instead_of_costing_fatigue():
    target = typed("Drunk", soak=0)
    fight = fight_of([typed("Watchman", attack=5, damage=0)], [target])
    saga = saga_with(fight)
    # Initiative 5 and 2; Attack 5 + 2 against Defence 0 + 2: 5 through.
    played = rules.play(saga, fight, rules.Blow(rules.SCUFFLE), Scripted(5, 2, 2, 2))
    assert target.fatigue_level == "fresh"
    assert target.wounds.bruises == {"light": 1}
    assert target.wounds.light == 0
    assert "Drunk takes a Light Bruise" in played.text


def _confirm_on_air(
    values: dict[str, object], attack: int = 0
) -> tuple[Form, Combatant]:
    """A watchman's blow (Damage 0) on one who cannot be harmed by mundane
    means, the Bruises option on: its confirm form and the target.
    Initiative 5 and 2; Attack + 3 (`attack` net of any penalty 0), the
    whole of it the Advantage: 3 through, a Light Wound or Bruise."""
    air = Combatant("Air", id="air", defence=None)
    fight = fight_of([typed("Watchman", attack=attack, damage=0)], [air])
    saga = saga_with(fight)
    rules.roll_initiative(saga, fight, Scripted(5, 2))
    form = fights.next_blow(saga, fight, Scripted(3))
    assert isinstance(form, Form)
    then = form.apply(values)
    assert isinstance(then, Then) and isinstance(then.step, Form)
    return then.step, air


def test_a_scuffle_on_one_who_cannot_be_harmed_by_mundane_means_offers_a_bruise():
    confirm, air = _confirm_on_air({"action": rules.SCUFFLE})
    labels = [f.label for f in confirm.fields() if f.key.startswith("effect_")]
    assert labels == ["Air takes a Light Bruise"]
    confirm.apply({"effect_0": True})
    assert air.wounds.bruises == {"light": 1}
    assert air.fatigue_level == "fresh" and air.wounds.light == 0


def test_a_pulled_blow_on_one_who_cannot_be_harmed_by_mundane_means_offers_a_bruise():
    # Pulled to bruise: -3 to Attack (Lords of Men p. 132).
    confirm, air = _confirm_on_air({"to_bruise": True}, attack=3)
    labels = [f.label for f in confirm.fields() if f.key.startswith("effect_")]
    assert labels == ["Air takes a Light Bruise"]
    confirm.apply({"effect_0": True})
    assert air.wounds.bruises == {"light": 1}


def test_a_confirmed_bruise_is_taken_back_whole():
    air = Combatant("Air", id="air")
    bruise = spell_effects.worded(spell_effects.Harm(bruise="dead"))
    assert bruise.text == "takes a Fatal Bruise"
    done = spell_effects.apply(bruise, air, None)
    assert air.wounds.bruises == {"fatal": 1}
    spell_effects.undo(done, air)
    assert air.wounds.bruises == {}


def test_a_bruise_taken_back_leaves_no_more_spent_than_held():
    air = Combatant("Air", id="air")
    done = spell_effects.apply(spell_effects.Harm(bruise="medium"), air, None)
    air.wounds.spent_bruises = {"medium": 1}
    spell_effects.undo(done, air)
    assert air.wounds.bruises == {} and air.wounds.spent_bruises == {}


def test_with_the_option_off_a_pulled_blow_still_wounds():
    target = typed("Squire", soak=0)
    fight = fight_of([typed("Knight", attack=5, damage=0)], [target])
    saga = saga_with(fight, bruises=False)
    attack = rules.units(saga, fight)
    chances = rules.odds(
        saga, fight, attack["knight"], attack["squire"], rules.ATTACK, to_bruise=True
    )
    assert chances.total("attack") == 5
    rules.play(saga, fight, rules.Blow(to_bruise=True), Scripted(5, 2, 2, 2))
    assert target.wounds.light == 1
    assert target.wounds.bruises == {}


def test_a_blow_pulled_to_bruise_takes_3_from_the_attack_and_bruises():
    target = typed("Squire", soak=0)
    fight = fight_of([typed("Knight", attack=8, damage=0)], [target])
    saga = saga_with(fight)
    every = rules.units(saga, fight)
    chances = rules.odds(
        saga, fight, every["knight"], every["squire"], rules.ATTACK, to_bruise=True
    )
    assert chances.total("attack") == 5
    assert "To bruise: -3 (Lords of Men p. 132)" in [t.line for t in chances.attack]
    rules.play(saga, fight, rules.Blow(to_bruise=True), Scripted(5, 2, 2, 2))
    assert target.wounds.bruises == {"light": 1}
    assert target.wounds.light == 0


def test_exertion_and_charge_may_be_pulled_but_a_spell_may_not():
    fight = fight_of([typed("Knight", attack=8, damage=0)], [typed("Squire")])
    saga = saga_with(fight)
    every = rules.units(saga, fight)
    for action in (rules.EXERTION, rules.CHARGE):
        terms = rules.odds(
            saga, fight, every["knight"], every["squire"], action, to_bruise=True
        ).attack
        assert "To bruise" in [t.label for t in terms]
    disarm = rules.odds(
        saga, fight, every["knight"], every["squire"], "Disarm", to_bruise=True
    )
    assert "To bruise" not in [t.label for t in disarm.attack]


def test_a_blunted_lance_bruises_with_no_penalty():
    target = typed("Baron's knight", soak=0)
    saga, fight = aimery_against(target, blunted=True)
    every = rules.units(saga, fight)
    chances = rules.odds(
        saga, fight, every["aimery"], every["baron's-knight"], rules.ATTACK
    )
    assert "To bruise" not in [t.label for t in chances.attack]
    assert not rules.offers_to_bruise(saga, every["aimery"])
    # Initiative 5 and 2; Attack 5 + 2 against Defence 0 + 2: 5 through.
    played = rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 2, 2))
    assert target.wounds.bruises == {"light": 1}
    assert "takes a Light Bruise" in played.text


def test_a_sharp_lance_still_wounds_and_offers_the_tick():
    target = typed("Baron's knight", soak=0)
    saga, fight = aimery_against(target, blunted=False)
    assert rules.offers_to_bruise(saga, rules.units(saga, fight)["aimery"])
    rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 2, 2))
    assert target.wounds.light == 1


def archer_against(target: Combatant, *, blunted: bool = False) -> tuple[Saga, Fight]:
    """An archer with a long bow, quick, against `target`."""
    bow = Possession(
        id="bow",
        kind="weapon",
        name="Long Bow",
        gear_id="weapon_long_bow",
        weapon_attack=4,
        weapon_damage=0,
        blunted=blunted,
    )
    archer = Character(id="archer", name="Archer", type="grog", inventory=[bow])
    fight = fight_of(
        [Combatant("Archer", "character", "archer", "bow", id="archer")], [target]
    )
    return saga_with(fight, characters=[archer]), fight


def test_a_bow_shot_cant_be_pulled_to_bruise():
    # Lords of Men p. 132: the -3 is for striking "with the flat of the blade
    # or the butt of the spear", a melee blow.
    target = typed("Squire", soak=0)
    saga, fight = archer_against(target)
    every = rules.units(saga, fight)
    assert not rules.offers_to_bruise(saga, every["archer"])
    chances = rules.odds(
        saga, fight, every["archer"], every["squire"], rules.ATTACK, to_bruise=True
    )
    assert "To bruise" not in [t.label for t in chances.attack]
    # A seat's to_bruise for the shot is ignored: it wounds.
    rules.play(saga, fight, rules.Blow(to_bruise=True), Scripted(5, 2, 9, 2))
    assert target.wounds.bruises == {}


def test_a_blunted_missile_still_bruises():
    # Lords of Men p. 132: practice weapons "and the like" inflict Bruises
    # with no pulled blow; only pulling one is a melee thing.
    target = typed("Squire", soak=0)
    saga, fight = archer_against(target, blunted=True)
    rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 9, 2))
    assert target.wounds.bruises
    assert not target.wounds.light + target.wounds.medium + target.wounds.heavy


def test_the_fight_panel_lists_bruises_lightest_first():
    saga = saga_with(fight_of([], []))
    bruised = typed("Bruised")
    bruised.wounds.bruises = {"heavy": 1, "light": 1}
    assert fights.wounds_text(rules.Fighter(saga, bruised)) == (
        "1 Light Bruise, 1 Heavy Bruise"
    )


def test_a_typed_fighters_blunted_weapon_bruises_and_the_bruise_stays_on_it():
    aimery = typed("Aimery", soak=0)
    rival = typed("Rival", init=9, attack=5, damage=0)
    rival.blunted_weapon = True
    fight = fight_of([aimery], [rival])
    saga = saga_with(fight)
    rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 2, 2))
    assert aimery.wounds.bruises == {"light": 1}


def test_a_blunted_weapon_with_the_option_off_wounds():
    target = typed("Baron's knight", soak=0)
    sir = knight(blunted=True)
    fight = fight_of([aimery_fighter()], [target])
    saga = saga_with(fight, bruises=False, characters=[sir])
    rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 2, 2))
    assert target.wounds.light == 1
    assert not rules.offers_to_bruise(saga, rules.units(saga, fight)["aimery"])


def test_a_fatal_bruise_knocks_its_bearer_out_and_bruises_count_as_penalties():
    target = typed("Squire", defence=0, soak=0)
    fight = fight_of([typed("Giant", attack=30, damage=30)], [target])
    saga = saga_with(fight)
    played = rules.play(saga, fight, rules.Blow(to_bruise=True), Scripted(5, 2, 2, 2))
    assert target.wounds.bruises == {"fatal": 1}
    assert not target.wounds.dead
    assert fight.over or "Squire falls" in played.text
    assert rules.Fighter(saga, target).down()
    assert (
        fights.wounds_text(rules.Fighter(saga, target)) == "1 Fatal Bruise, Unconscious"
    )
    stunned = typed("Stunned")
    stunned.wounds.bruises = {"incapacitating": 1}
    assert rules.Fighter(saga, stunned).down()
    bruised = typed("Bruised", attack=5, defence=5)
    bruised.wounds.bruises = {"medium": 1}
    figures = rules.Fighter(saga, bruised).figures()
    assert (figures.attack, figures.defence) == (2, 2)


def test_the_fight_panel_counts_bruises_in_the_plural():
    saga = saga_with(fight_of([], []))
    bruised = typed("Bruised")
    bruised.wounds.bruises = {"light": 2, "medium": 1}
    assert fights.wounds_text(rules.Fighter(saga, bruised)) == (
        "2 Light Bruises, 1 Medium Bruise"
    )


def _field_keys(form: Form) -> list[str]:
    return [f.key for f in form.fields()]


def test_a_weapon_can_be_marked_blunted_only_with_the_option_on():
    sir = knight(blunted=False)
    off = character_forms.inventory_ops(sir).edit
    on = character_forms.inventory_ops(sir, bruises=True).edit
    assert off is not None and on is not None
    assert "blunted" not in _field_keys(cast(Form, off(0)))
    form = cast(Form, on(0))
    blunted = next(f for f in form.fields() if f.key == "blunted")
    assert blunted.label == "Blunted: deals Bruises"
    form.apply({**{f.key: f.value for f in form.fields()}, "blunted": True})
    assert sir.inventory[0].blunted


def knight_and_squire(*, bruises: bool = True) -> tuple[Saga, Fight]:
    """A knight's turn against a squire."""
    fight = fight_of([typed("Knight", attack=8, damage=0)], [typed("Squire")])
    fight.round = 1
    fight.order = ["knight", "squire"]
    return saga_with(fight, bruises=bruises), fight


def aimery_and_squire(*, bruises: bool = True) -> tuple[Saga, Fight]:
    """Sir Aimery's turn against a squire: a character's, played by hand."""
    saga, fight = aimery_against(typed("Squire"), blunted=False)
    saga.rule_options = dict(BRUISES) if bruises else {"bruises": False}
    fight.round = 1
    fight.order = ["aimery", "squire"]
    return saga, fight


def test_next_blow_asks_to_bruise_for_a_weapon_blow_with_the_option_on():
    saga, fight = aimery_and_squire()
    fields = {f.key: f for f in fights.blow_fields(saga, fight)}
    tick = fields["to_bruise"]
    assert (tick.label, tick.kind, tick.value) == ("To bruise", "check", False)
    assert tick.show_if is not None
    assert tick.show_if({"action": rules.ATTACK})
    assert tick.show_if({"action": rules.CHARGE})
    assert not tick.show_if({"action": rules.CAST})
    assert not tick.show_if({"action": rules.SCUFFLE})
    blow = fights.blow_of({"action": rules.ATTACK, "to_bruise": True})
    assert blow.to_bruise
    off_saga, off_fight = aimery_and_squire(bruises=False)
    assert "to_bruise" not in [f.key for f in fights.blow_fields(off_saga, off_fight)]


def test_the_inspector_shows_the_3_and_the_bruise():
    saga, fight = knight_and_squire()
    pulled = {"action": rules.ATTACK, "target": "squire", "to_bruise": True}
    text = fights.blow_live(saga, fight, pulled)
    assert "To bruise -3" in text
    assert "a Bruise, not a Wound" in text
    plain = fights.blow_live(saga, fight, {**pulled, "to_bruise": False})
    assert "To bruise" not in plain and "Bruise" not in plain


def test_the_inspector_says_a_blunted_weapon_deals_bruises_with_no_3():
    target = typed("Baron's knight", soak=0)
    saga, fight = aimery_against(target, blunted=True)
    fight.round = 1
    fight.order = ["aimery", "baron's-knight"]
    assert "to_bruise" not in [f.key for f in fights.blow_fields(saga, fight)]
    text = fights.blow_live(
        saga, fight, {"action": rules.ATTACK, "target": "baron's-knight"}
    )
    assert "Blunted Lance: deals Bruises, no -3" in text


def test_with_the_option_on_a_scuffle_is_said_to_bruise():
    saga, fight = aimery_and_squire()
    scuffle = {"action": rules.SCUFFLE, "target": "squire"}
    assert "Bruise" in fights.blow_live(saga, fight, scuffle)
    off_saga, off_fight = aimery_and_squire(bruises=False)
    assert "Fatigue" in fights.blow_live(off_saga, off_fight, scuffle)


def test_add_combatant_ticks_a_typed_fighters_blunted_weapon():
    saga, fight = knight_and_squire()
    fields = {f.key: f for f in fights.combatant_fields(saga, fight)}
    tick = fields["blunted_weapon"]
    assert (tick.label, tick.kind) == ("Blunted weapon", "check")
    assert tick.show_if is not None
    assert tick.show_if({"kind": fights.TYPED_FIGHTER})
    assert tick.show_if({"kind": fights.CREATURE_FIGHTER})
    assert not tick.show_if({"kind": fights.CHARACTER_FIGHTER})
    off_saga, off_fight = knight_and_squire(bruises=False)
    keys = [f.key for f in fights.combatant_fields(off_saga, off_fight)]
    assert "blunted_weapon" not in keys


def test_edit_combatant_keeps_the_blunted_tick():
    saga, fight = knight_and_squire()
    squire = fight.sides[1].combatants[0]

    def edit_form() -> Form:
        choose = fights.edit_combatant(saga, fight)
        assert isinstance(choose, Choose)
        return cast(Form, choose.apply(squire.id))

    form = edit_form()
    values = {f.key: f.value for f in form.fields()}
    assert values["blunted_weapon"] is False
    form.apply({**values, "blunted_weapon": True})
    assert squire.blunted_weapon
    # With the option off the tick isn't asked, and what was set stays.
    saga.rule_options = {"bruises": False}
    form = edit_form()
    values = {f.key: f.value for f in form.fields()}
    assert "blunted_weapon" not in values
    form.apply(values)
    assert squire.blunted_weapon


def _turn_entry(fight: Fight, **more: object) -> chronicle.Entry:
    body = {
        "fight_id": fight.id,
        "unit_id": "knight",
        "unit": "Knight",
        "actions": [rules.ATTACK, rules.SCUFFLE],
        "foes": [["Squire", "squire"]],
        "spells": [],
        "effects": [],
        **more,
    }
    return chronicle.Entry(1, "", chronicle.TURN, "", chronicle.table(), body=body)


def test_the_seat_card_offers_to_bruise_and_sends_it():
    _, fight = knight_and_squire()
    sent: list[fight_turns.ActCall] = []
    form = action_card.action_form(_turn_entry(fight, bruise=True), sent.append)
    keys = [f.key for f in form.fields()]
    assert "to_bruise" in keys
    plain = action_card.action_form(_turn_entry(fight), sent.append)
    assert "to_bruise" not in [f.key for f in plain.fields()]
    values = {f.key: f.value for f in form.fields()}
    form.apply({**values, "target": "squire", "to_bruise": True})
    assert sent[0].blow.to_bruise
    body = fight_turns.body_of(sent[0])
    assert body["to_bruise"] is True
    assert fight_turns.call_of(body).blow.to_bruise
    # Sent only when ticked: a host from before the tick refuses keys it
    # doesn't know.
    unticked = fight_turns.call_of({**body, "to_bruise": False})
    assert "to_bruise" not in fight_turns.body_of(unticked)


def test_a_seats_act_message_takes_to_bruise_as_a_flag():
    (spec,) = acting.act_specs("s")
    flag = spec.fields["to_bruise"]
    # Not required, so a seat on an older version still takes its turn.
    assert flag.kind is bool and not flag.required


def test_a_groups_pulled_blows_bruise_each_one_struck():
    attackers = [typed(f"A{n}", attack=8, damage=0, defence=0) for n in (1, 2, 3)]
    defenders = [typed(f"D{n}", defence=0, soak=0) for n in (1, 2)]
    fight = fight_of(attackers, defenders)
    fight.sides[0].groups = [FightGroup("Pack", [c.id for c in attackers], id="pack")]
    fight.sides[1].groups = [FightGroup("Pair", [c.id for c in defenders], id="pair")]
    saga = saga_with(fight)
    # Initiative 5 and 2; Attack 8 - 3 + 2 against Defence 0 + 2: 5 through.
    rules.play(saga, fight, rules.Blow(to_bruise=True), Scripted(5, 2, 2, 2))
    assert [d.wounds.bruises for d in defenders] == [{"light": 2}, {"light": 1}]
    assert [d.wounds.light for d in defenders] == [0, 0]


# -- the option's card and older saves --


def test_the_bruises_option_says_it_reaches_fights():
    option = next(o for o in options.OPTIONS if o.key == "bruises")
    assert "To bruise" in option.effect
    assert "Blunted" in option.effect


def test_an_older_save_loads_with_nothing_blunted():
    sir = knight(blunted=False)
    squire = typed("Squire")
    data = asdict(saga_with(fight_of([], [squire]), characters=[sir]))
    del data["characters"][0]["inventory"][0]["blunted"]
    del data["fights"][0]["sides"][1]["combatants"][0]["blunted_weapon"]
    loaded = storage.saga_from_data(data)
    assert loaded.characters[0].inventory[0].blunted is False
    assert loaded.fights[0].sides[1].combatants[0].blunted_weapon is False


def test_a_knock_out_bruise_ends_the_riastradh():
    bertrand = Character(id="bertrand", name="Bertrand", type="grog")
    bertrand.virtues_flaws.append(VirtueFlawInstance(battle_transformation.RIASTRADH))
    virtue_states.enter(bertrand, battle_transformation.RIASTRADH)
    giant = typed("Giant", attack=30, damage=30)
    fight = fight_of(
        [giant], [Combatant("Bertrand", "character", "bertrand", id="bertrand")]
    )
    saga = saga_with(fight, characters=[bertrand])
    played = rules.play(saga, fight, rules.Blow(to_bruise=True), Scripted(5, 2, 2, 2))
    assert bertrand.wounds.bruises == {"fatal": 1}
    assert "Bertrand's Ríastradh ends (Unconscious)." in played.lines
    assert bertrand.conditions == []


def test_a_blunted_weapon_scuffles_to_a_bruise():
    target = typed("Baron's knight", soak=0)
    saga, fight = aimery_against(target, blunted=True)
    rules.play(saga, fight, rules.Blow(rules.SCUFFLE), Scripted(5, 2, 9, 2))
    assert target.wounds.bruises
    assert target.fatigue_level == "fresh"


def test_a_groups_scuffle_bruises_each_one_struck():
    attackers = [typed(f"A{n}", attack=8, damage=0, defence=0) for n in (1, 2, 3)]
    defenders = [typed(f"D{n}", defence=0, soak=0) for n in (1, 2)]
    fight = fight_of(attackers, defenders)
    fight.sides[0].groups = [FightGroup("Pack", [c.id for c in attackers], id="pack")]
    fight.sides[1].groups = [FightGroup("Pair", [c.id for c in defenders], id="pair")]
    saga = saga_with(fight)
    rules.play(saga, fight, rules.Blow(rules.SCUFFLE), Scripted(5, 2, 2, 2))
    assert all(d.wounds.bruises for d in defenders)
    assert [d.fatigue_level for d in defenders] == ["fresh", "fresh"]
