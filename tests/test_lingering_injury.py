"""A Lingering Injury at the Command seam: what aggravates it, what it takes
then, and how it recovers.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 135, 404-405
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from ann_kit import asked, done, last_words, saved, words
from conftest import INFO, Falls, assert_refused_unchanged, new_saga, writer_on
from rules_kit import MUNDANE, wound

from armarius.calendarium import days_later
from armarius.commands import (
    Advance,
    AggravateLingeringInjury,
    Desk,
    OverdidIt,
    RecoveryRoll,
    RemoveWound,
    RollAbility,
    SetMedics,
    UndoAdvance,
    WholeSaga,
)
from armarius.records import (
    MOST_WOUNDS,
    AbilityXp,
    Character,
    MagicalAid,
    Medic,
    TakenEntry,
)
from armarius.rules import Roll
from armarius.store import SagaReader

TODAY = INFO.date
WEEK_ON = days_later(TODAY, 7)
ANN = Character(
    id="ann",
    name="Ann",
    type="grog",
    abilities=(AbilityXp(id="ab_athletics", xp=5),),
    virtues_and_flaws=(TakenEntry(id="vf_lingering_injury", copy_id="i"),),
)


def exerting(path: Path, *claimed: str) -> RollAbility:
    return RollAbility(
        **asked(path),
        place=MUNDANE,
        mode="stress",
        ability_id="ab_athletics",
        characteristic="stamina",
        claimed_circumstances=claimed,
    )


def taken_by_it(roll: Roll) -> int:
    return sum(x.amount for x in roll.lines if "Lingering Injury" in x.label)


@pytest.mark.parametrize(
    ("claimed", "faces", "aggravates"),
    [
        (("physical_activity",), (0, 0), True),
        (("physical_activity",), (0, 5), False),
        ((), (0, 0), False),
    ],
    ids=["botched", "no botch", "not physical"],
)
def test_a_botch_in_physical_activity_aggravates_the_injury(
    tmp_path: Path, claimed: tuple[str, ...], faces: tuple[int, ...], aggravates: bool
) -> None:
    path = new_saga(tmp_path, ANN)
    with writer_on(path, dice=Falls(*faces, 5, 0, 0)) as writer:
        (first,) = done(writer, exerting(path, *claimed)).rolls
        assert taken_by_it(first) == (-1 if claimed else 0)
        injury = saved(path).lingering_injury_aggravated
        assert (injury is not None, saved(path).wounds) == (aggravates, ())
        with SagaReader.open(path) as saga:
            assert saga.get(Character, "ann").version == (2 if aggravates else 1)
        if not aggravates:
            assert saved(path) == ANN
            return
        assert last_words(path).endswith("It aggravated Ann's injury.")
        (then,) = done(writer, exerting(path, *claimed)).rolls
        assert taken_by_it(then) == -3
        assert not any("Wound" in each.label for each in then.lines)
        # Already aggravated, it is only as bad as it was.
        done(writer, exerting(path, *claimed))
        assert saved(path).lingering_injury_aggravated == injury


@pytest.mark.parametrize(
    ("face", "bonus", "said"),
    [
        (9, None, "it is as it was."),
        (4, 3, "it got no worse."),
        (2, 0, "it got no worse."),
    ],
)
def test_an_aggravated_injury_recovers_as_a_light_wound_does(
    tmp_path: Path, face: int, bonus: int | None, said: str
) -> None:
    path = new_saga(tmp_path, replace(ANN, stamina=1))
    with writer_on(path, dice=Falls(face)) as writer:
        done(writer, AggravateLingeringInjury(**asked(path)))
        injury = saved(path).lingering_injury_aggravated
        assert injury is not None and injury.day_taken == TODAY
        # It isn't one of their wounds, so doing too much makes none worse.
        assert_refused_unchanged(writer, path, OverdidIt(**asked(path)))
    due = new_saga(tmp_path, saved(path), info=replace(INFO, name="Due", date=WEEK_ON))
    with writer_on(due, dice=Falls(face)) as writer:
        done(writer, RecoveryRoll(**asked(due), wound_id=injury.id))
    left = saved(due).lingering_injury_aggravated
    assert (left and left.bonus) == bonus
    assert left is None or (left.level, left.interval_from) == ("Light", WEEK_ON)
    assert saved(due).wounds == ()
    assert said in last_words(due)


def test_a_medic_and_magical_aid_help_an_aggravated_injury_to_heal(
    tmp_path: Path,
) -> None:
    """As they do any Light Wound, when time passes. Baneful Circumstances put
    the roll off (DE p. 119)."""
    most = tuple(wound("Light", f"w-{each}") for each in range(MOST_WOUNDS))
    hugo = Character(
        id="hugo",
        name="Hugo",
        abilities=(AbilityXp(id="ab_chirurgy", specialty="cuts", xp=15),),
    )
    path = new_saga(tmp_path, replace(ANN, wounds=most), hugo)
    with writer_on(path) as writer:
        done(writer, AggravateLingeringInjury(**asked(path)))
        injury = saved(path).lingering_injury_aggravated
        assert injury is not None
        everything = (*(each.id for each in most), injury.id)
        tended = SetMedics(
            **asked(path),
            chirurgeon=Medic(character_id="hugo"),
            specialization_fits=everything,
        )
        done(writer, tended)
        medic = saved(path).chirurgeon
        assert medic is not None and medic.specialization_fits == everything
    aid = MagicalAid(name="Balm", bonus=2, first_day=TODAY, last_day=WEEK_ON)
    for baneful in (False, True):
        ann = replace(
            saved(path), wounds=(), magical_aid=aid, baneful_circumstances=baneful
        )
        again = new_saga(tmp_path, ann, hugo, info=replace(INFO, name=f"{baneful}"))
        with writer_on(again, dice=Falls(5)) as writer:
            with SagaReader.open(again) as saga:
                read = WholeSaga(saga.change_counter)
            done(writer, Advance(actor=Desk(), read=read, target=WEEK_ON))
            if baneful:
                assert saved(again).lingering_injury_aggravated == injury
                continue
            # The die, Hugo's 2, 1 for the specialization, and the Balm's 2.
            assert "Recovery roll of 10" in words(again)[-2]
            assert saved(again).lingering_injury_aggravated is None
            done(writer, UndoAdvance(actor=Desk()))
            assert saved(again).lingering_injury_aggravated == injury


def test_a_storyguide_takes_back_an_injury_aggravated_by_mistake(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, ANN, info=replace(INFO, name="Healthy"))
    whole = new_saga(tmp_path, replace(ANN, virtues_and_flaws=()))
    with writer_on(whole) as writer:
        none = AggravateLingeringInjury(**asked(whole))
        assert_refused_unchanged(writer, whole, none, match="no injury to aggravate")
    with writer_on(path) as writer:
        done(writer, AggravateLingeringInjury(**asked(path)))
        twice = AggravateLingeringInjury(**asked(path))
        assert_refused_unchanged(writer, path, twice, match="already aggravated")
        injury = saved(path).lingering_injury_aggravated
        assert injury is not None
        done(writer, RemoveWound(**asked(path), wound_id=injury.id))
    assert saved(path) == ANN
    making = replace(
        ANN, play_state="In Creation", lingering_injury_aggravated=wound("Light")
    )
    back = new_saga(tmp_path, making, info=replace(INFO, name="Put back"))
    with writer_on(back, dice=Falls(5)) as writer:
        (made,) = done(writer, exerting(back, "physical_activity")).rolls
    assert taken_by_it(made) == -1
