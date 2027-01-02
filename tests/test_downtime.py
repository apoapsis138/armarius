"""Run Downtime at the Command seam: season after season in one Command, where it
stops, what its answer tells, and the one Undo Advance that takes it all back."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    MAY_CAST,
    Falls,
    assert_refused_unchanged,
    new_saga,
    saga_snapshot,
    writer_on,
)
from rules_kit import wound
from season_kit import LOST, SPRING, STUDY, advance
from test_bound_to_realm import ANN, HOME, KEEP

from armarius.calendarium import SeasonYear, first_morning, last_night
from armarius.commands import (
    Applied,
    Desk,
    Move,
    RecordsRead,
    RunDowntime,
    Seat,
    SingleWriter,
    SpendConfidence,
    UndoAdvance,
    WholeSaga,
    why_no_run,
)
from armarius.commands.due import Due, Outcome
from armarius.diary_lines import DiaryLine
from armarius.records import (
    SEASONS,
    Activity,
    Character,
    Record,
    SagaDate,
    SagaInfo,
    Season,
    SeasonPlan,
)
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.store import SagaReader, SagaReads

MARCUS = Character(
    id="marcus", name="Marcus", type="magus", owner="ana", virtues_and_flaws=MAY_CAST
)
PELAGIUS = Character(id="pelagius", name="Pelagius", type="grog")
WINTER = SeasonYear("Winter", 1220)
HEALING = replace(wound("Light"), interval_from=SagaDate(year=1220, month=6, day=3))


def planned(*seasons: Season, activity: Activity = STUDY) -> list[SeasonPlan]:
    return [
        SeasonPlan(
            id=season.lower(),
            character_id="marcus",
            year=1220,
            season=season,
            activity=activity,
        )
        for season in seasons
    ]


def run(path: Path, until: SeasonYear = WINTER, **said: Any) -> RunDowntime:
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    return RunDowntime(**{"actor": Desk(), "read": read, "until": until} | said)


def played(writer: SingleWriter, asked: RunDowntime) -> Move:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result
    assert result.move is not None
    return result.move


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, MARCUS, PELAGIUS, *planned(*SEASONS))


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("sg", "storyguide")
        single.admit("ana", "player")
        yield single


@pytest.mark.parametrize(
    ("until", "said"),
    [
        (SPRING, "Downtime runs until a season after Spring 1220."),
        (SeasonYear("Winter", 1219), "Downtime runs until a season after Spring 1220."),
        (SeasonYear("Summer", 1245), "Downtime runs at most 25 years at once."),
        (SeasonYear("Winter", 9999), "Downtime runs at most 25 years at once."),
    ],
)
def test_a_run_goes_to_a_later_season_at_most_25_years_on(
    path: Path, writer: SingleWriter, until: SeasonYear, said: str
) -> None:
    assert_refused_unchanged(
        writer, path, run(path, until), reason="invalid", match=said
    )
    assert why_no_run(SPRING, SeasonYear("Spring", 1245)) == ""


@pytest.mark.parametrize(
    "wrong",
    [{"season": "Lent"}, {"year": 0}, {"year": 10000}, {"year": "1221"}, {"more": 1}],
)
def test_wire_decoder_refuses_a_season_the_calendar_lacks(
    wrong: dict[str, object],
) -> None:
    message = {
        "type": "run_downtime",
        "request_id": "r1",
        "change_counter": 0,
        "season": "Winter",
        "year": 1221,
        "as_role": "storyguide",
    }
    asked = decode_client_message(json.dumps(message).encode())
    assert asked.type == "run_downtime"
    with pytest.raises(WireProtocolError) as caught:
        decode_client_message(json.dumps({**message, **wrong}).encode())
    assert caught.value.code == "malformed"


def test_only_a_storyguide_runs_downtime_and_only_on_the_saga_as_read(
    path: Path, writer: SingleWriter
) -> None:
    by_player = run(path, actor=Seat("ana"))
    assert_refused_unchanged(writer, path, by_player, reason="not permitted")
    at_first = run(path)
    assert played(writer, run(path, actor=Seat("sg"))).stopped == "target"
    assert_refused_unchanged(writer, path, at_first, reason="stale")


def test_a_run_goes_no_further_than_the_calendar(tmp_path: Path) -> None:
    info = SagaInfo(name="Durenmar", date=SagaDate(year=9999, month=9, day=1))
    path = new_saga(tmp_path, PELAGIUS, info=info)
    with writer_on(path) as writer:
        past = run(path, SeasonYear("Spring", 10000))
        said = "The calendar ends with the year 9999."
        assert_refused_unchanged(writer, path, past, reason="invalid", match=said)
        last = played(writer, run(path, SeasonYear("Winter", 9999)))
        assert last.stopped == "target"


def test_a_run_does_all_that_as_many_advances_do(tmp_path: Path) -> None:
    def after(folder: str, *, at_once: bool) -> tuple[object, ...]:
        (tmp_path / folder).mkdir()
        path = new_saga(tmp_path / folder, MARCUS, PELAGIUS, *planned(*SEASONS))
        with writer_on(path) as writer:
            if at_once:
                move = played(writer, run(path))
                assert move == Move(
                    (), first_morning(WINTER), "target", "Winter 1220 has begun."
                )
            else:
                for _ in range(3):
                    assert isinstance(advance(writer, path), Applied)
        with SagaReader.open(path) as saga:
            return (
                saga.info(),
                [each.record for each in saga.find(Character)],
                [
                    replace(each.record, id="")
                    for each in saga.season_plans(character_id="pelagius")
                ],
                [(each.date, each.words) for each in saga.diary()],
            )

    assert after("run", at_once=True) == after("advances", at_once=False)


def test_one_undo_takes_back_the_whole_run(path: Path, writer: SingleWriter) -> None:
    def records() -> tuple[object, ...]:
        with SagaReader.open(path) as saga:
            return (
                saga.info(),
                [each.record for each in saga.find(Character)],
                [each.record for each in saga.find(SeasonPlan)],
            )

    before = records()
    played(writer, run(path))
    assert records() != before
    assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    assert records() == before
    with SagaReader.open(path) as saga:
        *of_the_run, of_the_undo = saga.diary()
        assert len(of_the_run) > 1
        assert all(each.undone for each in of_the_run)
        assert not of_the_undo.undone
    assert_refused_unchanged(writer, path, UndoAdvance(actor=Desk()))


@pytest.mark.parametrize(
    ("plans", "why"),
    [
        (planned("Spring"), "Summer 1220 can't end yet. Marcus has no plan for it."),
        (
            [*planned("Spring"), *planned("Summer", activity=LOST)],
            "Summer 1220 can't end yet. Marcus can't do what is planned for it: ",
        ),
    ],
)
def test_a_run_stops_before_a_season_that_lacks_a_plan(
    tmp_path: Path, plans: list[SeasonPlan], why: str
) -> None:
    """There it says who, and begins no run from there."""
    path = new_saga(tmp_path, MARCUS, *plans)
    with writer_on(path) as writer:
        move = played(writer, run(path))
        assert move.reached == SagaDate(year=1220, month=6, day=1)
        assert move.stopped == "plans" and move.why.startswith(why)
        refused = assert_refused_unchanged(writer, path, run(path), reason="invalid")
        assert refused.words == move.why
        assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    with SagaReader.open(path) as saga:
        assert season_ids(saga) == {each.id for each in plans}


def season_ids(saga: SagaReads) -> set[str]:
    return {each.record.id for each in saga.find(SeasonPlan)}


@pytest.mark.parametrize("run_by", ["", "other"])
def test_a_run_stops_at_what_falls_due_and_names_nobody(
    tmp_path: Path, run_by: str
) -> None:
    """Nor does it tell a storyguide of anything worked out, and someone only
    another one runs stops it in the same words."""
    day = SagaDate(year=1220, month=7, day=4)

    def strikes(saga: SagaReads, last: SagaDate, _: object) -> Due | None:
        if saga.info().date >= day or last < day:
            return None
        outcome = Outcome(DiaryLine("Pelagius was struck down.", "wound"), stops=True)
        return Due(when=day, record_id="pelagius", work=lambda _: outcome)

    struck = replace(PELAGIUS, storyguide_id=run_by)
    path = new_saga(tmp_path, MARCUS, struck, *planned(*SEASONS))
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        asked = run(path, actor=Seat("sg"), sources=(strikes,))
        assert played(writer, asked) == Move(
            (),
            day,
            "something due",
            "Something fell due that needs a storyguide, so the date rests there.",
        )
    with SagaReader.open(path) as saga:
        (last,) = saga.diary()[-1:]
        assert last.words == "The saga came to rest on the morning of 4 July 1220."


@pytest.mark.parametrize(
    ("records", "rests"),
    [
        (
            (replace(PELAGIUS, wounds=(HEALING,)),),
            SagaDate(year=1220, month=6, day=10),
        ),
        ((KEEP, HOME, ANN), last_night(SPRING)),
    ],
    ids=["recovery", "staying well"],
)
def test_a_run_rests_at_each_roll_the_host_throws(
    tmp_path: Path, records: tuple[Record, ...], rests: SagaDate
) -> None:
    info = SagaInfo(
        name="Durenmar",
        date=SagaDate(year=1220, month=3, day=1),
        who_rolls="allowed",
    )
    path = new_saga(tmp_path, *records, info=info)
    with writer_on(path, dice=Falls()) as writer:
        move = played(writer, run(path, own_dice=True))
        assert move.reached == rests
        assert move.stopped == "dice due"
        before = saga_snapshot(path)
        assert_refused_unchanged(
            writer, path, run(path, own_dice=True), match="already waits"
        )
        assert saga_snapshot(path) == before


def test_a_run_rests_where_confidence_can_be_spent_and_goes_on_after(
    tmp_path: Path,
) -> None:
    """DE p. 29. Only a roll for someone its asker runs stops it."""
    bold = replace(PELAGIUS, type="companion", wounds=(HEALING,))
    path = new_saga(tmp_path, bold, replace(bold, id="other", storyguide_id="other"))
    with writer_on(path, dice=Falls(9, 9, 9)) as writer:
        writer.admit("sg", "storyguide")
        result = writer.submit(run(path, actor=Seat("sg"))).result(10)
        assert isinstance(result, Applied) and result.move is not None
        assert result.move.stopped == "confidence"
        assert result.move.reached == SagaDate(year=1220, month=6, day=10)
        assert "Pelagius" not in result.move.why
        with SagaReader.open(path) as saga:
            read = RecordsRead(saga.versions(["pelagius"]))
        spent = SpendConfidence(
            actor=Seat("sg"),
            read=read,
            character_id="pelagius",
            roll_id=result.roll_ids[0],
            points=1,
        )
        assert isinstance(writer.submit(spent).result(10), Applied)
        assert played(writer, run(path, actor=Seat("sg"))).stopped == "target"
