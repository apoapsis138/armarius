"""Time lost to wounds at the Command seam: which days of a season are counted
as the date moves, and what puts them back (DE p. 405)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import new_saga, writer_on

from armarius.calendarium import SeasonYear, first_morning, last_night
from armarius.commands import (
    Advance,
    AdvanceSeason,
    Applied,
    Command,
    Desk,
    SetDate,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.due import Due, DueSource, Outcome, Working
from armarius.records import (
    Character,
    DaysHurt,
    SagaDate,
    SagaInfo,
    Wound,
    WoundLevel,
)
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader, SagaReads

SPRING = SeasonYear("Spring", 1220)
BEGINS = first_morning(SPRING)
ENDS = last_night(SPRING)
JUNE = SagaDate(year=1220, month=6, day=10)


def hurt(*levels: WoundLevel) -> Character:
    wounds = tuple(
        Wound(
            id=f"w{at}",
            level=level,
            cause="injury",
            day_taken=BEGINS,
            interval_from=BEGINS,
        )
        for at, level in enumerate(levels)
    )
    return Character(id="ann", name="Ann", storyguide_id="sg", wounds=wounds)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(
        tmp_path,
        hurt("Medium"),
        Character(id="bob", name="Bob"),
        info=SagaInfo(name="Durenmar", date=BEGINS),
    )


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        yield single


def ann(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "ann").record


def whole(path: Path) -> WholeSaga:
    with SagaReader.open(path) as saga:
        return WholeSaga(saga.change_counter)


def done(writer: SingleWriter, asked: Command | UndoAdvance) -> None:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result


def advance(
    writer: SingleWriter, path: Path, to: SagaDate, *sources: DueSource
) -> None:
    done(writer, Advance(actor=Desk(), read=whole(path), target=to, sources=sources))


def spring(moderate: int = 0, severe: int = 0, until: SagaDate = ENDS) -> DaysHurt:
    return DaysHurt(until=until, moderate=moderate, severe=severe)


@pytest.mark.parametrize(
    ("levels", "counted"),
    [
        (("Light", "Light"), None),
        (("Medium",), spring(moderate=92)),
        (("Heavy",), spring(moderate=92)),
        (("Heavy", "Light"), spring(severe=92)),
        (("Incapacitating",), spring(severe=92)),
    ],
)
def test_every_day_of_a_season_at_a_penalty_is_counted(
    tmp_path: Path, levels: tuple[WoundLevel, ...], counted: DaysHurt | None
):
    path = new_saga(
        tmp_path, hurt(*levels), info=SagaInfo(name="Durenmar", date=BEGINS)
    )
    with writer_on(path) as writer:
        advance(writer, path, last_night(SPRING))
    assert ann(path).days_hurt == counted


def test_a_day_is_counted_once_at_its_night_however_the_date_gets_there(
    writer: SingleWriter, path: Path
):
    first = replace(BEGINS, night=True)
    advance(writer, path, first)
    assert ann(path).days_hurt == spring(moderate=1, until=first)
    advance(writer, path, replace(BEGINS, day=2))
    assert ann(path).days_hurt == spring(moderate=1, until=first)
    thirtieth = replace(BEGINS, day=30)
    advance(writer, path, thirtieth)
    assert ann(path).days_hurt == spring(moderate=29, until=thirtieth)


def test_days_are_counted_by_the_wounds_of_each(writer: SingleWriter, path: Path):
    """A wound that worsens on the way counts as it was until then."""
    worsens = replace(BEGINS, day=11)

    def source(saga: SagaReads, last: SagaDate) -> Due | None:
        who = saga.get(Character, "ann").record

        def work(working: Working) -> Outcome:
            working.put(replace(who, wounds=hurt("Heavy", "Medium").wounds))
            return Outcome("Ann is worse.")

        return (
            None
            if len(who.wounds) > 1
            else Due(when=worsens, record_id="ann", work=work)
        )

    rests = replace(BEGINS, day=15, night=True)
    advance(writer, path, rests, source)
    assert ann(path).days_hurt == spring(moderate=10, severe=5, until=rests)


def test_a_date_set_by_hand_counts_nothing_and_a_new_season_starts_at_none(
    writer: SingleWriter, path: Path
):
    advance(writer, path, replace(BEGINS, day=21))
    done(writer, SetDate(actor=Desk(), read=whole(path), target=BEGINS))
    counted = spring(moderate=20, until=replace(BEGINS, day=21))
    assert ann(path).days_hurt == counted
    # The same days again were counted already.
    advance(writer, path, replace(BEGINS, day=11))
    assert ann(path).days_hurt == counted
    advance(writer, path, last_night(SPRING))
    assert ann(path).days_hurt == spring(moderate=92)
    done(writer, AdvanceSeason(actor=Desk(), read=whole(path), sources=()))
    advance(writer, path, JUNE)
    assert ann(path).days_hurt == DaysHurt(until=JUNE, moderate=9)
    done(writer, UndoAdvance(actor=Desk()))
    assert ann(path).days_hurt == spring(moderate=92)


def test_days_hurt_are_told_only_to_whoever_reads_of_them(
    writer: SingleWriter, path: Path
):
    writer.admit("sg", "storyguide")
    writer.admit("ana", "player")
    advance(writer, path, last_night(SPRING))
    with SagaReader.open(path) as saga:
        told = [entry.words for entry in saga.diary()]
        mine, theirs = (
            seat_view(saga, viewer)
            for viewer in (Viewer("sg", "storyguide"), Viewer("ana", "player"))
        )
    line = "Ann has been badly hurt in Spring 1220: 92 days at -3 to -5."
    assert line in told
    assert line in [entry.words for entry in mine.diary]
    assert "Ann" not in " ".join(entry.words for entry in theirs.diary)
