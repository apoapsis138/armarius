"""Fights played blow by blow (rules.fight, fights.py): Initiative, a
blow's wound onto a character's sheet, a group's blows spread over the
other group, a group splitting when its vanguard falls, scuffles, special
effects, disengaging, Next Round ending a fight, the Diaries it writes and
Restart. The dice are scripted: each test says what each d10 shows."""

import random
from dataclasses import asdict
from types import SimpleNamespace

import pytest

from ars_magica_manager import fights, shapes, table_rules
from ars_magica_manager.commands import Choose, Form, Then
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Combatant,
    Covenant,
    Creature,
    CreatureAttack,
    Fight,
    FightGroup,
    FightSide,
    Possession,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules import options
from ars_magica_manager.rules.breakdown import Breakdown
from ars_magica_manager.rules.xp import ability_xp


class Scripted(random.Random):
    """A d10 that throws the faces given, in order (then 5s)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def typed(name: str, **figures: int) -> Combatant:
    return Combatant(name, id=name.lower().replace(" ", "-"), **figures)


def fight_of(first: list[Combatant], second: list[Combatant], **kw) -> Fight:
    return Fight(
        "Test fray",
        sides=[
            FightSide("Ours", combatants=first, **kw),
            FightSide("Theirs", combatants=second),
        ],
    )


def saga_with(*fighting: Fight, characters=(), covenants=()) -> Saga:
    return Saga(
        id="s",
        name="S",
        fights=list(fighting),
        characters=list(characters),
        covenants=list(covenants),
    )


def test_a_creature_attack_with_no_defense_fights_with_its_defense_n_a():
    """An attack the book prints with "Defense n/a" (Air Elemental's
    Jupiter's Touch, DE p. 455) joins a fight with no Defence, shown n/a."""
    touch = CreatureAttack("Jupiter's Touch", 5, 5, None, 30, id="touch")
    air = Creature(id="air", name="Air Elemental", attacks=[touch], soak=5)
    saga = Saga(id="s", name="S", creatures=[air])
    (fighter,) = fights.combatants_of(
        saga, {"kind": CREATURE_FIGHTER, "creature": "air|touch"}
    )
    assert (fighter.init, fighter.attack, fighter.defence, fighter.damage) == (
        5,
        5,
        None,
        30,
    )
    fight = fight_of([typed("Grog")], [fighter])
    saga.fights = [fight]
    unit = rules.units(saga, fight)[fighter.id]
    assert "Dfn n/a" in fights.unit_line(saga, unit)


def _against_na() -> tuple[Saga, Fight, Combatant]:
    """A grog (Init 10, Attack 7, Damage 0) against a fighter whose Defense
    is n/a (Soak 0, Size 0)."""
    air = Combatant("Air", id="air", attack=5, defence=None, damage=30)
    fight = fight_of([typed("Grog", init=10, attack=7, damage=0)], [air])
    return saga_with(fight), fight, air


def test_a_fight_with_a_defense_n_a_saves_and_loads_unchanged():
    saga, _, _ = _against_na()
    shapes.check_built(saga)
    loaded = Saga.from_dict(asdict(saga))
    assert loaded.fights[0].sides[1].combatants[0].defence is None


def test_a_typed_fighter_with_a_blank_defence_is_defense_n_a():
    (fighter,) = fights.combatants_of(
        saga_with(), {"name": "Wisp", "attack": 4, "defence": None}
    )
    assert fighter.defence is None


def test_editing_a_fighter_keeps_its_defense_n_a():
    saga, fight, air = _against_na()
    step = fights.edit_combatant(saga, fight)
    assert isinstance(step, Choose)
    form = step.apply(air.id)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    assert values["defence"] is None
    form.apply(values)
    assert air.defence is None


def test_a_blow_on_a_defense_n_a_rolls_no_defence_and_waits_for_the_storyguide():
    """Our interpretation of the text where the DE is silent on Defense
    n/a (pp. 454-455, 466, 479): no Defence roll, the Attack beats a
    Defence of 0, and the harm lands only if the storyguide confirms it."""
    saga, fight, air = _against_na()
    # Initiative 5 and 2; the grog's Attack 7 + 6 = 13, the whole of it the
    # Advantage: Damage 0 + 13 = 13 against Soak 0, a Heavy Wound.
    played = rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 6))
    assert played.defence is None and played.hit is True
    assert not any(line.startswith("Defence:") for line in played.lines)
    assert "Air makes no Defence roll: it cannot be harmed by mundane means." in (
        played.lines
    )
    assert "Attack Advantage 13" in played.lines
    assert played.victim == air.id
    assert [h.wound for h in played.pending] == ["heavy"]
    assert air.wounds.heavy == 0
    assert played.text == (
        "Grog hits Air. Air cannot be harmed by mundane means: no harm lands "
        "unless the storyguide confirms it."
    )
    # The book's words, not the stat's: "n/a" only in the fighter line.
    assert not any("n/a" in line for line in [played.text, *played.lines])


