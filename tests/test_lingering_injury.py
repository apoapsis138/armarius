"""A Lingering Injury at the Command seam: what aggravates it, what it takes
then, and how it recovers.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 135, 404-405
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, Falls, assert_refused_unchanged, new_saga, writer_on
from rules_kit import MUNDANE

from armarius.calendarium import days_later
from armarius.commands import (
    AggravateLingeringInjury,
    Applied,
    Command,
    Desk,
    OverdidIt,
    RecordsRead,
    RecoveryRoll,
    RemoveWound,
    RollAbility,
    SingleWriter,
)
from armarius.records import AbilityXp, Character, TakenEntry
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


def saved(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "ann").record


def last_words(path: Path) -> str:
    with SagaReader.open(path) as saga:
        return list(saga.diary())[-1].words


def asked(path: Path) -> dict[str, Any]:
    with SagaReader.open(path) as saga:
        read = RecordsRead({"ann": saga.get(Character, "ann").version})
    return {"actor": Desk(), "read": read, "character_id": "ann"}


def done(writer: SingleWriter, command: Command) -> Applied:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result
    return result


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
    # The week is over.
    due = new_saga(tmp_path, saved(path), info=replace(INFO, name="Due", date=WEEK_ON))
    with writer_on(due, dice=Falls(face)) as writer:
        done(writer, RecoveryRoll(**asked(due), wound_id=injury.id))
    left = saved(due).lingering_injury_aggravated
    assert (left and left.bonus) == bonus
    assert left is None or (left.level, left.interval_from) == ("Light", WEEK_ON)
    assert saved(due).wounds == ()
    assert said in last_words(due)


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
