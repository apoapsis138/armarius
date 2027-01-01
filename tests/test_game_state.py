"""The game state a whole-saga export and a season snapshot both hold."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on

from armarius.commands import AdvanceSeason, Applied, Desk, WholeSaga
from armarius.records import (
    CalendarEntry,
    Character,
    Covenant,
    Place,
    Recurrence,
    SagaSource,
    SourceEntry,
)
from armarius.store import SagaReader, SagaStore, snapshot
from armarius.store.game_state import capture_state
from armarius.store.transfer import export_saga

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
    for picture in export["pictures"]:
        assert picture.pop("data")
    assert {name: export[name] for name in state} == state