@pytest.mark.parametrize(
    ("action", "said"),
    [
        (rules.GRAPPLE, "Air cannot be grappled."),
        ("Disarm", "Air cannot be disarmed."),
        ("Trip", "Air cannot be tripped."),
        ("Grab worn item", "Air cannot have a worn item grabbed."),
        ("Take the weapon your opponent is using", "Air cannot have its weapon taken."),
    ],
)
def test_what_cannot_be_done_to_a_defense_n_a_is_refused(action: str, said: str):
    saga, fight, _ = _against_na()
    every = rules.units(saga, fight)
    chances = rules.odds(saga, fight, every["grog"], every["air"], action)
    assert chances.blocked == said


def test_a_split_on_a_defense_n_a_group_is_refused():
    wisps = [Combatant(f"Wisp {n}", id=f"w{n}", attack=3, defence=None) for n in (1, 2)]
    fight = fight_of([typed("Grog", attack=7)], wisps)
    fight.sides[1].groups = [FightGroup(id="g", name="Wisps", members=["w1", "w2"])]
    saga = saga_with(fight)
    every = rules.units(saga, fight)
    target = next(u for u in every.values() if u.group is not None)
    chances = rules.odds(saga, fight, every["grog"], target, rules.SPLIT)
    assert chances.blocked == f"{target.name} cannot be split."


def test_next_round_outside_a_session_stops_before_a_blow_on_a_defense_n_a():
    saga, fight, air = _against_na()
    told = fights.next_round(saga, fight, Scripted(5, 2)).apply()
    assert (
        "Next Round stops at Grog: Air cannot be harmed by mundane means, so "
        "play this blow with Next Blow." in told
    )
    assert air.wounds.light + air.wounds.medium + air.wounds.heavy == 0
    who = rules.actor(saga, fight)
    assert who is not None and who.id == "grog"


def test_an_aimed_spell_at_a_defense_n_a_rolls_no_defence():
    saga, fight, _ = _against_na()
    every = rules.units(saga, fight)
    aim = SimpleNamespace(name="Pilum", aim=Breakdown(total=3), aim_botch_dice=1)
    lines: list[str] = []
    missed = rules._aim(
        saga, fight, every["grog"], every["air"], aim, Scripted(1), lines
    )  # type: ignore[arg-type]
    assert missed is None
    assert "Air makes no Defence roll." in lines
    assert not any(line.startswith("Defence:") for line in lines)


def test_next_blow_says_a_defense_n_a_waits_for_the_storyguide():
    saga, fight, _ = _against_na()
    rules.roll_initiative(saga, fight, Scripted(5, 2))
    shown = fights.blow_live(saga, fight, {"action": rules.ATTACK, "target": "air"})
    assert (
        "Air cannot be harmed by mundane means: wait for the storyguide to confirm."
        in shown
    )
    assert "against Defence" not in shown


def test_a_blow_on_a_defense_n_a_lands_on_any_attack_that_does_not_botch():
    """The Attack Advantage is the whole Attack Total, even below 0."""
    air = Combatant("Air", id="air", attack=5, defence=None)
    weak = typed("Weak", init=10, attack=-3, damage=30)
    saga = saga_with(fight := fight_of([weak], [air]))
    # Initiative 5 and 2; Attack -3 + 2 = -1, no botch.
    played = rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 2))
    assert played.hit is True
    assert "Attack Advantage -1" in played.lines
    assert played.pending


def test_the_add_combatant_panel_shows_a_blank_defence_as_n_a():
    saga, fight, _ = _against_na()
    shown = fights.combatant_live(
        saga, fight, {"kind": "typed", "name": "Wisp", "attack": 3, "defence": None}
    )
    assert "Dfn n/a" in shown


