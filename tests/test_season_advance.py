"""Season advance at the Command seam: from the host's desktop or a
storyguide's Remote seat, checked against the whole saga, its dice from the
injected source."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from ars_magica_manager.commands import (
    Actor,
    AdvanceSeason,
    Applied,
    Change,
    ChangeEvent,
    Desk,
    Put,
    RecordsRead,
    Refused,
    Result,
    Seat,
    SingleWriter,
    WholeSaga,
)
from ars_magica_manager.records import Character, Covenant, SagaInfo
from ars_magica_manager.rules.dice import SeededDice
from ars_magica_manager.store import SagaReader, SagaStore


def saga_at(tmp_path: Path, info: SagaInfo) -> Path:
    path = tmp_path / "Durenmar.armarius"
    SagaStore.create(path, info).close()
    return path


@pytest.fixture
def autumn(tmp_path: Path) -> Path:
    return saga_at(tmp_path, SagaInfo(name="Durenmar", year=1220, season="Autumn"))


@pytest.fixture
def writer(autumn: Path) -> Iterator[SingleWriter]:
    single = SingleWriter(autumn, dice=SeededDice(1220))
    yield single
    single.close()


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

    assert first == Applied(ChangeEvent(1, frozenset(), saga=True))
    assert second == Applied(ChangeEvent(2, frozenset(), saga=True))
    with SagaReader.open(autumn) as saga:
        assert (saga.info().season, saga.info().year) == ("Spring", 1221)
        assert [(e.season, e.year, e.words) for e in saga.diary()] == [
            ("Winter", 1220, "The saga moved on to Winter 1220."),
            ("Spring", 1221, "The saga moved on to Spring 1221."),
        ]


def test_a_storyguide_at_a_seat_advances_and_a_player_may_not(
    autumn: Path, writer: SingleWriter
):
    writer.admit("sg", "storyguide")
    writer.admit("ana", "player")

    by_player = advance(writer, autumn, Seat("ana"))
    by_storyguide = advance(writer, autumn, Seat("sg"))

    assert by_player == Refused("not permitted", "A player may not make that change.")
    assert by_storyguide == Applied(ChangeEvent(1, frozenset(), saga=True))
    with SagaReader.open(autumn) as saga:
        assert [(e.actor, e.season) for e in saga.diary()] == [("sg", "Winter")]


def test_an_advance_is_refused_once_anything_in_the_saga_changed(
    autumn: Path, writer: SingleWriter
):
    asked = AdvanceSeason(actor=Desk(), read=WholeSaga(0))
    writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"cov-1": 0}),
            record=Covenant(id="cov-1", name="Durenmar"),
            words="Durenmar was founded.",
        )
    ).result(10)

    result = writer.submit(asked).result(10)

    assert result == Refused("stale", "The saga has changed since it was read.")
    with SagaReader.open(autumn) as saga:
        assert saga.info().season == "Autumn"
        assert saga.change_counter == 1


class Counted:
    """Seeded dice that count every die thrown."""

    def __init__(self, seed: int) -> None:
        self._dice = SeededDice(seed)
        self.thrown = 0

    def face(self, sides: int) -> int:
        self.thrown += 1
        return self._dice.face(sides)


def throw_for_each_character(change: Change) -> str:
    faces: list[str] = []
    for stored in change.saga.find(Character):
        face = change.dice.face(10)
        change.write.put(replace(stored.record, concept=f"threw {face}"))
        faces.append(f"{stored.record.name} {face}")
    return "Thrown: " + ", ".join(faces) + "."


def played_season(folder: Path, seed: int) -> tuple[list[str], list[str], int]:
    folder.mkdir()
    path = saga_at(folder, SagaInfo(name="Durenmar", year=1220, season="Spring"))
    dice = Counted(seed)
    writer = SingleWriter(path, dice=dice)
    try:
        for number, name in enumerate(("Bonisagus", "Tytalus", "Guernicus"), 1):
            record = Character(id=f"ch-{number}", name=name)
            writer.submit(
                Put(
                    actor=Desk(),
                    read=RecordsRead({record.id: 0}),
                    record=record,
                    words="Joined.",
                )
            ).result(10)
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
    finally:
        writer.close()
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
    assert words[3].startswith("Thrown: Bonisagus ")
    assert words[3].endswith(" The saga moved on to Summer 1220.")
    assert all(concept.startswith("threw ") for concept in concepts)
