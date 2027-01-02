"""Undo Advance, where the season snapshot or the saga itself is damaged: the
host's own app says what is wrong, and a Remote seat is named no record."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    assert_refused_unchanged,
    damage_saga,
    damaged_saga_snapshot,
    new_saga,
    writer_on,
)

from armarius.commands import (
    LEFT_TO_HOST,
    AdvanceSeason,
    Applied,
    Desk,
    Put,
    RecordsRead,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.records import Covenant
from armarius.store import SagaReader, SagaStore, snapshot

SG1 = Seat("sg1")


def _advanced(writer: SingleWriter, path: Path) -> None:
    """The season moved on by the seat of a storyguide, who may then undo it."""
    writer.admit("sg1", "storyguide")
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    moved = writer.submit(AdvanceSeason(actor=SG1, read=read)).result(10)
    assert isinstance(moved, Applied)


def _records_damaged(document: dict[str, Any]) -> None:
    document["records"]["covenant"][1]["name"] = 7


def _record_twice(document: dict[str, Any]) -> None:
    document["records"]["covenant"].append(document["records"]["covenant"][1])


def _value_of_no_record(document: dict[str, Any]) -> None:
    document["records"]["covenant"].pop(1)


def _picture_twice(document: dict[str, Any]) -> None:
    document["pictures"] = [{"kind": "portraits", "name": "cov-2"}] * 2


def _newer(document: dict[str, Any]) -> None:
    document["format_version"] = 99


@pytest.mark.parametrize(
    ("damage", "told_host"),
    [
        (None, "There is no move of the date to undo."),
        ("{not json", "damaged"),
        (_newer, "99"),
        (_records_damaged, "covenant 'cov-2'"),
        (_record_twice, "'cov-2' twice"),
        (_value_of_no_record, "'cov-2' isn't in the snapshot"),
        (_picture_twice, "'cov-2' twice"),
    ],
)
def test_a_seat_hears_the_same_of_any_damaged_snapshot_and_the_host_what_is_wrong(
    tmp_path: Path,
    damage: str | Callable[[dict[str, Any]], None] | None,
    told_host: str,
):
    path = new_saga(
        tmp_path,
        Covenant(id="cov-1", name="Durenmar"),
        Covenant(id="cov-2", name="Hidden", storyguide_id="sg2", known=False),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.keep_overflow("cov-2", "ArM5", "legacy.note", "kept")
    with writer_on(path) as writer:
        _advanced(writer, path)
        kept = snapshot.snapshot_path(path)
        if damage is None:
            kept.unlink()
        elif isinstance(damage, str):
            kept.write_text(damage, "utf-8")
        else:
            document = json.loads(kept.read_text("utf-8"))
            damage(document)
            kept.write_text(json.dumps(document), "utf-8")

        by_seat = assert_refused_unchanged(
            writer, path, UndoAdvance(actor=SG1), reason=LEFT_TO_HOST
        )
        assert by_seat.words == (
            "The season snapshot can't be restored, so this undo is left to the "
            "host. Nothing was changed, and the saga itself is unaffected."
        )
        by_host = UndoAdvance(actor=Desk())
        assert_refused_unchanged(
            writer, path, by_host, reason="invalid", match=told_host
        )


def test_undo_refused_for_snapshot_from_another_saga(tmp_path: Path):
    paths: list[Path] = []
    for name in ("first", "second"):
        (tmp_path / name).mkdir()
        paths.append(new_saga(tmp_path / name))
    first, second = paths
    with writer_on(first) as first_writer, writer_on(second) as second_writer:
        _advanced(first_writer, first)
        _advanced(second_writer, second)
        others = snapshot.snapshot_path(first).read_bytes()
        snapshot.snapshot_path(second).write_bytes(others)
        undo = UndoAdvance(actor=Desk())
        assert_refused_unchanged(second_writer, second, undo, reason="invalid")


@pytest.mark.parametrize(
    "damage",
    [
        """UPDATE covenant SET body = '{"name": 7}'""",
        "UPDATE diary SET records = 'cov-1'",
        "INSERT INTO player VALUES ('sg9', 'Nine', 'wizard', NULL, NULL)",
    ],
)
def test_a_seats_undo_never_names_what_was_damaged_since_the_move(
    tmp_path: Path, damage: str
):
    path = new_saga(tmp_path, Covenant(id="cov-1", name="Durenmar"))
    with writer_on(path) as writer:
        _advanced(writer, path)
        edit = Put(
            actor=SG1,
            read=RecordsRead({"cov-1": 1}),
            record=Covenant(id="cov-1", name="Renamed"),
            words="Edited.",
        )
        assert isinstance(writer.submit(edit).result(10), Applied)
        damage_saga(path, damage)

        by_seat = assert_refused_unchanged(
            writer,
            path,
            UndoAdvance(actor=SG1),
            reason="invalid",
            snapshot=damaged_saga_snapshot,
        )
        assert by_seat.words == (
            "Nothing was changed or lost. Something in the saga is damaged, and only "
            "the host can see what."
        )
