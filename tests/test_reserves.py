"""Reserves of Strength at the Command seam: what they add, how often they are
drawn on, and the two Fatigue rolls they cost.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 29, 106, 119-120,
403-404
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from ann_kit import asked, done, saved, words
from conftest import INFO, Falls, assert_refused_unchanged, new_saga, writer_on
from rules_kit import MUNDANE, wound

from armarius.calendarium import days_later
from armarius.commands import (
    Advance,
    Command,
    Desk,
    DrawOnReserves,
    EveryCondition,
    FatigueMarks,
    LatestRoll,
    OwnCondition,
    RestEveryone,
    RollAbility,
    SetDate,
    SetFatigueMarks,
    SpendConfidence,
    StopDrawingOnReserves,
    WholeSaga,
)
from armarius.records import Character, SagaDate, TakenEntry
from armarius.rules import EnteredFaces
from armarius.store import SagaReader

TODAY = INFO.date
TONIGHT = replace(TODAY, night=True)
TOMORROW = days_later(TODAY, 1)
ANN = Character(
    id="ann",
    name="Ann",
    type="companion",
    virtues_and_flaws=(TakenEntry(id="vf_reserves_of_strength", copy_id="r"),),
)


def to_date(path: Path, target: SagaDate, *, by_hand: bool = False) -> Command:
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    if by_hand:
        return SetDate(actor=Desk(), read=read, target=target)
    return Advance(actor=Desk(), read=read, target=target)


def test_reserves_add_three_to_strength_until_they_stop_and_only_once_a_day(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, ANN)

    def adds(characteristic: Any) -> int:
        roll = RollAbility(
            **asked(path),
            place=MUNDANE,
            mode="simple",
            ability_id="ab_athletics",
            characteristic=characteristic,
        )
        (made,) = done(writer, roll).rolls
        found = [each for each in made.lines if "Reserves" in each.label]
        assert all(each.citation.page == 106 for each in found)
        return sum(each.amount for each in found)

    with writer_on(path, dice=Falls(5, 5, 5, 9, 9, 5)) as writer:
        assert adds("strength") == 0
        done(writer, DrawOnReserves(**asked(path)))
        assert (adds("strength"), adds("stamina")) == (3, 0)
        again = assert_refused_unchanged(writer, path, DrawOnReserves(**asked(path)))
        assert "already drawing" in again.words
        done(writer, StopDrawingOnReserves(**asked(path)))
        assert adds("strength") == 0
        draw = DrawOnReserves(**asked(path))
        assert_refused_unchanged(writer, path, draw, match="today")
        done(writer, to_date(path, TONIGHT))
        draw = DrawOnReserves(**asked(path))
        assert_refused_unchanged(writer, path, draw, match="today")
        done(writer, to_date(path, TOMORROW))
        done(writer, DrawOnReserves(**asked(path)))
    assert saved(path).reserves_on


def test_two_fatigue_rolls_pay_for_them_and_each_takes_confidence(
    tmp_path: Path,
) -> None:
    """The second is thrown with what the first cost, and either may be read
    again if its answer was lost."""
    path = new_saga(tmp_path, replace(ANN, reserves_on=True, short_term_fatigue=1))
    stop = StopDrawingOnReserves(**asked(path), request_id="s-1")
    # 4 misses 6 - 0, and leaves them Weary; 5 - 1 misses too.
    with writer_on(path, dice=Falls(4, 5)) as writer:
        made = done(writer, stop)
        assert len(set(made.roll_ids)) == len(made.rolls) == 2
        assert [sum(x.amount for x in each.lines) for each in made.rolls] == [0, -1]
        after = saved(path)
        assert (after.short_term_fatigue, after.reserves_on) == (3, False)
        assert after.reserves_used_on == TODAY
        lost = LatestRoll(actor=Desk(), character_id="ann", roll_request_id="s-1")
        assert done(writer, lost).roll_ids == made.roll_ids
        for left, roll_id in zip((2, 1), made.roll_ids, strict=True):
            done(writer, SpendConfidence(**asked(path), roll_id=roll_id, points=1))
            assert saved(path).short_term_fatigue == left
        assert not saved(path).reserves_on
    assert words(path)[0].startswith("Ann stopped drawing on their Reserves")


@pytest.mark.parametrize(
    ("tired", "faces", "spends", "left"),
    [
        # Raised, the first leaves them Winded, so the 6 of the second holds.
        (1, (4, 6), (0,), 1),
        # Points spent on the second already stay on it.
        (1, (4, 4), (1, 0), 1),
        # Two for the botch, whatever penalty it was thrown at.
        (1, (4, 0, 0), (0,), 3),
        # Winded or Fresh, the second is the same roll, and isn't told again.
        (0, (4, 6), (0,), 0),
    ],
)
def test_confidence_on_the_first_roll_judges_the_second_again(
    tmp_path: Path,
    tired: int,
    faces: tuple[int, ...],
    spends: tuple[int, ...],
    left: int,
) -> None:
    """At the penalty it would have had, the first made (DE pp. 29, 403)."""
    ann = replace(ANN, reserves_on=True, short_term_fatigue=tired)
    path = new_saga(tmp_path, ann)
    stop = StopDrawingOnReserves(**asked(path), request_id="s-1")
    with writer_on(path, dice=Falls(*faces)) as writer:
        ids = done(writer, stop).roll_ids
        for each in spends:
            spend = SpendConfidence(**asked(path), roll_id=ids[each], points=1)
            told = done(writer, spend).roll_ids
            assert told == (ids if tired and not each else ids[each : each + 1])
        assert saved(path).short_term_fatigue == left
        lost = LatestRoll(actor=Desk(), character_id="ann", roll_request_id="s-1")
        again = done(writer, lost)
    assert again.roll_ids == ids
    first, second = again.rolls
    assert first.target is not None and first.total >= first.target.amount
    # Winded takes nothing from it.
    assert not any("Fatigue" in each.label for each in second.lines)
    assert second.botched == (0 in faces)


@pytest.mark.parametrize("by_hand", [False, True])
def test_baneful_circumstances_keep_reserves_on_and_their_rolls_owed(
    tmp_path: Path, by_hand: bool
) -> None:
    """A move that gives no level back leaves the two rolls to be made (DE pp.
    106, 119-120)."""
    path = new_saga(tmp_path, replace(ANN, baneful_circumstances=True))
    with writer_on(path, dice=Falls(2, 2)) as writer:
        done(writer, DrawOnReserves(**asked(path)))
        done(writer, to_date(path, TOMORROW, by_hand=by_hand))
        assert saved(path).reserves_on
        made = done(writer, StopDrawingOnReserves(**asked(path)))
        assert len(made.rolls) == 2
        done(writer, to_date(path, replace(TOMORROW, night=True)))
        after = saved(path)
        assert (after.short_term_fatigue, after.reserves_on) == (2, False)
        # The day they stopped is the last they drew on them.
        assert_refused_unchanged(writer, path, DrawOnReserves(**asked(path)))


@pytest.mark.parametrize("by_hand", [False, True])
def test_any_other_move_ends_reserves_with_no_roll(
    tmp_path: Path, by_hand: bool
) -> None:
    path = new_saga(tmp_path, ANN)
    with writer_on(path, dice=(dice := Falls(2, 2))) as writer:
        done(writer, DrawOnReserves(**asked(path)))
        done(writer, RestEveryone(actor=Desk()))
        assert saved(path).reserves_on
        done(writer, to_date(path, TONIGHT, by_hand=by_hand))
        assert (saved(path).reserves_on, dice.left) == (False, [2, 2])
        assert words(path)[-1] != "Everyone rested."
        # The same day still.
        assert_refused_unchanged(writer, path, DrawOnReserves(**asked(path)))


@pytest.mark.parametrize("by_hand", [False, True])
def test_the_last_day_reserves_were_on_is_the_day_they_were_used(
    tmp_path: Path, by_hand: bool
) -> None:
    """However many days Baneful Circumstances kept them on for."""
    path = new_saga(tmp_path, replace(ANN, baneful_circumstances=True))
    with writer_on(path) as writer:
        done(writer, DrawOnReserves(**asked(path)))
        done(writer, to_date(path, TOMORROW))
        lifted = SetFatigueMarks(
            **asked(path),
            not_resting=False,
            travelling_hard=False,
            travelling_on_foot=False,
            baneful_circumstances=False,
        )
        done(writer, lifted)
        tomorrow_night = replace(TOMORROW, night=True)
        done(writer, to_date(path, tomorrow_night, by_hand=by_hand))
        assert not saved(path).reserves_on
        draw = DrawOnReserves(**asked(path))
        assert_refused_unchanged(writer, path, draw, match="today")


def test_a_move_that_rests_where_it_began_leaves_reserves_on(tmp_path: Path) -> None:
    last_week = days_later(TODAY, -7)
    due = replace(wound("Light"), day_taken=last_week, interval_from=last_week)
    bob = Character(id="bob", name="Bob", type="companion", wounds=(due,))
    path = new_saga(tmp_path, replace(ANN, reserves_on=True), bob)
    with writer_on(path, dice=Falls(5)) as writer:
        move = done(writer, to_date(path, TOMORROW)).move
        assert move is not None
        assert (move.stopped, move.reached) == ("confidence", TODAY)
        assert saved(path).reserves_on
        done(writer, to_date(path, TOMORROW))
        assert not saved(path).reserves_on


def test_reserves_nobody_can_draw_on_or_stop_are_refused(tmp_path: Path) -> None:
    refused: list[tuple[dict[str, Any], str]] = [
        ({"virtues_and_flaws": ()}, "has no Reserves of Strength"),
        ({"play_state": "In Creation"}, "In Creation"),
        ({"dead_on": TODAY, "death_cause": "injury"}, "is dead"),
        ({"long_term_fatigue": 5}, "is Unconscious"),
        ({"wounds": (wound("Incapacitating"),)}, "is Incapacitated"),
    ]
    for number, (changed, said) in enumerate(refused):
        info = replace(INFO, name=f"Saga {number}")
        path = new_saga(tmp_path, replace(ANN, **changed), info=info)
        with writer_on(path) as writer:
            draw = DrawOnReserves(**asked(path))
            assert_refused_unchanged(writer, path, draw, match=said)
    making = replace(ANN, play_state="In Creation", reserves_on=True)
    path = new_saga(tmp_path, making, info=replace(INFO, name="Put back"))
    with writer_on(path, dice=Falls(5)) as writer:
        roll = RollAbility(
            **asked(path),
            place=MUNDANE,
            mode="simple",
            ability_id="ab_athletics",
            characteristic="strength",
        )
        (made,) = done(writer, roll).rolls
        assert not any("Reserves" in each.label for each in made.lines)
    path, dice = new_saga(tmp_path, ANN), Falls(5, 5)
    with writer_on(path, dice=dice) as writer:
        stop = StopDrawingOnReserves(**asked(path))
        assert_refused_unchanged(writer, path, stop, match="isn't drawing", dice=dice)


@pytest.mark.parametrize(
    ("faces", "said"),
    [((2,), "more dice than were entered"), ((2, 2, 9), "More dice were entered")],
)
def test_dice_entered_for_both_rolls_are_neither_short_nor_over(
    tmp_path: Path, faces: tuple[int, ...], said: str
) -> None:
    info = replace(INFO, who_rolls="every")
    path = new_saga(tmp_path, replace(ANN, reserves_on=True), info=info)
    with writer_on(path) as writer:
        stop = StopDrawingOnReserves(
            **asked(path), entered=EnteredFaces(faces=faces, mode="stress")
        )
        assert_refused_unchanged(writer, path, stop, match=said)
        both = replace(stop, entered=EnteredFaces(faces=(9, 9), mode="stress"))
        assert len(done(writer, both).rolls) == 2


def test_conditions_changed_with_reserves_are_changed_before_their_rolls(
    tmp_path: Path,
) -> None:
    path, dice = new_saga(tmp_path, replace(ANN, reserves_on=True)), Falls(9, 9)
    with writer_on(path, dice=dice) as writer:
        marks = FatigueMarks(travelling_hard=True)
        wanted = EveryCondition(marks=marks, own=(OwnCondition(name="Blinded"),))
        stop = StopDrawingOnReserves(**asked(path), conditions=wanted)
        no_state = replace(stop, conditions=replace(wanted, states=("berserk",)))
        assert_refused_unchanged(writer, path, no_state, match="state", dice=dice)
        assert len(done(writer, stop).rolls) == 2
    after = saved(path)
    assert after.travelling_hard and not after.reserves_on
    assert [each.name for each in after.conditions] == ["Blinded"]
    (told,) = words(path)
    assert "stopped drawing" in told and "Blinded" in told
