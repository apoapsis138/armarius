"""Tied Initiatives: the tied units re-roll a fresh
Initiative Total, which orders only them among themselves; a re-roll that
ties again is re-rolled again, and its stress die can botch (DE p. 394,
"Initiative Ties"; p. 393, the Initiative Total; p. 7, a botch counts 0).
The dice are scripted: each test says what each d10 shows, side by side
in the order the units roll."""

from test_fights import Scripted

from ars_magica_manager.models import Combatant, Fight, FightGroup, FightSide, Saga
from ars_magica_manager.recorded_dice import RecordingDice
from ars_magica_manager.rules import fight as rules


def _fight(*inits: int) -> tuple[Saga, Fight]:
    """Fighters A, B, ... with the Initiatives given, A and B on the first
    side and the rest on the second."""
    fighters = [
        Combatant(name, id=name.lower(), init=init)
        for name, init in zip("ABCDEF", inits, strict=False)
    ]
    fight = Fight(
        "Test fray",
        sides=[
            FightSide("Ours", combatants=fighters[:2]),
            FightSide("Theirs", combatants=fighters[2:]),
        ],
    )
    return Saga(id="s", name="S", fights=[fight]), fight


def test_tied_units_re_roll_and_only_their_order_among_themselves_changes():
    saga, fight = _fight(0, 0, 0)
    # A and B tie at 4, C rolls 2; the re-roll: A 3, B 7.
    rules.roll_initiative(saga, fight, Scripted(4, 4, 2, 3, 7))
    assert fight.order == ["b", "a", "c"]
    assert fight.initiative == {"a": 4, "b": 4, "c": 2}


def test_untied_units_roll_once_and_take_no_re_roll():
    saga, fight = _fight(0, 0, 0)
    rolled = RecordingDice(Scripted(4, 6, 2))
    lines = rules.roll_initiative(saga, fight, rolled)
    assert fight.order == ["b", "a", "c"]
    assert rolled.faces == [4, 6, 2]
    assert not any("re-roll" in line for line in lines)


def test_a_re_roll_is_a_fresh_initiative_total_not_the_die_alone():
    saga, fight = _fight(2, 0, 0)
    # A 2 + 2 and B 0 + 4 tie at 4; the re-roll: A 2 + 3 = 5, B 0 + 4 = 4.
    rules.roll_initiative(saga, fight, Scripted(2, 4, 2, 3, 4))
    assert fight.order == ["a", "b", "c"]


def test_a_re_roll_that_ties_again_is_re_rolled_again_among_those_still_tied():
    saga, fight = _fight(0, 0, 0)
    # All three tie at 4; the re-roll: A 6, B 6, C 2; A and B again: 3, 8.
    lines = rules.roll_initiative(saga, fight, Scripted(4, 4, 4, 6, 6, 2, 3, 8))
    assert fight.order == ["b", "a", "c"]
    assert fight.initiative == {"a": 4, "b": 4, "c": 4}
    assert "Tied at 4: A, B, C re-roll." in lines
    assert "Tied again at 6: A, B re-roll." in lines


def test_a_re_roll_can_botch_and_counts_zero():
    saga, fight = _fight(5, 0)
    # A 5 + 4 and B 0 + 9 tie at 9; the re-roll: A's first 0 and its botch
    # die 0, a botch, so its total is 0, not 5 (DE p. 7; p. 393), B 0 + 3.
    lines = rules.roll_initiative(saga, fight, Scripted(4, 9, 0, 0, 3))
    assert fight.order == ["b", "a"]
    assert "A: re-roll 0 (a botch)" in lines


def test_a_botched_initiative_counts_zero():
    saga, fight = _fight(5, 0)
    # A's first 0 and botch die 0: 0, not 5; B 0 + 2.
    lines = rules.roll_initiative(saga, fight, Scripted(0, 0, 2))
    assert fight.initiative == {"a": 0, "b": 2}
    assert lines[0] == "A: Init 0 (a botch)"


def test_a_group_re_rolls_with_its_vanguards_initiative():
    saga, fight = _fight(5, 0, 0)
    fight.sides[0].groups = [FightGroup("Pair", ["a", "b"], id="pair")]
    # The pair (A's 5) + 1 and C 0 + 6 tie at 6; the re-roll: 5 + 2 and 0 + 6.
    rules.roll_initiative(saga, fight, Scripted(1, 6, 2, 6))
    assert fight.order == ["pair", "c"]


def test_the_chronicle_shows_each_re_roll_and_no_hidden_number():
    saga, fight = _fight(0, 0, 0)
    rolled = RecordingDice(Scripted(4, 4, 2, 3, 7))
    lines = rules.roll_initiative(saga, fight, rolled)
    # Every draw is a whole stress die: none is a loose number drawn to
    # break the tie by chance.
    assert all("stress" in die for die in rolled.dice)
    assert rolled.said.count("Stress die") == 5
    assert lines == [
        "A: Init 4",
        "B: Init 4",
        "C: Init 2",
        "Tied at 4: A, B re-roll.",
        "A: re-roll 3",
        "B: re-roll 7",
    ]


def test_an_unseen_fighter_tied_with_others_still_goes_first_in_round_one():
    saga, fight = _fight(0, 0, 0)
    fight.sides[1].combatants[0].invisible = "clear"
    # All three tie at 4; C re-rolls lowest but, unseen, acts first
    # (HoH:S p. 32).
    rules.roll_initiative(saga, fight, Scripted(4, 4, 4, 6, 3, 2))
    assert fight.order == ["c", "a", "b"]
