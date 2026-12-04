"""A Tribunal debate played one round at a time (Houses of Hermes:
Societates pp. 90-92): each round each side chooses its Attack and Defence
Ability and any testimony, the storyguide may set a modifier on each
side, and each side's Initiative, Attack and Defence dice are its own. A
round is worked out from those alone: nothing in it is drawn by lot. The
Errata has nothing on these pages."""

from __future__ import annotations

import inspect
import random

from ars_magica_manager.rules import debate
from ars_magica_manager.rules.debate import Die, Tactics, Throws


def throws(
    i: int,
    a: int,
    d: int,
    *,
    initiative: bool = False,
    attack: bool = False,
    defence: bool = False,
) -> Throws:
    """A side's Initiative, Attack and Defence dice, each named True that
    botched."""
    return Throws(Die(i, initiative), Die(a, attack), Die(d, defence))


STRONG = debate.Debater(
    "Severinus",
    perception=1,
    communication=3,
    intelligence=1,
    presence=3,
    attacks={"Intrigue": 6, "Folk Ken": 2},
    defences={"Guile": 6},
)
WEAK = debate.Debater("Novice", intelligence=1, defences={"Charm": 1})


def test_a_round_is_worked_out_from_the_choices_and_dice_given():
    # Severinus wins the initiative (1 + 7 against 0 + 2) and attacks with
    # Intrigue against Charm: 3 + 6 + 0 + 5 = 14 against 1 + 1 + 4 = 6.
    # Weakening 3 + 14 - 6 = 11 against Resistance 0: 3 levels (p. 91).
    played = debate.play_round(
        1,
        (STRONG, WEAK),
        (Tactics("Intrigue", "Guile"), Tactics("Folk Ken", "Charm")),
        (throws(7, 5, 6), throws(2, 3, 4)),
        (0, 0),
    )
    assert played.lost == (0, 3)
    assert played.lines[0] == (
        "Round 1: Severinus's Intrigue (14) beats Novice's Charm (6): 3 levels lost."
    )
    # Novice answers, Tired (-3): Folk Ken against Guile (-3) and a die of
    # 3 make -3, against 1 + 6 + 6 = 13.
    assert played.lines[1] == (
        "Round 1: Novice's Folk Ken (-3) fails against Severinus's Guile (13)."
    )
    assert not played.ended


def test_the_pairing_chosen_sets_the_attack_modifier():
    def attack_line(attack: str) -> str:
        played = debate.play_round(
            1,
            (STRONG, WEAK),
            (Tactics(attack, "Guile"), Tactics("Folk Ken", "Charm")),
            (throws(9, 0, 9), throws(0, 0, 9)),
            (0, 0),
        )
        return played.lines[0]

    # Folk Ken against Charm +3, Artes Liberales against Charm -3 (p. 91):
    # 3 + 2 + 3 = 8; 3 + 0 - 3 = 0.
    assert "Folk Ken (8)" in attack_line("Folk Ken")
    assert "Artes Liberales (0)" in attack_line("Artes Liberales")


def test_the_storyguide_s_modifier_and_a_testimony_show_in_the_line():
    played = debate.play_round(
        2,
        (STRONG, WEAK),
        (
            Tactics("Intrigue", "Guile", testimony=3, modifier=-2),
            Tactics("Folk Ken", "Charm", modifier=1),
        ),
        (throws(7, 5, 6), throws(2, 3, 4)),
        (0, 0),
    )
    # 14 + 3 testimony - 2 = 15 against 6 + 1 = 7.
    assert played.lines[0].startswith(
        "Round 2: Severinus's Intrigue (15: testimony +3, storyguide -2) beats "
        "Novice's Charm (7: storyguide +1)"
    )


def test_a_knockout_ends_the_round_at_once():
    played = debate.play_round(
        3,
        (STRONG, WEAK),
        (Tactics("Intrigue", "Guile"), Tactics("Folk Ken", "Charm")),
        (throws(7, 5, 6), throws(2, 3, 4)),
        (0, 4),
    )
    assert played.lost == (0, debate.KNOCKED_OUT)
    assert played.ended
    # The knocked-out side never answers.
    assert len(played.lines) == 1


def test_no_ability_is_drawn_by_lot():
    # A round takes no source of chance: its only draws are its dice.
    assert "rng" not in inspect.signature(debate.play_round).parameters
    assert not hasattr(debate.Debater, "choose_attack")
    # The best-score pick takes the first on a tie, every time.
    assert debate.skilled("A").attack() == "Folk Ken"
    assert debate.skilled("A").defence() == "Charm"


