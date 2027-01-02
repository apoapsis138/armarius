"""The game state a whole-saga export and a season snapshot both hold."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, watching, writer_on

from armarius.commands import AdvanceSeason, Applied, Desk, WholeSaga
from armarius.records import (
    Activity,
    Book,
    CalendarEntry,
    Character,
    Covenant,
    Place,
    PlanSubject,
    Recurrence,
    SagaDate,
    SagaInfo,
    SagaSource,
    SeasonPlan,
    Secret,
    SourceEntry,
    TeachingRequest,
)
from armarius.store import KINDS, InvalidRecord, SagaReader, SagaStore, snapshot
from armarius.store.game_state import capture_state
from armarius.store.transfer import export_saga, import_saga

HUNT = PlanSubject(ability_id="ab_hunt")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    """A saga with something in each part of its game state."""
    path = new_saga(
        tmp_path,
        Place(id="place-1", name="Durenmar"),
        Covenant(id="cov-1", name="Durenmar", place_id="place-1"),
        Character(id="ch-1", name="Bonisagus", covenant_id="cov-1"),
        CalendarEntry(
            id="fair",
            name="Fair",
            recurrence=Recurrence(recurs="yearly", month=9, day=29),
            day_kind="neither",
        ),
        Book(
            id="book-1",
            title="On Fire",
            kind="summa",
            subject=PlanSubject(art="ignem"),
            quality=10,
            level=5,
            language="Latin",
            author="Bonisagus",
            author_id="ch-1",
            covenant_id="cov-1",
        ),
        replace(watching("ch-1"), place_id="place-1", book_id="book-1"),
        SeasonPlan(
            id="roof",
            character_id="ch-1",
            year=1221,
            season="Winter",
            activity=Activity(name="other", subjects=(HUNT,), what="mending the roof"),
        ),
        Character(id="ch-2", name="Trianoma"),
        TeachingRequest(
            id="request-2",
            student_id="ch-1",
            teacher_id=None,
            year=1221,
            season="Summer",
            activity=Activity(name="trained", subjects=(HUNT,)),
        ),
        TeachingRequest(
            id="request-1",
            student_id="ch-1",
            teacher_id="ch-2",
            year=1221,
            season="Spring",
            activity=Activity(name="taught", subjects=(PlanSubject(art="ignem"),)),
        ),
    )
    with SagaStore.open(path) as store, store.write() as tx:
        tx.keep_picture("maps", PNG)
        tx.keep_overflow("ch-1", "Houses of Hermes: Societates", "lineage", ["a"])
        entry = SourceEntry(id="usk:fen", entry='{"id": "usk:fen"}', delivered=None)
        tx.keep_source(
            SagaSource(
                id="source-1",
                prefix="usk",
                title="Usk Rules",
                abbreviation="UR",
                in_play=False,
                entries=(entry,),
            )
        )
    return path


def _both(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """An export of the saga, and the snapshot that moving its date leaves."""
    with SagaReader.open(path) as saga:
        export = json.loads(export_saga(saga))
        read = WholeSaga(saga.change_counter)
    with writer_on(path) as writer:
        moved = writer.submit(AdvanceSeason(actor=Desk(), read=read)).result(10)
    assert isinstance(moved, Applied)
    kept = snapshot.snapshot_path(path).read_text("utf-8")
    return export, json.loads(kept)


def test_an_export_and_a_season_snapshot_hold_the_same_game_state(path: Path):
    with SagaReader.open(path) as saga:
        state = capture_state(saga).model_dump(mode="json")
    assert all(state.values()) and all(state["records"].values())

    export, undo = _both(path)

    assert {name: undo[name] for name in state} == state
    with import_saga(json.dumps(export), path.with_name("Copy.armarius")) as copy:
        assert (
            capture_state(copy).model_dump(mode="json")["records"] == state["records"]
        )
    for picture in export["pictures"]:
        assert picture.pop("data")
    assert {name: export[name] for name in state} == state


def _old_state(version: int) -> dict[str, Any]:
    """One game state, written out as each older format version had it."""
    spring = {"year": 1220, "month": 3, "day": 1, "night": False}
    info: dict[str, Any] = {"name": "Durenmar", "date": spring}
    secret: dict[str, Any] = {"id": "s-1", "title": "A", "text": "B"}
    secret["revealed"] = spring
    character: dict[str, Any] = {"id": "ch-1", "name": "Bonisagus"}
    character["virtues_and_flaws"] = [{"id": "vf_tough"}, {"id": "vf_tough"}]
    covenant: dict[str, Any] = {"id": "cov-1", "name": "Durenmar"}
    fair: dict[str, Any] = {"id": "fair", "name": "Fair", "day_kind": "neither"}
    if version >= 5:
        fair["recurrence"] = {"recurs": "yearly", "month": 9, "day": 29}
    else:
        fair |= {"repeat": "yearly", "month": 9, "day": 29, "year": None}
    records: dict[str, Any] = {
        "character": [character],
        "covenant": [covenant],
        "calendar_entry": [fair],
    }
    if version >= 4:
        covenant["place_id"] = "place-1"
        records["place"] = [{"id": "place-1", "name": "Durenmar"}]
    if version <= 2:
        character |= {"armor_protection": 9, "encumbrance": 3}
    if version == 1:
        info = {"name": "Durenmar", "year": 1220, "season": "Spring"}
        del secret["revealed"]
        secret |= {"revealed_year": 1220, "revealed_season": "Spring"}
    character["secrets"] = [secret]
    return {"info": info, "records": records, "overflow": [], "pictures": []}


def _from_export(state: dict[str, Any], version: int, folder: Path) -> list[Any]:
    """What an import makes of this game state: the saga's info and records."""
    whole = {"format": "armarius-saga", "format_version": version, **state}
    with import_saga(json.dumps(whole), folder / "Copy.armarius") as saga:
        found = [each.record for kind in KINDS for each in saga.find(kind.record)]
        return [saga.info(), *found]