@pytest.mark.parametrize(
    ("decrepitude", "note"),
    [
        (
            4,
            "☞ Decrepitude 4: this fight means a roll on the Crisis Table for "
            "them (DE p. 392).",
        ),
        (5, "✘ Decrepitude 5: bedridden"),
    ],
)
def test_add_combatant_warns_of_decrepitude_and_never_blocks(
    decrepitude: int, note: str
):
    """DE p. 392: at 4 any combat means a Crisis roll; at 5 bedridden."""
    saga, fight, _ = _against_na()
    old = Character(id="old", name="Old", type="magus")
    old.aging.decrepitude = decrepitude
    saga.characters.append(old)
    shown = fights.combatant_live(
        saga, fight, {"kind": CHARACTER_FIGHTER, "character": "old"}
    )
    assert note in plain(shown)
    assert table_rules.why_not_act(old) is None


def test_add_combatant_gives_the_unaging_no_crisis_note():
    """DE p. 114: the Unaging don't roll on the Crisis Table at 4."""
    saga, fight, _ = _against_na()
    old = Character(id="old", name="Old", type="magus")
    old.aging.decrepitude = 4
    old.virtues_flaws = [VirtueFlawInstance("vf_unaging")]
    saga.characters.append(old)
    shown = fights.combatant_live(
        saga, fight, {"kind": CHARACTER_FIGHTER, "character": "old"}
    )
    assert "Decrepitude" not in plain(shown)


def test_fighter_with_knockout_bruise_is_not_down_when_bruises_option_is_off():
    """Lords of Men p. 131: turning Bruises off mid-saga or taking Lords of
    Men out of play stops enforcing a stored knockout bruise in a fight."""
    saga, _fight, _ = _against_na()
    grog = Character(id="g", name="Wulf", type="grog")
    grog.wounds.bruises = {"incapacitating": 1}
    saga.characters.append(grog)
    combatant = Combatant(id="cg", kind=CHARACTER_FIGHTER, ref_id="g", name="Wulf")
    saga.books_in_play = ["LoM"]
    assert rules.Fighter(saga, combatant).down()
    saga.rule_options = {options.BRUISES: False}
    assert not rules.Fighter(saga, combatant).down()
    saga.books_in_play = []
    saga.rule_options = {options.BRUISES: True}
    assert not rules.Fighter(saga, combatant).down()


def test_a_botched_attack_on_a_defense_n_a_still_misses():
    saga, fight, air = _against_na()
    played = rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 0, 0))
    assert played.hit is False and not played.pending
    assert air.wounds.light + air.wounds.medium + air.wounds.heavy == 0


def test_the_storyguide_confirms_or_refuses_a_blow_on_a_defense_n_a():
    saga, fight, air = _against_na()
    rules.roll_initiative(saga, fight, Scripted(5, 2))
    form = fights.next_blow(saga, fight, Scripted(6))
    assert isinstance(form, Form)
    then = form.apply({})
    assert isinstance(then, Then) and isinstance(then.step, Form)
    confirm = then.step
    assert confirm.title == "Harm by Mundane Means"
    values = {f.key: f.value for f in confirm.fields()}
    # Unticked: confirming as it opens lands nothing.
    assert values["effect_0"] is False
    confirm.apply(values)
    assert air.wounds.heavy == 0
    confirm.apply(values | {"effect_0": True})
    assert air.wounds.heavy == 1


def test_a_groups_hits_on_those_who_cannot_be_harmed_by_mundane_means_spread():
    """As any blow's: over the standing members, the vanguard taking most,
    each waiting for the storyguide."""
    attackers = [typed(f"A{n}", attack=3, damage=0, defence=0) for n in (1, 2, 3)]
    wisps = [Combatant(f"Wisp {n}", id=f"w{n}", defence=None) for n in (1, 2)]
    fight = fight_of(attackers, wisps)
    fight.sides[0].groups = [FightGroup("Pack", [c.id for c in attackers], id="pack")]
    fight.sides[1].groups = [FightGroup("Wisps", ["w1", "w2"], id="wisps")]
    saga = saga_with(fight)
    rules.roll_initiative(saga, fight, Scripted(5, 2))
    # Attack 3 + 2, the whole of it the Advantage: 5 through, a Light Wound.
    form = fights.next_blow(saga, fight, Scripted(2))
    assert isinstance(form, Form)
    then = form.apply({})
    assert isinstance(then, Then) and isinstance(then.step, Form)
    confirm = then.step
    labels = [f.label for f in confirm.fields() if f.key.startswith("effect_")]
    assert labels == [
        "Wisp 1 takes a Light Wound",
        "Wisp 1 takes a Light Wound",
        "Wisp 2 takes a Light Wound",
    ]
    confirm.apply({"effect_0": True, "effect_2": True})
    assert [w.wounds.light for w in wisps] == [1, 1]


