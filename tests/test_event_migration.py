"""What an older Armarius kept of the events on a calendar, brought up to date
in a saga's tables, a whole-saga export and a season snapshot."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from catalog_kit import HEAD
from conftest import (
    drop_books,
    new_saga,
    without_diary_kinds,
    without_parens,
    write_content_pack,
    writer_on,
)
from sources_kit import answer, bring_in

from armarius.catalog import read_pack, source_entries
from armarius.commands import (
    AdvanceSeason,
    Applied,
    Desk,
    ReplaceSource,
    SourceSnapshot,
    UndoAdvance,
    WholeSaga,
)
from armarius.records import (
    Aura,
    CalendarEntry,
    DayRating,
    Place,
    Recurrence,
    SagaSource,
)
from armarius.store import (
    DamagedSaga,
    InvalidRecord,
    SagaReader,
    SagaStore,
    snapshot,
)
from armarius.store.recurring_events import event_text
from armarius.store.transfer import export_saga, import_saga

YEARLY = CalendarEntry(
    id="yearly",
    name="Michaelmas",
    recurrence=Recurrence(recurs="yearly", month=9, day=29),
    day_kind="holy_day",
    known=True,
)
ONCE = CalendarEntry(
    id="once",
    name="Tribunal",
    recurrence=Recurrence(recurs="once", year=1228, month=2, day=29),
    day_kind="neither",
    storyguide_id="sg",
)
MOUND = Place(
    id="mound",
    name="Mound",
    auras=(
        Aura(
            realm="faerie",
            rating=3,
            day_ratings=(
                DayRating(rating=5, event="practice:fair"),
                DayRating(rating=6, entry_id="yearly"),
                DayRating(rating=7, day_kind="night"),
            ),
        ),
    ),
)
#: The fields an older Armarius kept, by the id of what has them now.
OLD_ENTRIES: dict[str, dict[str, Any]] = {
    "yearly": {"month": 9, "day": 29, "year": None, "repeat": "yearly"},
    "once": {"month": 2, "day": 29, "year": 1228, "repeat": "once"},
}
FAIR: dict[str, Any] = {
    **HEAD,
    "id": "practice:fair",
    "kind": "event",
    "name": "Fête",
    "recurs": "yearly",
    "month": 6,
    "day": 24,
    "day_kind": "neither",
}
PROCESSION: dict[str, Any] = {
    **HEAD,
    "id": "practice:procession",
    "kind": "event",
    "recurs": "easter",
    "easter_offset": 0,
    "day_kind": "holy_day",
}


#: More levels than Python has the stack to read on any system.
TOO_DEEP = "[" * 1_000_000 + "]" * 1_000_000


def _aged_entry(fields: dict[str, Any], entry_id: str) -> None:
    del fields["recurrence"]
    fields.update(OLD_ENTRIES[entry_id])


def _aged_place(fields: dict[str, Any]) -> None:
    for aura in fields["auras"]:
        for rating in aura["day_ratings"]:
            rating["named_day"] = rating.pop("event")


def _aged_text(text: str | None) -> str | None:
    if text is None:
        return None
    entry = json.loads(text)
    del entry["recurs"]
    return json.dumps({**entry, "kind": "named_day"}, ensure_ascii=False)


def _aged(document: dict[str, Any]) -> dict[str, Any]:
    """An export or a season snapshot as version 4 had it."""
    for entry in document["records"]["calendar_entry"]:
        _aged_entry(entry, entry["id"])
    for place in document["records"]["place"]:
        _aged_place(place)
    for source in document["sources"]:
        for entry in source["entries"]:
            for copy in ("entry", "delivered"):
                entry[copy] = _aged_text(entry[copy])
    return {**document, "format_version": 4}


def _age(path: Path) -> None:
    """Take a saga's file back to what version 27 kept."""
    raw = sqlite3.connect(path)
    for table, change in (("calendar_entry", _aged_entry), ("place", None)):
        for record_id, body in raw.execute(f"SELECT id, body FROM {table}").fetchall():
            fields = json.loads(body)
            if change is None:
                _aged_place(fields)
            else:
                change(fields, record_id)
            raw.execute(
                f"UPDATE {table} SET body = ? WHERE id = ?",
                (json.dumps(fields), record_id),
            )
    for row, entry, delivered in raw.execute(
        "SELECT id, entry, delivered FROM source_entry"
    ).fetchall():
        raw.execute(
            "UPDATE source_entry SET entry = ?, delivered = ? WHERE id = ?",
            (_aged_text(entry), _aged_text(delivered), row),
        )
    without_diary_kinds(raw)
    drop_books(raw)
    raw.execute("DROP TABLE season_plan")
    without_parens(raw)
    raw.execute("PRAGMA user_version = 27")
    raw.commit()
    raw.close()


def _pack(folder: Path) -> Path:
    write_content_pack(folder, {"days.json": [FAIR, PROCESSION]}, name="practice")
    return folder


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    """A saga with each of the shapes, its source's fair no longer the pack's."""
    path = new_saga(tmp_path, YEARLY, ONCE, MOUND)
    with writer_on(path) as writer:
        bring_in(writer, _pack(tmp_path / "practice"))
    raw = sqlite3.connect(path)
    raw.execute(
        "UPDATE source_entry SET delivered = NULL WHERE entry_id = 'practice:fair'"
    )
    raw.commit()
    raw.close()
    return path


def _kept(path: Path) -> tuple[dict[str, object], SagaSource]:
    with SagaReader.open(path) as saga:
        records: dict[str, object] = {
            each.record.id: each.record
            for kind in (CalendarEntry, Place)
            for each in saga.find(kind)
        }
        (source,) = saga.saga_sources()
    return records, source


