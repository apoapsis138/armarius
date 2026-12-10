"""Botch dice and the stress die, each as its book states it."""

from __future__ import annotations

import pytest

from ars_magica_manager.rules import casting, dice, realms, rituals

from .cases import Case, Dice, magus, table

DIVINE_3 = {"aura": 3, "aura_realm": "Divine"}

CASTING_BOTCH_DICE = [
    Case("one by default", "DE p. 227", {}, 1),
    Case("each pawn of vis adds one", "DE p. 216", {"vis_pawns": 3}, 4),
    Case("fast casting adds two", "DE p. 217", {"fast": True}, 3),
    Case("distraction adds one", "DE p. 215", {"distracted": True}, 2),
    Case("a foreign aura adds its level", "DE p. 227", DIVINE_3, 4),
    Case(
        "a foreign regio adds its level again",
        "DE p. 227",
        {**DIVINE_3, "in_regio": True},
        7,
    ),
    Case(
        "Susceptibility to Divine Power doubles the aura's dice",
        "DE p. 146",
        {**DIVINE_3, "magus": magus("vf_susceptibility_to_divine_power")},
        7,
    ),
    Case(
        "a Cautious Sorcerer rolls three fewer with vis",
        "DE p. 73",
        {"vis_pawns": 3, "magus": magus("vf_cautious_sorcerer")},
        1,
    ),
    Case(
        "a Careless Sorcerer adds two",
        "DE p. 122",
        {"magus": magus("vf_careless_sorcerer")},
        3,
    ),
    Case("Weird Magic adds one", "DE p. 154", {"magus": magus("vf_weird_magic")}, 2),
    Case(
        "Afflicted Tongue adds one with words",
        "DE p. 119",
        {"magus": magus("vf_afflicted_tongue")},
        2,
    ),
    Case(
        "Afflicted Tongue adds nothing unspoken",
        "DE p. 119",
        {"magus": magus("vf_afflicted_tongue"), "spoken": False},
        1,
    ),
    Case("Deaf adds two", "DE p. 125", {"magus": magus("vf_deaf")}, 3),
    Case(
        "Palsied Hands adds one", "DE p. 140", {"magus": magus("vf_palsied_hands")}, 2
    ),
    Case(
        "a Cautious Sorcerer keeps the one die",
        "DE p. 73",
        {"vis_pawns": 1, "magus": magus("vf_cautious_sorcerer")},
        1,
    ),
    Case(
        "a golden cord takes its bonus",
        "DE p. 227, p. 267",
        {"vis_pawns": 2, "golden_cord": 4},
        1,
    ),
    Case(
        "Mastery takes its score",
        "DE p. 225",
        {"vis_pawns": 1, "mastery": 2},
        0,
    ),
    Case(
        "dedicated vis adds two a pawn",
        "RoP: Magic p. 122",
        {"vis_pawns": 2, "dedicated_vis_pawns": 2},
        5,
    ),
    Case(
        "a boundary adds its dice",
        "RoP: Magic p. 22",
        {"boundary_dice": 2, "aura_realm": realms.HERMETIC},
        3,
    ),
]


@table(CASTING_BOTCH_DICE)
def test_casting_botch_dice(case: Case) -> None:
    assert casting.botch_dice(**case.inputs) == case.expected


def test_a_mastered_ritual_cast_calmly_rolls_no_botch_dice() -> None:
    """DE p. 225: none, even with 5 pawns of vis."""
    assert rituals.botch_dice(None, magus(), vis_pawns=5, mastery=1, calm=True) == 0


BOTCH_WARPING = [
    Case("two zeros bring Twilight", "DE p. 227", (2, False), (2, True)),
    Case("one zero only warps", "DE p. 227", (1, False), (1, False)),
    Case("Twilight Prone needs only one", "DE p. 148", (1, True), (1, True)),
]


@table(BOTCH_WARPING)
def test_a_botch_warps_and_may_bring_twilight(case: Case) -> None:
    zeros, prone = case.inputs
    assert casting.botch_warping(zeros, prone=prone) == case.expected


def test_the_scripted_dice_throw_only_ten_sided_dice() -> None:
    """A face scripted for a d10 would mean something else on any other
    draw, so Dice refuses one."""
    with pytest.raises(ValueError, match="d10"):
        Dice([3]).randrange(6)


def test_a_zero_on_a_botch_die_botches() -> None:
    """DE p. 7: a 0, then botch dice showing 5 and 0."""
    assert dice.stress_die(Dice([0, 5, 0]), 2).botches == 1


def test_a_zero_without_a_botch_is_zero() -> None:
    """DE p. 7: a 0 whose botch die doesn't show 0 counts as 0."""
    result = dice.stress_die(Dice([0, 5]), 1)
    assert (result.value, result.botches) == (0, 0)


def test_ones_double_the_next_roll_and_a_later_zero_is_ten() -> None:
    """DE p. 7: 1, 1, then 0 is 10 x 2 x 2."""
    assert dice.stress_die(Dice([1, 1, 0]), 1).value == 40