def _pack_on(defenders: list[Combatant], **saga_kw: object) -> tuple[Saga, Form]:
    """A pack of three (Attack 3, Damage 0) striking `defenders`' group,
    its confirm form: Attack 3 + 2, 5 through, a Light Wound each hit."""
    attackers = [typed(f"A{n}", attack=3, damage=0, defence=0) for n in (1, 2, 3)]
    fight = fight_of(attackers, defenders)
    fight.sides[0].groups = [FightGroup("Pack", [c.id for c in attackers], id="pack")]
    fight.sides[1].groups = [FightGroup("Them", [c.id for c in defenders], id="them")]
    saga = saga_with(fight)
    for key, value in saga_kw.items():
        setattr(saga, key, value)
    rules.roll_initiative(saga, fight, Scripted(5, 2))
    form = fights.next_blow(saga, fight, Scripted(2))
    assert isinstance(form, Form)
    then = form.apply({})
    assert isinstance(then, Then) and isinstance(then.step, Form)
    return saga, then.step


def test_in_a_mixed_group_only_those_who_cannot_be_harmed_wait():
    """A member whose own Defence is a number takes its hits at once."""
    air = Combatant("Air", id="air", defence=None)
    grog = typed("Grog", defence=3)
    _, confirm = _pack_on([air, grog])
    assert grog.wounds.light == 1
    labels = [f.label for f in confirm.fields() if f.key.startswith("effect_")]
    assert labels == ["Air takes a Light Wound", "Air takes a Light Wound"]


def test_a_member_left_the_fight_is_not_offered_for_confirm():
    wisps = [Combatant(f"Wisp {n}", id=f"w{n}", defence=None) for n in (1, 2)]
    saga, confirm = _pack_on(wisps)
    fight = saga.fights[0]
    fight.sides[1].combatants = [wisps[0]]
    fight.sides[1].groups[0].members = ["w1"]
    labels = [f.label for f in confirm.fields() if f.key.startswith("effect_")]
    assert labels == ["Wisp 1 takes a Light Wound", "Wisp 1 takes a Light Wound"]


def test_confirmed_harm_on_a_group_brings_its_morale_check():
    from ars_magica_manager.rules import options

    wisps = [Combatant(f"Wisp {n}", id=f"w{n}", defence=None) for n in (1, 2)]
    on = options.normalized({options.MORALE_DISCIPLINE: True})
    _, confirm = _pack_on(wisps, rule_options=on)
    # The vanguard is already down when the storyguide confirms the hit.
    wisps[0].wounds.incapacitated = True
    told = confirm.apply({"effect_0": True})
    assert any("must make a Morale check" in line for line in told)


def test_breaking_free_of_one_who_cannot_be_harmed_waits_for_no_confirm():
    wrestler = typed("Wrestler", init=9, attack=8, damage=2, soak=3)
    wrestler.defence = None
    victim = typed("Victim", attack=6, defence=2, damage=4, soak=3)
    fight = fight_of([wrestler], [victim])
    saga = saga_with(fight)
    rules.play(saga, fight, rules.Blow(rules.GRAPPLE, "victim"), Scripted(5, 5, 7, 3))
    shown = fights.blow_live(
        saga, fight, {"action": rules.BREAK_FREE, "target": "wrestler"}
    )
    assert "Wrestler makes no Defence roll." in shown
    assert "storyguide" not in shown


def test_next_round_outside_a_session_holds_nothing_back_without_a_defense_n_a():
    fight = fight_of([typed("Grog")], [typed("Bandit")])
    assert fights._held_back(saga_with(fight), fight) is None


def test_initiative_is_rolled_once_and_the_highest_acts_first():
    fight = fight_of([typed("Slow", init=0)], [typed("Quick", init=10)])
    saga = saga_with(fight)
    rules.roll_initiative(saga, fight, Scripted(5, 2))
    assert fight.order == ["quick", "slow"]
    assert fight.initiative == {"slow": 5, "quick": 12}
    assert (fight.round, fight.turn) == (1, 0)