def test_a_side_throws_initiative_attack_and_defence_a_botch_counting_nothing():
    class Faces(random.Random):
        def __init__(self, *faces: int) -> None:
            super().__init__(0)
            self.faces = list(faces)

        def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
            return self.faces.pop(0)

    # 4; a 0 with its botch die 0 (a botch: counts 0); 1 then 3 (doubled: 6).
    assert debate.throw(Faces(4, 0, 0, 1, 3), "Ana") == throws(4, 0, 6, attack=True)


def test_a_botched_attack_totals_no_more_than_zero():
    # On a botch the roll's total is never higher than zero (DE p. 7):
    # Severinus's 3 + 6 + 0 + testimony 3 + storyguide 1 count for nothing,
    # so 0 can't beat Novice's 1 + 1 + 4 = 6.
    played = debate.play_round(
        1,
        (STRONG, WEAK),
        (
            Tactics("Intrigue", "Guile", testimony=3, modifier=1),
            Tactics("Folk Ken", "Charm"),
        ),
        (throws(7, 0, 6, attack=True), throws(2, 3, 4)),
        (0, 0),
    )
    # The line lists no testimony or modifier the botch cancelled.
    assert played.lines[0] == (
        "Round 1: Severinus's Intrigue (0: a botch) fails against Novice's Charm (6)."
    )


def test_a_botched_defence_cancels_its_testimony_and_modifier():
    # Novice's Charm 1 + 1 + testimony 3 + storyguide 2 count for nothing
    # on a botch (DE p. 7): Severinus's 14 against 0, Weakening 3 + 14 =
    # 17, 4 levels.
    played = debate.play_round(
        1,
        (STRONG, WEAK),
        (
            Tactics("Intrigue", "Guile"),
            Tactics("Folk Ken", "Charm", testimony=3, modifier=2),
        ),
        (throws(7, 5, 6), throws(2, 3, 4, defence=True)),
        (0, 0),
    )
    assert played.lines[0] == (
        "Round 1: Severinus's Intrigue (14) beats Novice's Charm (0: a botch): "
        "4 levels lost."
    )


def test_a_botched_defence_below_zero_totals_its_modifiers():
    # Novice, Tired (-3), defends with Charm: 1 + 1 - 3 = -1, and with a
    # botch the total is that -1, the die counting nothing (DE p. 7).
    # Severinus's 14 against -1: Weakening 3 + 15 = 18, 4 levels.
    played = debate.play_round(
        1,
        (STRONG, WEAK),
        (Tactics("Intrigue", "Guile"), Tactics("Folk Ken", "Charm")),
        (throws(7, 5, 6), throws(2, 3, 4, defence=True)),
        (0, 3),
    )
    assert played.lines[0] == (
        "Round 1: Severinus's Intrigue (14) beats Novice's Charm (-1: a botch): "
        "4 levels lost."
    )


def test_a_botched_initiative_totals_no_more_than_zero():
    # Severinus's Perception 1 counts for nothing on a botch (DE p. 7):
    # 0 against Novice's 0 + 1, so Novice speaks first (unbotched, 1 + 0
    # would tie and the prosecution would).
    played = debate.play_round(
        1,
        (STRONG, WEAK),
        (Tactics("Intrigue", "Guile"), Tactics("Folk Ken", "Charm")),
        (throws(0, 5, 6, initiative=True), throws(1, 3, 4)),
        (0, 0),
    )
    # The round says why the order changed.
    assert played.lines[0] == "Round 1: Severinus's Initiative is a botch (0)."
    assert played.lines[1].startswith("Round 1: Novice's Folk Ken")


def test_a_side_s_dice_are_kept_with_their_botches_and_read_back():
    thrown = throws(4, 0, 6, attack=True)
    assert thrown.record() == (4, 0, 6, 0, 1, 0)
    assert Throws.kept(thrown.record()) == thrown


def test_a_zero_that_does_not_botch_keeps_its_scores():
    # A stress die's 0 with no botch is a 0 added to the scores.
    played = debate.play_round(
        1,
        (STRONG, WEAK),
        (Tactics("Intrigue", "Guile"), Tactics("Folk Ken", "Charm")),
        (throws(7, 0, 6), throws(2, 3, 4)),
        (0, 0),
    )
    assert played.lines[0].startswith("Round 1: Severinus's Intrigue (9) beats")
