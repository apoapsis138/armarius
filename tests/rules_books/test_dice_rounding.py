"""Dice, botches and rounding, each as the Definitive Edition's
Introduction states it (DE pp. 6-8)."""

from __future__ import annotations

import pytest

from ars_magica_manager.models import Character, Condition, Modifier, Saga
from ars_magica_manager.rules import conditions, dice, roll_engine, rounding, scores
from ars_magica_manager.rules.breakdown import Line

from .cases import Case, Dice, table

ATTACK = "combat_attack"

ROUNDING = [
    Case("down by default", "DE p. 6", (rounding.round_down, 2.5), 2),
    Case(
        "down below zero is the lower number",
        "DE p. 6",
        (rounding.round_down, -2.5),
        -3,
    ),
    Case("up where a rule says so", "DE p. 6", (rounding.round_up, 2.1), 3),
    Case(
        "up below zero is the higher number", "DE p. 6", (rounding.round_up, -2.5), -2
    ),
]


@table(ROUNDING)
def test_rounding(case: Case) -> None:
    how, value = case.inputs
    assert how(value) == case.expected


SIMPLE_DIE = [
    Case("a number counts as itself", "DE p. 7", 7, 7),
    Case("a zero counts as ten", "DE p. 7", 0, 10),
    Case("a one is only one", "DE p. 7", 1, 1),
]


@table(SIMPLE_DIE)
def test_a_simple_die(case: Case) -> None:
    assert dice.simple_die(Dice([case.inputs, 9])) == case.expected


STRESS_DIE = [
    Case("two to nine count as themselves", "DE p. 7", ([6], 1), (6, 0)),
    Case("two ones then a five is twenty", "DE p. 7", ([1, 1, 5], 1), (20, 0)),
    Case("ones then a zero count it as ten", "DE p. 7", ([1, 1, 0], 1), (40, 0)),
    Case("a first zero with no zero on the botch die", "DE p. 7", ([0, 4], 1), (0, 0)),
    Case("a zero on one botch die of three", "DE p. 7", ([0, 4, 0, 7], 3), (0, 1)),
    Case("two zeroes on the botch dice", "DE p. 8", ([0, 0, 0], 2), (0, 2)),
    Case("no botch dice cannot botch", "DE p. 7", ([0, 0], 0), (0, 0)),
]


@table(STRESS_DIE)
def test_a_stress_die(case: Case) -> None:
    faces, botch_dice = case.inputs
    die = dice.stress_die(Dice(faces), botch_dice)
    assert (die.value, die.botches) == case.expected


def test_one_botch_die_unless_told_otherwise() -> None:
    """DE p. 7: the base for most situations is a single botch die, so a
    first zero throws one: here a 5, and the 0 after it is left over."""
    thrown = Dice([0, 5, 0])
    assert dice.stress_die(thrown).botches == 0
    assert thrown.faces == [0]
    assert dice.roll(Dice([0, 5, 0]), 9).die.botches == 0


DOUBLINGS = [
    Case("two ones quadruple the third throw", "DE p. 7", (True, [1, 1, 5]), (20, 2)),
    Case("a one on a simple die is only one", "DE p. 7", (False, [1, 5]), (1, 0)),
]


@table(DOUBLINGS)
def test_how_often_a_die_doubled(case: Case) -> None:
    stress, faces = case.inputs
    die = dice.roll(Dice(faces), 0, stress=stress).die
    assert (die.value, die.doublings) == case.expected


class Told(Dice):
    """Dice that note each whole die they are told was made."""

    def __init__(self, faces: list[int]) -> None:
        super().__init__(faces)
        self.made: list[dice.DieResult] = []

    def rolling(self, label: str) -> None:
        pass

    def throwing(self, throw: dice.Throw) -> None:
        pass

    def taking_botch_dice(self, count: int) -> None:
        pass

    def die_made(self, die: dice.DieResult) -> None:
        self.made.append(die)


def test_a_simple_die_is_kept_with_its_zero_as_ten() -> None:
    """DE p. 7: on a simple die a zero counts as ten, in the die a recording
    keeps as in the number rolled."""
    told = Told([0])
    dice.simple_die(told)
    assert [made.value for made in told.made] == [10]


def test_no_botch_dice_throws_none() -> None:
    """DE p. 7: with no botch dice a first zero is simply zero, and the
    next throw is left for the next die."""
    thrown = Dice([0, 3])
    dice.stress_die(thrown, 0)
    assert thrown.faces == [3]


SIMPLE_DICE_ONLY = [
    Case("on, a zero is ten and nothing botches", "DE p. 7", True, (10, False)),
    Case("off, a zero checks for a botch", "DE p. 7", False, (0, True)),
]


@table(SIMPLE_DICE_ONLY)
def test_the_simple_dice_only_option(case: Case) -> None:
    saga = Saga(id="s", name="S", rule_options={"simple_dice_only": case.inputs})
    die = dice.stress_die(Dice([0, 0]), 1, saga=saga)
    assert (die.value, die.botched) == case.expected


LONE_BOTCH_DICE = [
    Case("zeroes on the botch dice are the botches", "DE p. 7", (3, [0, 4, 0]), 2),
    Case("no botch dice roll nothing", "DE p. 7", (0, [0]), 0),
]


@table(LONE_BOTCH_DICE)
def test_a_roll_of_botch_dice_alone(case: Case) -> None:
    count, faces = case.inputs
    assert dice.botch_roll(Dice(faces), count) == case.expected