def test_a_hit_writes_its_wound_onto_the_characters_sheet():
    grog = Character(id="g1", name="Hugo", type="grog")
    fight = fight_of(
        [Combatant("Hugo", "character", "g1", id="hugo")],
        [typed("Bandit", init=5, attack=3, damage=0)],
    )
    saga = saga_with(fight, characters=[grog])
    # Initiative 2 and 5; the bandit's Attack 3 + 5 against Hugo's 0 + 2.
    played = rules.play(saga, fight, rules.Blow(), Scripted(2, 5, 5, 2))
    w = grog.wounds
    assert w.light + w.medium + w.heavy == 1
    assert "Hugo takes a" in played.text


def test_a_groups_blows_spread_with_the_vanguard_taking_most():
    attackers = [typed(f"A{n}", attack=5, damage=0, defence=0) for n in (1, 2, 3)]
    defenders = [typed(f"D{n}", defence=0, soak=0) for n in (1, 2)]
    fight = fight_of(attackers, defenders)
    fight.sides[0].groups = [FightGroup("Pack", [c.id for c in attackers], id="pack")]
    fight.sides[1].groups = [FightGroup("Pair", [c.id for c in defenders], id="pair")]
    saga = saga_with(fight)
    # Initiative 5 and 2; Attack 5 + 2 against Defence 0 + 2: 5 through, Light.
    rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 2, 2))
    assert [d.wounds.light for d in defenders] == [2, 1]


def test_a_group_splits_when_its_vanguard_falls():
    defenders = [typed("D1"), typed("D2")]
    fight = fight_of([typed("Giant", attack=30, damage=30)], defenders)
    fight.sides[1].groups = [FightGroup("Pair", ["d1", "d2"], id="pair")]
    saga = saga_with(fight)
    rules.play(saga, fight, rules.Blow(), Scripted(5, 2, 2, 2))
    assert defenders[0].wounds.dead
    assert fight.sides[1].groups == []
    assert "d2" in fight.order and "pair" not in fight.order


def test_a_scuffle_takes_fatigue_instead_of_a_wound():
    target = typed("Drunk", soak=0)
    fight = fight_of([typed("Watchman", attack=5, damage=0)], [target])
    saga = saga_with(fight)
    saga.rule_options = {"bruises": False}
    played = rules.play(saga, fight, rules.Blow(rules.SCUFFLE), Scripted(5, 2, 2, 2))
    assert target.fatigue_level == "winded"
    assert target.wounds.light == 0
    assert "Fatigue level" in played.text


def test_a_special_effect_needs_its_attack_advantage_and_deals_no_damage():
    target = typed("Duellist", soak=0)
    fight = fight_of([typed("Master", attack=20, damage=10)], [target])
    saga = saga_with(fight)
    played = rules.play(saga, fight, rules.Blow("Disarm"), Scripted(5, 2, 2, 2))
    assert played.text.endswith("done.")
    assert target.wounds.light + target.wounds.medium + target.wounds.heavy == 0
    weak = fight_of([typed("Novice", attack=0)], [typed("Wall", defence=9)])
    played = rules.play(
        saga_with(weak), weak, rules.Blow("Disarm"), Scripted(5, 2, 2, 2)
    )
    assert "fails" in played.text or "misses" in played.text


def test_an_unattacked_fighter_disengages_freely_and_its_side_loses():
    runner = typed("Runner", init=9)
    fight = fight_of([runner], [typed("Guard")])
    saga = saga_with(fight)
    played = rules.play(saga, fight, rules.Blow(rules.DISENGAGE), Scripted(5, 2))
    assert runner.out == "Disengaged"
    assert "disengages" in played.text
    assert fight.over == "The fight goes to Theirs."


def test_the_result_reads_right_for_a_side_named_for_one_or_many():
    """A side's name is typed, so it has no number: the result names the
    winner without a verb that would have to agree with it."""
    for name in ("Ulrich's men", "Sir Aimery of Vaux"):
        fight = fight_of([typed("Runner", init=9)], [typed("Guard")])
        fight.sides[1].name = name
        rules.play(saga_with(fight), fight, rules.Blow(rules.DISENGAGE), Scripted(5, 2))
        assert fight.over == f"The fight goes to {name}."


