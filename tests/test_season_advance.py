"""Season advance at the Command seam: from the host's desktop or a
storyguide's Remote seat, checked against the whole saga, its dice from the
injected source."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import Falls, assert_refused_unchanged, new_saga, writer_on

from armarius.commands import (
    Actor,
    Advance,
    AdvanceSeason,
    Applied,
    ChangeEvent,
    Create,
    Desk,
    Move,
    Refused,
    Result,
    Seat,
    SetDate,
    SingleWriter,
    WholeSaga,
)
from armarius.commands.due import SeasonWork, Working
from armarius.diary_lines import DiaryLine
from armarius.records import Character, Covenant, SagaDate, SagaInfo
from armarius.rules.dice import SeededDice
from armarius.store import SagaReader, SagaStore


@pytest.fixture
def autumn(tmp_path: Path) -> Path:
    return new_saga(
        tmp_path,
        info=SagaInfo(name="Durenmar", date=SagaDate(year=1220, month=9, day=1)),
    )


@pytest.fixture
def writer(autumn: Path) -> Iterator[SingleWriter]:
    with writer_on(autumn) as single:
        yield single


def advance(writer: SingleWriter, path: Path, actor: Actor | None = None) -> Result:
    with SagaReader.open(path) as saga:
        counter = saga.change_counter
    asked = AdvanceSeason(actor=actor or Desk(), read=WholeSaga(counter))
    return writer.submit(asked).result(10)


def test_the_desk_advances_the_season_into_the_next_year(
    autumn: Path, writer: SingleWriter
):
    first = advance(writer, autumn)
    second = advance(writer, autumn)

    winter = SagaDate(year=1220, month=12, day=1)
    spring = SagaDate(year=1221, month=3, day=1)
    assert first == Applied(
        ChangeEvent(1, frozenset(), saga=True),
        move=Move((), winter, "target", "Winter 1220 has begun."),
    )
    assert second == Applied(
        ChangeEvent(2, frozenset(), saga=True),
        move=Move((), spring, "target", "Spring 1221 has begun."),
    )
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == spring
        assert [(e.date, e.words) for e in saga.diary()] == [
            (winter, "The saga moved on to Winter 1220."),
            (spring, "The saga moved on to Spring 1221."),
        ]


def test_a_season_ends_from_any_day_in_it_and_the_calendars_last_doesnt(
    autumn: Path,
):
    def stand_at(year: int, month: int, day: int) -> None:
        night = SagaDate(year=year, month=month, day=day, night=True)
        with SagaStore.open(autumn) as saga, saga.write() as tx:
            tx.set_info(SagaInfo(name="Durenmar", date=night))

    stand_at(1221, 2, 28)
    with writer_on(autumn) as writer:
        assert isinstance(advance(writer, autumn), Applied)
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == SagaDate(year=1221, month=3, day=1)

    def ages(working: Working) -> SeasonWork:
        line = DiaryLine(f"The die fell {working.dice.face(10)}.", "season")
        return SeasonWork(line, frozenset())

    stand_at(9999, 12, 31)
    dice = Falls(5)
    with SagaReader.open(autumn) as saga:
        read = WholeSaga(saga.change_counter)
    with writer_on(autumn, dice=dice) as writer:
        assert_refused_unchanged(
            writer,
            autumn,
            AdvanceSeason(actor=Desk(), read=read, steps=(ages,)),
            reason="invalid",
            match="The calendar ends with the year 9999.",
            dice=dice,
        )


def test_a_storyguide_at_a_seat_advances_and_a_player_may_not(
    autumn: Path, writer: SingleWriter
):
    writer.admit("sg", "storyguide")
    writer.admit("ana", "player")

    by_player = advance(writer, autumn, Seat("ana"))
    by_storyguide = advance(writer, autumn, Seat("sg"))

    assert by_player == Refused("not permitted", "A player may not make that change.")
    assert isinstance(by_storyguide, Applied)
    with SagaReader.open(autumn) as saga:
        assert [(e.actor, e.date.month) for e in saga.diary()] == [("sg", 12)]


def test_a_move_is_refused_once_anything_in_the_saga_changed(
    autumn: Path, writer: SingleWriter
):
    seen, later = WholeSaga(0), SagaDate(year=1220, month=9, day=9)
    writer.submit(
        Create(
            actor=Desk(),
            record=Covenant(id="", name="Durenmar"),
            words="Durenmar was founded.",
        )
    ).result(10)

    for asked in (
        AdvanceSeason(actor=Desk(), read=seen),
        Advance(actor=Desk(), read=seen, target=later),
        SetDate(actor=Desk(), read=seen, target=later),
    ):
        result = writer.submit(asked).result(10)
        assert result == Refused("stale", "The saga has changed since it was read.")
    with SagaReader.open(autumn) as saga:
        assert saga.info().date == SagaDate(year=1220, month=9, day=1)
        assert saga.change_counter == 1


class Counted:
    """Seeded dice that count every die thrown."""

    entered = False

    def __init__(self, seed: int) -> None:
        self._dice = SeededDice(seed)
        self.thrown = 0

    def asking(self, need: object) -> None:
        pass

    def face(self, sides: int) -> int:
        self.thrown += 1
        return self._dice.face(sides)


def throw_for_each_character(working: Working) -> SeasonWork:
    faces: list[str] = []
    for stored in working.saga.find(Character):
        face = working.dice.face(10)
        working.put(replace(stored.record, concept=f"threw {face}"))
        faces.append(f"{stored.record.name} {face}")
    line = DiaryLine("Thrown: " + ", ".join(faces) + ".", "season")
    return SeasonWork(line, frozenset())


def played_season(folder: Path, seed: int) -> tuple[list[str], list[str], int]:
    folder.mkdir()
    path = new_saga(folder)
    dice = Counted(seed)
    with SagaStore.open(path) as saga, saga.write() as tx:
        for number, name in enumerate(("Bonisagus", "Tytalus", "Guernicus"), 1):
            tx.put(Character(id=f"ch-{number}", name=name))
        tx.write_diary("", "Joined.")
    with writer_on(path, dice=dice) as writer:
        for _ in range(2):
            with SagaReader.open(path) as saga:
                counter = saga.change_counter
            result = writer.submit(
                AdvanceSeason(
                    actor=Desk(),
                    read=WholeSaga(counter),
                    steps=(throw_for_each_character,),
                )
            ).result(10)
            assert isinstance(result, Applied)
    with SagaReader.open(path) as saga:
        return (
            [entry.words for entry in saga.diary()],
            [stored.record.concept for stored in saga.find(Character)],
            dice.thrown,
        )


def test_a_seeded_season_replays_the_same_rolls(tmp_path: Path):
    first = played_season(tmp_path / "first", 1220)
    words, concepts, thrown = first

    assert played_season(tmp_path / "again", 1220) == first
    assert played_season(tmp_path / "other", 1221) != first
    assert thrown == 6
    assert words[1].startswith("Thrown: Bonisagus ")
    assert words[2] == "The saga moved on to Summer 1220."
    assert all(concept.startswith("threw ") for concept in concepts)