def test_simple_dice_only_rolls_no_botch_dice_alone() -> None:
    """DE p. 7: with simple dice only, nothing botches."""
    saga = Saga(id="s", name="S", rule_options={"simple_dice_only": True})
    assert dice.botch_roll(Dice([0, 0]), 2, saga=saga) == 0


BOTCH_CHANCES = [
    Case(f"{count} botch dice", "DE p. 8", count, chance)
    for count, chance in (
        (1, 0.01),
        (2, 0.019),
        (3, 0.027),
        (4, 0.034),
        (5, 0.041),
        (6, 0.047),
        (7, 0.052),
        (8, 0.057),
        (9, 0.061),
        (10, 0.065),
    )
] + [
    Case("no botch dice cannot botch", "DE p. 7", 0, 0.0),
    Case("botch dice reduced below none cannot botch", "DE p. 7", -1, 0.0),
]


@table(BOTCH_CHANCES)
def test_the_chance_of_a_botch(case: Case) -> None:
    assert dice.botch_chance(case.inputs) == pytest.approx(case.expected, abs=0.0005)


EASE_FACTORS = [
    Case(f"{ease_factor} is {label}", "DE p. 8", ease_factor, label)
    for ease_factor, label in (
        (0, "Trivial"),
        (2, "Trivial"),
        (3, "Simple"),
        (6, "Easy"),
        (9, "Average"),
        (11, "Average"),
        (12, "Hard"),
        (15, "Very Hard"),
        (18, "Impressive"),
        (21, "Remarkable"),
        (24, "Almost impossible"),
        (30, "Almost impossible"),
    )
]


@table(EASE_FACTORS)
def test_an_ease_factors_word(case: Case) -> None:
    assert dice.ease_factor_label(case.inputs) == case.expected


AGAINST_AN_EASE_FACTOR = [
    Case("a total that equals it succeeds", "DE p. 7", (4, [5], 9), (True, 0)),
    Case("a total below it fails", "DE p. 7", (4, [4], 9), (False, -1)),
    Case("the margin is how far it exceeds", "DE p. 7", (9, [6], 12), (True, 3)),
    Case("a botch fails even at zero", "DE p. 7", (3, [0, 0], 0), (False, 0)),
    Case("no Ease Factor, no verdict", "DE p. 7", (4, [5], None), (None, None)),
]


@table(AGAINST_AN_EASE_FACTOR)
def test_a_roll_against_an_ease_factor(case: Case) -> None:
    modifiers, faces, ease_factor = case.inputs
    rolled = dice.roll(Dice(faces), modifiers, ease_factor=ease_factor)
    assert (rolled.succeeded, rolled.margin) == case.expected


ROLLED_TOTALS = [
    Case("modifiers and die", "DE p. 7", (9, 6, False), 15),
    Case("a zero that does not botch adds zero", "DE p. 7", (9, 0, False), 9),
    Case("a botch is never above zero", "DE p. 7", (9, 0, True), 0),
    Case("a botch keeps a negative modifier", "DE p. 7", (-2, 0, True), -2),
    Case("a negative modifier adds to a die", "DE p. 7", (-2, 6, False), 4),
]


@table(ROLLED_TOTALS)
def test_a_rolled_total(case: Case) -> None:
    assert dice.rolled_total(*case.inputs) == case.expected


def _on_attack(amount: float) -> Condition:
    return Condition(f"Attack {amount:+}", modifiers=[Modifier(ATTACK, amount=amount)])


CONDITION_SUMS = [
    Case("a positive sum rounds down", "DE p. 6", (1.5, 1), 2),
    Case("a negative sum rounds down too", "DE p. 6", (-1.5, -1), -3),
]


@table(CONDITION_SUMS)
def test_a_condition_sum_rounds_down(case: Case) -> None:
    held = [_on_attack(amount) for amount in case.inputs]
    assert conditions.amount(held, ATTACK) == case.expected


def _on_creo(amount: float) -> Condition:
    on_art = Modifier("art_score_effective", amount=amount, target="Creo")
    return Condition(f"Creo {amount:+}", modifiers=[on_art])


@table(CONDITION_SUMS)
def test_a_condition_sum_on_a_score_rounds_down(case: Case) -> None:
    magus = Character(id="m", name="M", type="magus")
    magus.conditions = [_on_creo(amount) for amount in case.inputs]
    assert scores.art_bonus(magus, "Creo")[0] == case.expected


def _sum(_context: None, amount: float) -> list[Line]:
    return [Line("Sum", amount=amount)]


ROLLED_SUMS = [
    Case("a fraction rounds down", "DE p. 6", (2.5, [6]), 8),
    Case("a negative fraction rounds down", "DE p. 6", (-1.5, [6]), 4),
    Case("a sum that stays negative rounds down", "DE p. 6", (-8.5, [6]), -3),
    Case("a botch keeps the rounded-down negative", "DE pp. 6-7", (-1.5, [0, 0]), -2),
    Case("a botch on a positive fraction is zero", "DE p. 7", (1.5, [0, 0]), 0),
]


@table(ROLLED_SUMS)
def test_a_roll_kinds_fractional_sum_rounds_down(case: Case) -> None:
    amount, faces = case.inputs
    kind = roll_engine.RollKind[float, None]("sample", sources=(_sum,))
    assert roll_engine.roll(kind, None, amount, Dice(faces)).total == case.expected