def test_next_round_plays_to_the_end_and_writes_the_diaries():
    grog = Character(id="g1", name="Hugo", type="grog", covenant_id="cov1")
    keep = Covenant(id="cov1", saga_id="s", name="Keep")
    fight = fight_of(
        [typed("Champion", init=20, attack=30, damage=30)],
        [Combatant("Hugo", "character", "g1", id="hugo")],
        covenant_id="cov1",
    )
    saga = saga_with(fight, characters=[grog], covenants=[keep])
    told = fights.next_round(saga, fight, Scripted(5, 2, 5, 2)).apply()
    assert fight.over == "The fight goes to Ours."
    assert told[-1] == "Written in 2 Diaries."
    assert (grog.diary[-1].name, keep.diary[-1].name) == ("Test fray", "Test fray")
    assert grog.diary[-1].details.startswith("The fight goes to Ours. (1 round")
    # Once only: asking again writes nothing more.
    assert fights.record_ending(saga, fight) == []


def test_a_blow_shows_its_dice_and_keeps_them_in_the_fights_chronicle():
    """STORY-2348: attack and defence are each a stress die (DE p. 231's
    rule for Certamen, p. 395's combat example): a 1 then 4 is 8 (p. 7)."""
    fight = fight_of([typed("Quick", init=10)], [typed("Slow", init=0)])
    saga = saga_with(fight)
    rules.roll_initiative(saga, fight, Scripted(5, 2))
    form = fights.next_blow(saga, fight, Scripted(1, 4, 6))
    assert isinstance(form, Form)
    told = form.apply({})
    said = "Stress die 1, 4 → 4 × 2 = 8; Stress die 6"
    assert told[-1] == said
    assert said in fight.log[-1].lines or said in fight.log[-2].lines


def test_restart_clears_the_order_and_chronicle_but_keeps_wounds():
    target = typed("Target")
    fight = fight_of([typed("Giant", init=20, attack=30, damage=30)], [target])
    saga = saga_with(fight)
    fights.next_round(saga, fight, Scripted(5, 2, 5, 2)).apply()
    assert fight.over
    rules.restart(saga, fight)
    assert (fight.round, fight.order, fight.log, fight.over) == (0, [], [], "")
    assert not fight.recorded
    assert target.wounds.dead


def test_a_botch_leaves_a_negative_base_where_it_was():
    # A botch adds nothing: a negative base Defence stays negative (DE p. 393).
    lines: list[str] = []
    assert rules._roll(
        Scripted(0, 0), Saga(id="s", name="S"), "Defence", -3, lines
    ) == (
        -3,
        True,
    )
    assert rules._roll(Scripted(0, 0), Saga(id="s", name="S"), "Defence", 4, lines) == (
        0,
        True,
    )


# -- range, riding, shield grogs, grappling, splitting, magic --


def _begun(fight: Fight, saga: Saga, *faces: int) -> None:
    rules.roll_initiative(saga, fight, Scripted(*faces))


def test_a_mounted_fighter_adds_ride_up_to_three():
    knight = typed("Knight", attack=10, defence=8, damage=5, soak=4)
    knight.mounted, knight.ride = True, 5
    foe = typed("Foe", attack=6, defence=6, damage=3, soak=3)
    fight = fight_of([knight], [foe])
    saga = saga_with(fight)
    every = rules.units(saga, fight)
    chances = rules.odds(saga, fight, every["knight"], every["foe"], rules.ATTACK)
    assert chances.total("attack") == 13
    back = rules.odds(saga, fight, every["foe"], every["knight"], rules.ATTACK)
    assert back.total("defence") == 11
    assert "Mounted, Ride +3" in rules.tags(saga, fight, every["knight"])


def test_at_range_only_missiles_strike_and_take_minus_three_an_increment():
    fight = fight_of([typed("Brute", attack=8)], [typed("Foe")])
    fight.range = 3
    saga = saga_with(fight)
    every = rules.units(saga, fight)
    assert rules.odds(saga, fight, every["brute"], every["foe"], rules.ATTACK).blocked
    assert rules.actions_for(saga, fight, every["brute"]) == (
        rules.DISENGAGE,
        rules.WAIT,
    )
    assert rules.range_penalty(fight) == -6


