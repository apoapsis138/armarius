"""A total carries the stages it ran, so the working a screen shows reads
those stages and can't disagree with the total (rules.stages)."""

from __future__ import annotations

from fractions import Fraction

from ars_magica_manager import casting_text, roll_record
from ars_magica_manager.rules import casting, stages
from ars_magica_manager.rules.breakdown import Breakdown, Line

HALVED_AND_RAISED = Breakdown(
    total=4,
    lines=[
        Line("Creo", amount=4),
        Line("Deficient Technique", multiplier=0.5),
        Line("Raised", multiplier=1.5),
    ],
)


def test_a_cast_carries_the_stages_it_ran_after_the_die():
    # (4 + die 2) halved, rounded down (DE p. 125), then half again,
    # rounded up (DE p. 69): 6 -> 3 -> 5, where one factor of 3/4 gives 4.
    found = casting.finish(HALVED_AND_RAISED, 2)
    assert (found.subtotal, found.total) == (6, 5)
    assert [w.stage.name for w in found.worked] == [stages.HALVE, stages.INCREASE]
    assert casting.casting_total(HALVED_AND_RAISED, 2) == 5


def test_every_reader_of_a_cast_names_each_stage_it_ran():
    # The stages of the 6 -> 3 -> 5 cast above: the working line, the roll
    # record and the grid's mark each show both, never one factor of 3/4.
    assert casting.factors(HALVED_AND_RAISED) == (Fraction(1, 2), Fraction(3, 2))
    assert casting.times_text(HALVED_AND_RAISED) == " × 1/2 × 3/2"
    assert roll_record.multiplier_of(HALVED_AND_RAISED) == "1/2 × 3/2"
    assert casting_text.halved_mark(HALVED_AND_RAISED) == "½×3/2"


def test_a_single_halving_reads_as_before():
    # (9 + die 2) halved, rounded down (DE p. 125): 11 -> 5.
    score = Breakdown(
        total=9,
        lines=[Line("Creo", amount=9), Line("Deficient Form", multiplier=0.5)],
    )
    assert casting.casting_total(score, 2) == 5
    assert casting.times_text(score) == " × 1/2"
    assert roll_record.multiplier_of(score) == "1/2"
    assert casting_text.halved_mark(score) == "½"


def test_two_halvings_are_one_stage_and_read_as_one_factor():
    # Two Deficiencies multiply and round once (DE p. 125): (9 + die 2)
    # x 1/4 = 2.75 -> 2.
    score = Breakdown(
        total=9,
        lines=[
            Line("Deficient Technique", multiplier=0.5),
            Line("Deficient Form", multiplier=0.5),
        ],
    )
    assert casting.casting_total(score, 2) == 2
    assert casting.times_text(score) == " × 1/4"
    assert casting.factors(score) == (Fraction(1, 4),)
    assert casting_text.halved_mark(score) == "¼"


def test_a_whole_score_has_no_working_after_the_die():
    score = Breakdown(total=9, lines=[Line("Creo", amount=9)])
    assert casting.casting_total(score, 2) == 11
    assert casting.times_text(score) == ""
    assert casting.factors(score) == ()
    assert roll_record.multiplier_of(score) == ""
    assert casting_text.halved_mark(score) == ""
