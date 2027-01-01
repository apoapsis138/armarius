"""A CSV file of events, as `Import Events` and `Suggest Events` read it."""

from __future__ import annotations

import contextlib
from pathlib import Path

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on

from armarius.catalog import (
    MOST_EVENT_BYTES,
    MOST_EVENT_ROWS,
    SUGGESTED_EVENTS,
    EventsRefused,
    ReadEvent,
    read_events,
)
from armarius.commands import AddEventsSource, Applied, Desk, Seat
from armarius.records import Recurrence
from armarius.store import SagaReader

HEADER = (
    "name,day_kind,recurs,year,month,day,weekday,which,easter_offset,"
    "first_year,last_year"
)
GOOD = "Fair,neither,yearly,,6,24,,,,,"
#: Text of the file that no refusal may repeat.
SECRET = "Zanzibar"


def written(folder: Path, *rows: str) -> Path:
    path = folder / "events.csv"
    path.write_text("\n".join((HEADER, *rows)), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("row", "column"),
    [
        (",neither,yearly,,6,24,,,,,", "name"),
        (f"{SECRET * 20},neither,yearly,,6,24,,,,,", "name"),
        (f"{{{SECRET}}},neither,yearly,,6,24,,,,,", "name"),
        (f"{SECRET},,yearly,,6,24,,,,,", "day_kind"),
        (f"{SECRET},{SECRET},yearly,,6,24,,,,,", "day_kind"),
        (f"{SECRET},neither,{SECRET},,6,24,,,,,", "recurs"),
        (f"{SECRET},neither,yearly,,6,,,,,,", "day"),
        (f"{SECRET},neither,yearly,,2,30,,,,,", "day"),
        (f"{SECRET},neither,yearly,,{SECRET},24,,,,,", "month"),
        (f"{SECRET},neither,yearly,,6,24,,,3,,", "easter_offset"),
        (f"{SECRET},neither,yearly_weekday,,6,,,1,,,", "weekday"),
        (f"{SECRET},neither,monthly_weekday,,,,monday,5,,,", "which"),
        (f"{SECRET},neither,easter,,,,,,251,,", "easter_offset"),
        (f"{SECRET},neither,once,1220,6,24,,,,1220,", "first_year"),
        (f"{SECRET},neither,yearly,,6,24,,,,1230,1220", "last_year"),
        (f"{SECRET},neither,yearly,,6,24,,,,{SECRET},", "first_year"),
        (f"{SECRET},neither,weekday_from,,12,28,monday,,,1221,1221", "last_year"),
        (f"{SECRET},neither,yearly,,6,24,,,,,,{SECRET}", ""),
        (f'"{SECRET},neither,yearly,,6,24,,,,,', ""),
    ],
)
def test_a_bad_row_refuses_the_whole_file_at_its_row_and_column(
    tmp_path: Path, row: str, column: str
) -> None:
    with pytest.raises(EventsRefused) as refused:
        read_events(written(tmp_path, GOOD, "", row))

    problem = refused.value.problem
    assert (problem.row, problem.column) == (4, column)
    assert SECRET not in repr(problem)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        HEADER.encode(),
        b"name,recurs\nFair,yearly",
        b"name,name,day_kind,recurs\n",
        (HEADER + "\n\xe9").encode("latin-1"),
        (HEADER + "\n" + GOOD).encode() + b" " * MOST_EVENT_BYTES,
        "\n".join([HEADER, *[GOOD] * (MOST_EVENT_ROWS + 1)]).encode(),
    ],
)
def test_a_file_that_is_no_list_of_events_or_too_large_is_refused(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "events.csv"
    path.write_bytes(content)

    with pytest.raises(EventsRefused):
        read_events(path)


def test_only_an_ordinary_file_is_opened(tmp_path: Path) -> None:
    real = written(tmp_path, GOOD)
    link = tmp_path / "link.csv"
    others = [tmp_path, tmp_path / "gone.csv"]
    with contextlib.suppress(OSError):  # Windows may not let a test make links
        link.symlink_to(real)
        others.append(link)

    for path in others:
        with pytest.raises(EventsRefused) as refused:
            read_events(path)
        assert str(tmp_path) not in repr(refused.value.problem)


def test_blank_lines_may_come_before_the_column_names(tmp_path: Path) -> None:
    path = tmp_path / "events.csv"
    path.write_text(f"\n,,\n{HEADER}\n{GOOD}", encoding="utf-8")

    assert [each.name for each in read_events(path)] == ["Fair"]
    path.write_text("\nname,recurs\nFair,yearly", encoding="utf-8")
    with pytest.raises(EventsRefused) as refused:
        read_events(path)
    assert refused.value.problem.row == 2
    assert "first row that isn't blank" in repr(refused.value.problem)


def test_a_spreadsheets_file_is_read_with_every_way_of_recurring(
    tmp_path: Path,
) -> None:
    path = tmp_path / "events.csv"
    rows = (
        f"{HEADER},source",
        '"Fair, at the ford",neither,once,1221,6,10,,,,,,a page',
        "",
        "Michaelmas,holy_day,yearly,,9,29,,,,,",
        "Good Friday,holy_day,easter,,,,,,-2,,",
        "Autumn fair,neither,yearly_weekday,,10,,friday,last,,1221,1240",
        "Market,neither,monthly_weekday,,,,monday,1,,,",
        "Bell,evil_day,weekday_from,,6,13,saturday,,,1220,",
        ",,,,,,,,,,",
    )
    path.write_text("\r\n".join(rows), encoding="utf-8-sig", newline="")

    events = read_events(path)

    assert [each.name for each in events][:2] == ["Fair, at the ford", "Michaelmas"]
    assert [each.recurrence.recurs for each in events] == [
        "once",
        "yearly",
        "easter",
        "yearly_weekday",
        "monthly_weekday",
        "weekday_from",
    ]
    assert (events[3].recurrence.which, events[3].recurrence.last_year) == (
        "last",
        1240,
    )


def test_the_suggested_list_passes_its_own_import() -> None:
    events = read_events(SUGGESTED_EVENTS)

    kinds = [each.day_kind for each in events]
    assert (len(events), kinds.count("evil_day")) == (75, 24)
    assert sum(each.name == "Egyptian Day" for each in events) == 24


def test_the_writer_adds_a_list_once_and_only_for_a_storyguide(tmp_path: Path) -> None:
    yearly = Recurrence(recurs="yearly", month=6, day=24)
    fair = ReadEvent(name="Fair", day_kind="neither", recurrence=yearly)
    path = new_saga(tmp_path)

    def add(actor: Desk | Seat) -> AddEventsSource:
        return AddEventsSource(
            actor=actor, abbreviation="Ev", title="Ours", events=(fair, fair)
        )

    with writer_on(path) as writer:
        writer.admit("ana", "player")
        assert_refused_unchanged(writer, path, add(Seat("ana")))
        assert isinstance(writer.submit(add(Desk())).result(5), Applied)
        assert_refused_unchanged(writer, path, add(Desk()))
        with SagaReader.open(path) as saga:
            [source] = saga.saga_sources()

    assert [each.id for each in source.entries] == ["ours:fair", "ours:fair_2"]
