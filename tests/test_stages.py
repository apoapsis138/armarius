"""Every total finishes in the same stages after its sum: divide, add,
halve, increase, cap. Each stage rounds once, as its rule says, or down
when it doesn't (DE p. 6)."""

from __future__ import annotations

from fractions import Fraction

import pytest

from ars_magica_manager.rules import stages
from ars_magica_manager.rules.breakdown import Line


def test_two_halvings_in_one_total_are_multiplied_then_rounded_once():
    # Deficient Form and Holy Magic from a Hermetic text both halve the
    # Lab Total (DE p. 125; RoP: The Divine p. 67): 23 x 1/4 is 5.75 -> 5.
    found = stages.finish(
        23,
        [
            stages.halve(Line("Deficient Form", multiplier=0.5)),
            stages.halve(Line("Holy Magic", multiplier=0.5)),
        ],
    )
    assert found.total == 5
    assert found.factors() == (Fraction(1, 4),)


def test_a_finished_total_carries_its_subtotal_and_the_stages_it_ran():
    # Halved, rounded down (DE p. 125), then half again, rounded up (DE
    # p. 69): 6 -> 3 -> 5, where one factor of 3/4 would give 4.
    found = stages.finish(
        6,
        [
            stages.halve(Line("Deficient Form", multiplier=0.5)),
            stages.increase(Line("Affinity", multiplier=1.5)),
        ],
    )
    assert (found.subtotal, found.total) == (6, 5)
    assert [(w.stage.name, w.before, w.after) for w in found.worked] == [
        ("Halve", 6, 3),
        ("Increase", 3, 5),
    ]
    assert found.factors() == (Fraction(1, 2), Fraction(3, 2))


def test_a_total_with_no_stages_is_its_subtotal():
    found = stages.finish(17.5, [])
    assert (found.subtotal, found.total, found.worked) == (17.5, 17.5, ())
    assert found.whole == 17


def test_a_spontaneous_divide_rounds_down():
    # Non-fatiguing: Casting Score / 5 (DE p. 214), rounded down (DE p. 6).
    assert stages.finish(23, [stages.divide("Without Fatigue", 5)]).total == 4


def test_a_divisor_and_a_halving_each_round_once_in_order():
    # Fatiguing spontaneous with a Deficient Form: (score + die) / 2 (DE
    # p. 214), then halved (DE p. 125). 15 / 2 -> 7, then 7 / 2 -> 3.
    found = stages.finish(
        15,
        [
            stages.halve(Line("Deficient Form", multiplier=0.5)),
            stages.divide("Fatiguing", 2),
        ],
    )
    assert found.total == 3
    assert [(w.stage.name, w.before, w.after) for w in found.worked] == [
        (stages.DIVIDE, 15, 7),
        (stages.HALVE, 7, 3),
    ]
    assert found.factors(stages.HALVE, stages.INCREASE) == (Fraction(1, 2),)


def test_what_applies_to_the_casting_total_is_added_after_the_divide():
    # "Modifiers that affect the casting total are not divided" (DE
    # p. 214): Corrupted Arts' +3 to the Casting Total (DE pp. 123-124).
    found = stages.finish(
        23,
        [
            stages.add(Line("Corrupted Arts", amount=3)),
            stages.divide("Without Fatigue", 5),
        ],
    )
    assert found.total == 4 + 3


def test_a_halving_then_an_increase_round_down_then_up():
    # Halved and rounded down (DE p. 125), then increased by one half,
    # rounded up (Affinity, DE p. 69): 6 -> 3 -> 5. Rounded once it would
    # be 6 x 3/4 -> 4; increased first, 6 -> 9 -> 4.
    found = stages.finish(
        6,
        [
            stages.increase(Line("Affinity with Creo", multiplier=1.5)),
            stages.halve(Line("Deficient Technique", multiplier=0.5)),
        ],
    )
    assert found.total == 5


def test_a_cap_stops_the_total_at_its_ceiling():
    assert stages.finish(12, [stages.cap("Magic Theory", 9)]).total == 9
    assert stages.finish(6, [stages.cap("Magic Theory", 9)]).total == 6


def test_a_rule_that_gives_its_own_order_runs_in_it():
    both = [
        stages.halve(Line("Halved", multiplier=0.5)),
        stages.increase(Line("Increased", multiplier=1.5)),
    ]
    assert stages.finish(5, both).total == 3
    found = stages.finish(5, both, order=(stages.INCREASE, stages.HALVE))
    assert found.total == 4
    assert [w.stage.name for w in found.worked] == [stages.INCREASE, stages.HALVE]


def test_finished_rounds_the_total_down():
    # A total that isn't whole after its stages rounds down (DE p. 6).
    assert stages.finished(9.5, [stages.cap("Ceiling", 20)]) == 9
    assert stages.finished(9.5, []) == 9


def test_a_stage_its_order_leaves_out_is_refused():
    with pytest.raises(ValueError):
        stages.finish(10, [stages.cap("Cap", 5)], order=(stages.HALVE,))


def test_multiplier_lines_become_a_halving_and_an_increase():
    found = stages.from_lines(
        [
            Line("Creo", amount=10),
            Line("Deficient Form", multiplier=0.5),
            Line("Affinity with Creo", multiplier=1.5),
        ]
    )
    assert [(s.name, [line.label for line in s.steps]) for s in found] == [
        (stages.HALVE, ["Deficient Form"]),
        (stages.INCREASE, ["Affinity with Creo"]),
    ]