def _from_snapshot(state: dict[str, Any], version: int, folder: Path) -> list[Any]:
    """What an Undo would put back of this game state, in the same order."""
    summer = {"year": 1220, "month": 6, "day": 1, "night": False}
    by_season = {"advanced_to_year": 1220, "advanced_to_season": "Summer"}
    whole = {
        "format": "armarius-season-undo",
        "format_version": version,
        "saga_id": "saga-1",
        "captured_at_change_counter": 1,
        "advance_change_counter": 2,
        **(by_season if version == 1 else {"advanced_to": summer}),
        **state,
    }
    path = folder / "Durenmar.armarius"
    snapshot.snapshot_path(path).write_text(json.dumps(whole), "utf-8")
    loaded = snapshot.load_snapshot(path)
    return [loaded.state.info, *loaded.state.records]


Read = Callable[[dict[str, Any], int, Path], list[Any]]


@pytest.mark.parametrize("version", range(1, 10))
@pytest.mark.parametrize("read", [_from_export, _from_snapshot])
def test_either_file_brings_each_older_version_up_to_date(
    tmp_path: Path, version: int, read: Read
):
    spring = SagaDate(year=1220, month=3, day=1)

    info, *records = read(_old_state(version), version, tmp_path)

    assert info == SagaInfo(name="Durenmar", date=spring)
    held: dict[type, Any] = {type(each): each for each in records}
    assert len(held) == len(records) == 4
    character, place = held[Character], held[Place]
    secret = Secret(id="s-1", title="A", text="B", revealed=spring)
    assert character.secrets == (secret,)
    copies = {each.copy_id for each in character.virtues_and_flaws}
    assert len(copies) == 2 and "" not in copies
    assert held[Covenant].place_id == place.id
    assert place.name == "Durenmar" and place.auras == ()
    fair = Recurrence(recurs="yearly", month=9, day=29)
    assert held[CalendarEntry].recurrence == fair


def _record_twice(state: dict[str, Any]) -> None:
    """A Character and a Covenant with one id: no two records share an id,
    whatever their kinds."""
    state["records"]["covenant"][0]["id"] = "ch-1"


def _unplaced_twice(state: dict[str, Any]) -> None:
    left = {"record_id": "ch-1", "book": "Houses", "path": "lineage", "value": 1}
    state["overflow"] = [left, {**left, "value": 2}]


def _picture_twice(state: dict[str, Any]) -> None:
    state["pictures"] = [{"kind": "maps", "name": "one"}] * 2


def _source_twice(state: dict[str, Any]) -> None:
    source = {"id": "source-1", "prefix": "usk", "title": "Usk", "abbreviation": "U"}
    state["sources"] = [{**source, "in_play": False, "entries": []}] * 2


def _unknown_kind(state: dict[str, Any]) -> None:
    state["records"]["dragon"] = []


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (_record_twice, "holds record 'ch-1' twice"),
        (_unplaced_twice, "holds unplaced value 'ch-1' 'Houses' 'lineage' twice"),
        (_picture_twice, "holds picture 'maps' 'one' twice"),
        (_source_twice, "holds two sources called 'source-1'"),
        (_unknown_kind, "holds records of unknown kinds: dragon"),
    ],
)
def test_either_file_is_refused_for_the_same_damage(
    tmp_path: Path, change: Callable[[dict[str, Any]], None], why: str
):
    state = _old_state(4)
    change(state)
    listed = [{**each, "data": None} for each in state["pictures"]]

    with pytest.raises(InvalidRecord, match=f"^The season snapshot {why}"):
        _from_snapshot(state, 4, tmp_path)
    empty = tmp_path / "import"
    empty.mkdir()
    with pytest.raises(InvalidRecord, match=f"^(That export|The import) {why}"):
        _from_export({**state, "pictures": listed}, 4, empty)
    assert list(empty.iterdir()) == []