def test_a_defended_fighter_cant_be_struck_while_its_shield_grog_stands():
    magus = typed("Magus", attack=0)
    grog = typed("Grog", attack=6, defence=6)
    grog.defends = "magus"
    foe = typed("Foe", init=9, attack=9, damage=6)
    fight = fight_of([magus, grog], [foe])
    saga = saga_with(fight)
    every = rules.units(saga, fight)
    chances = rules.odds(saga, fight, every["foe"], every["magus"], rules.ATTACK)
    assert "defended by Grog" in chances.blocked
    assert rules.default_target(saga, fight, every["foe"]).id == "grog"


def test_a_grapple_holds_and_the_held_one_only_breaks_free():
    wrestler = typed("Wrestler", init=9, attack=8, defence=4, damage=2, soak=3)
    victim = typed("Victim", attack=6, defence=2, damage=4, soak=3)
    fight = fight_of([wrestler], [victim])
    saga = saga_with(fight)
    # Initiative 5 and 5 (Wrestler 14 first); Attack 8 + 7 = 15 against 2 + 3.
    played = rules.play(
        saga, fight, rules.Blow(rules.GRAPPLE, "victim"), Scripted(5, 5, 7, 3)
    )
    assert "grapples Victim (grip 10)" in played.text
    every = rules.units(saga, fight)
    assert rules.actions_for(saga, fight, every["victim"])[0] == rules.BREAK_FREE
    # An Attack chosen while held becomes an escape: 6 + 9 = 15 against 4 + 2.
    played = rules.play(
        saga, fight, rules.Blow(rules.ATTACK, "wrestler"), Scripted(9, 2)
    )
    assert "loosens" in played.text and fight.grips[0].strength == 1
    rules.play(saga, fight, rules.Blow(rules.WAIT), Scripted())
    played = rules.play(saga, fight, rules.Blow(rules.BREAK_FREE), Scripted(9, 2))
    assert "breaks free" in played.text and not fight.grips
    assert wrestler.wounds.light == 1


def test_splitting_a_group_divides_it_in_half():
    foes = [typed(f"Foe {n}", attack=5, defence=3, soak=2) for n in range(4)]
    group = FightGroup("Foes", [f.id for f in foes])
    a, b = typed("A", init=9, attack=8), typed("B", init=8, attack=8)
    fight = Fight(
        "Split",
        sides=[
            FightSide("Ours", combatants=[a, b]),
            FightSide("Theirs", combatants=foes, groups=[group]),
        ],
    )
    saga = saga_with(fight)
    # Initiative: A 14, B 13, the group 6; A's 8 + 5 against 3 + 4.
    played = rules.play(
        saga, fight, rules.Blow(rules.SPLIT, group.id), Scripted(5, 5, 3, 5, 4)
    )
    assert "splits Foes" in played.text
    assert len(group.members) == 2
    assert len(fight.sides[1].groups) == 2


def test_a_form_bonus_adds_to_soak_against_its_harm():
    magus = Character(id="m", name="Marcus", type="magus")
    magus.arts["animal"] = ArtScore(xp=55)
    wolf = Combatant("Wolf", CREATURE_FIGHTER, "wolf", attack=9, damage=4, id="wolf")
    fight = fight_of([Combatant("Marcus", "character", "m", id="marcus")], [wolf])
    saga = saga_with(fight, characters=[magus])
    every = rules.units(saga, fight)
    chances = rules.odds(saga, fight, every["wolf"], every["marcus"], rules.ATTACK)
    assert [t.label for t in chances.soak] == ["Soak", "Animal Form Bonus"]
    assert chances.soak[1].amount == 2


def test_a_device_without_penetration_is_resisted():
    fight = fight_of([typed("Holder")], [typed("Spirit", resistance=10)])
    saga = saga_with(fight)
    every = rules.units(saga, fight)
    assert (
        rules.device_odds(saga, fight, every["spirit"], rules.Blow(rules.DEVICE))
        is None
    )