def _said(source: SagaSource) -> list[tuple[dict[str, Any], dict[str, Any] | None]]:
    return [
        (json.loads(each.entry), json.loads(each.delivered or "null"))
        for each in source.entries
    ]


def test_an_older_sagas_entries_ratings_and_sources_are_all_brought_up_to_date(
    path: Path, tmp_path: Path
):
    """The pack brought in again then has nothing to ask about."""
    _age(path)
    with SagaStore.open(path) as saga:
        versions = {each.version for each in saga.find(CalendarEntry)}
    records, source = _kept(path)
    assert records == {"yearly": YEARLY, "once": ONCE, "mound": MOUND}
    assert versions == {1}
    assert _said(source) == [(FAIR, None), (PROCESSION, PROCESSION)]
    assert "Fête" in source.entries[0].entry
    with writer_on(path) as writer:
        again = ReplaceSource(
            actor=Desk(),
            source_id=source.id,
            instead_of=SourceSnapshot.of(source),
            entries=source_entries(read_pack(tmp_path / "practice")),
        )
        assert isinstance(answer(writer, again), Applied)
    _, now = _kept(path)
    assert _said(now) == [(FAIR, FAIR), (PROCESSION, PROCESSION)]


def test_an_older_export_is_brought_up_to_date(path: Path, tmp_path: Path):
    with SagaReader.open(path) as saga:
        document = json.loads(export_saga(saga))
    text = json.dumps(_aged(document))
    copy = tmp_path / "copy.armarius"
    import_saga(text, copy).close()
    records, source = _kept(copy)
    assert records == {"yearly": YEARLY, "once": ONCE, "mound": MOUND}
    assert _said(source) == [(FAIR, None), (PROCESSION, PROCESSION)]


def test_undo_brings_an_older_season_snapshot_up_to_date(path: Path):
    before, source = _kept(path)
    with writer_on(path) as writer:
        with SagaReader.open(path) as saga:
            read = WholeSaga(saga.change_counter)
        moved = writer.submit(AdvanceSeason(actor=Desk(), read=read)).result(10)
        assert isinstance(moved, Applied)
        kept = snapshot.snapshot_path(path)
        document = json.loads(kept.read_text("utf-8"))
        kept.write_text(json.dumps(_aged(document)), "utf-8")
        undone = writer.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(undone, Applied)
    records, now = _kept(path)
    assert records == before
    assert _said(now) == _said(source)


@pytest.mark.parametrize(
    "damage",
    [
        {"day": 31},
        {"year": 1220},
        {"month": None},
        {"repeat": "daily"},
        {"repeat": ["yearly"]},
        {"recurrence": {"recurs": "yearly", "month": 9, "day": 29}},
    ],
)
def test_a_damaged_older_entry_is_left_as_it_was_and_refused(
    path: Path, damage: dict[str, Any]
):
    _age(path)
    kept = "SELECT body FROM calendar_entry WHERE id = 'yearly'"
    raw = sqlite3.connect(path)
    damaged = json.dumps({**json.loads(raw.execute(kept).fetchone()[0]), **damage})
    raw.execute("UPDATE calendar_entry SET body = ? WHERE id = 'yearly'", (damaged,))
    raw.commit()
    raw.close()
    with SagaStore.open(path) as saga:
        with pytest.raises(DamagedSaga):
            saga.get(CalendarEntry, "yearly")
        assert saga.get(CalendarEntry, "once").record == ONCE
    raw = sqlite3.connect(path)
    assert raw.execute(kept).fetchone() == (damaged,)
    raw.close()


@pytest.mark.parametrize(
    "text",
    [
        "[1]",
        '{"kind": "named_day", "month": 2, "day": 30}',
        '{"kind": "named_day", "recurs": "yearly", "month": 6, "day": 24}',
        '{"kind":"spell",  "month": 6, "day": 24}',
        '{"kind": "named_day", "month": ' + "9" * 5000 + "}",
        '{"kind": "named_day", "month": 6, "day": 24, "first_year": 1220}',
        '{"kind": "named_day", "month": 6, "day": 24, "weekday": null}',
        '{"kind": "named_day", "month": 6, "day": 24, "recurrence": {}}',
        TOO_DEEP,
    ],
    ids=range(9),
)
def test_a_source_entry_that_is_no_older_event_is_left_as_it_was(text: str):
    assert event_text(text) == text


def test_a_source_entry_python_reads_but_cant_write_is_left_as_it_was(
    monkeypatch: pytest.MonkeyPatch,
):
    """How deep each goes depends on the system's stack."""

    def too_deep(*_: object, **__: object) -> str:
        raise RecursionError

    text = '{"kind": "named_day", "month": 6, "day": 24}'
    assert event_text(text) != text
    monkeypatch.setattr(json, "dumps", too_deep)
    assert event_text(text) == text


@pytest.mark.parametrize("table", ["calendar_entry", "place"])
def test_a_saga_with_a_row_too_deep_to_read_is_refused_as_damaged(
    path: Path, table: str
):
    _age(path)
    raw = sqlite3.connect(path)
    # As a damaged file could hold it.
    raw.execute("PRAGMA ignore_check_constraints = ON")
    raw.execute(f"UPDATE {table} SET body = ?", (TOO_DEEP,))
    raw.commit()
    raw.close()
    with pytest.raises(InvalidRecord, match="The saga is damaged"):
        SagaStore.open(path)
    raw = sqlite3.connect(path)
    assert raw.execute("PRAGMA user_version").fetchone() == (27,)
    raw.close()