def test_a_spontaneous_spell_casts_penetrates_and_burns():
    magus = Character(id="m", name="Marcus", type="magus")
    magus.arts["creo"] = ArtScore(xp=55)
    magus.arts["ignem"] = ArtScore(xp=55)
    fight = fight_of(
        [Combatant("Marcus", "character", "m", id="marcus", init=9)],
        [typed("Brigand", soak=0)],
    )
    saga = saga_with(fight, characters=[magus])
    blow = rules.Blow(
        rules.CAST,
        "brigand",
        spell=rules.SPONTANEOUS,
        arts="Creo Ignem",
        level=5,
        fatiguing=True,
        damage=10,
    )
    # Initiative 5, 2; casting die 6; damage die 5 against soak die 2.
    played = rules.play(saga, fight, blow, Scripted(5, 2, 6, 5, 2))
    assert "strikes Brigand" in played.text
    assert any("Penetration" in line for line in played.lines)
    assert magus.fatigue_level != "fresh"


def test_greek_fire_splashes_round_a_shield_into_soak():
    """The Sundered Eagle p. 47: a hand-held siphon is a missile weapon
    worked with Profession: Naffatun, and a shield's Defence adds to Soak
    against it instead of to Defence."""
    naffatun = Character(
        id="n",
        name="Naffatun",
        type="grog",
        characteristics=Characteristics(dexterity=1),
        abilities=[Ability("Profession: Naffatun", xp=ability_xp(3))],
        inventory=[
            Possession(
                id="siphon",
                kind="weapon",
                name="Siphon",
                gear_id="weapon_greek_fire_siphon",
                weapon_init=-2,
                weapon_attack=4,
                weapon_defense=0,
                weapon_damage=10,
            )
        ],
    )
    shield = Possession(
        id="shield",
        kind="weapon",
        name="Round Shield",
        gear_id="weapon_round_shield",
        weapon_defense=2,
    )
    sailor = Character(id="t", name="Sailor", type="grog", inventory=[shield])
    fight = fight_of(
        [Combatant("Naffatun", "character", "n", id="naffatun")],
        [Combatant("Sailor", "character", "t", id="sailor")],
    )
    saga = saga_with(fight, characters=[naffatun, sailor])
    every = rules.units(saga, fight)
    assert every["naffatun"].vanguard.figures().missile
    chances = rules.odds(saga, fight, every["naffatun"], every["sailor"], rules.ATTACK)
    assert chances.total("attack") == 1 + 3 + 4
    assert chances.total("defence") == 0  # the shield's +2 taken off
    assert [t.amount for t in chances.soak] == [0, 2]
    # Against an ordinary missile the shield defends as usual.
    naffatun.inventory[0].gear_id = "weapon_long_bow"
    chances = rules.odds(saga, fight, every["naffatun"], every["sailor"], rules.ATTACK)
    assert (chances.total("defence"), len(chances.soak)) == (2, 1)


def test_greek_fire_splashes_round_a_shield_specialty_too():
    """A Single Weapon specialty that names the shield goes with the
    shield's Defence when Greek Fire splashes round it (The Sundered Eagle
    p. 47; DE p. 171)."""
    naffatun = Character(
        id="n",
        name="Naffatun",
        type="grog",
        abilities=[Ability("Profession: Naffatun", xp=ability_xp(3))],
        inventory=[
            Possession(
                id="siphon",
                kind="weapon",
                name="Siphon",
                gear_id="weapon_greek_fire_siphon",
                weapon_attack=4,
                weapon_damage=10,
            )
        ],
    )
    sword = Possession(
        id="sword",
        kind="weapon",
        name="Short Sword",
        gear_id="weapon_short_sword",
        weapon_attack=3,
        weapon_defense=1,
        weapon_damage=5,
    )
    shield = Possession(
        id="shield",
        kind="weapon",
        name="Round Shield",
        gear_id="weapon_round_shield",
        weapon_defense=2,
    )
    sailor = Character(
        id="t",
        name="Sailor",
        type="grog",
        abilities=[
            Ability("Single Weapon", xp=ability_xp(3), specialty="round shield")
        ],
        inventory=[sword, shield],
    )
    fight = fight_of(
        [Combatant("Naffatun", "character", "n", id="naffatun")],
        [Combatant("Sailor", "character", "t", id="sailor")],
    )
    saga = saga_with(fight, characters=[naffatun, sailor])
    every = rules.units(saga, fight)
    # Against missiles: Single Weapon 3 + the shield's 2 + the specialty.
    assert every["sailor"].vanguard.figures().missile_defence == 3 + 2 + 1
    chances = rules.odds(saga, fight, every["naffatun"], every["sailor"], rules.ATTACK)
    assert chances.total("defence") == 3
    assert [t.amount for t in chances.soak] == [0, 2]
