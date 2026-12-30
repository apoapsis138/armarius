"""Calendar entries: what one may say, who is ever told of it, and what the
saga's file, its copies and Undo Advance keep of it."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga

from armarius.records import (
    MOST_DAY_NAME,
    CalendarEntry,
    SagaDate,
)
from armarius.remote.client import parse_remote_view
from armarius.remote.protocol import serialize_seat_view
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

SG, OTHER_SG = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
ANA = Viewer("ana", "player")

#: Known to `sg` alone, to every storyguide, and to everyone.
CLOSED = CalendarEntry(
    id="closed",
    name="CLOSED-DAY",
    month=6,
    day=24,
    repeat="yearly",
    day_kind="evil_day",
    storyguide_id="sg",
)
SHARED = replace(CLOSED, id="shared", name="SHARED-DAY", storyguide_id="")
OPEN = replace(CLOSED, id="open", name="OPEN-DAY", known=True)
COUNCIL = CalendarEntry(
    id="council",
    name="Tribunal",
    month=2,
    day=29,
    year=1228,
    repeat="once",
    day_kind="neither",
)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, CLOSED, SHARED, OPEN)


@pytest.mark.parametrize(
    ("changed", "why"),
    [
        ({"month": 2, "day": 31}, "days from 1 to 29"),
        ({"month": 13}, "month is from 1 to 12"),
        ({"day": 0}, "days from 1 to 30"),
        ({"day": True}, "must be an integer"),
        ({"year": 1220}, "every year has no year"),
        ({"repeat": "once"}, "comes once needs its year"),
        ({"repeat": "once", "year": 0}, "from 1 to 9999"),
        ({"repeat": "once", "year": 10_000}, "from 1 to 9999"),
        ({"repeat": "once", "year": 1221, "month": 2, "day": 29}, "from 1 to 28"),
        ({"name": " "}, "must not be empty"),
        ({"name": " Midsummer"}, "start or end with spaces"),
        ({"name": "x" * (MOST_DAY_NAME + 1)}, "too long"),
    ],
)
def test_a_day_the_calendar_lacks_or_a_name_too_long_is_no_entry(
    changed: dict[str, Any], why: str
):
    with pytest.raises(ValueError, match=why):
        replace(CLOSED, **changed)


@pytest.mark.parametrize(
    ("entry", "year", "falls"),
    [
        (CLOSED, 1, (6, 24)),
        (replace(CLOSED, month=2, day=29), 1220, (2, 29)),
        (replace(CLOSED, month=2, day=29), 1221, (2, 28)),
        (COUNCIL, 1228, (2, 29)),
        (COUNCIL, 1232, None),
    ],
)
def test_which_day_of_a_year_an_entry_falls_on(
    entry: CalendarEntry, year: int, falls: tuple[int, int] | None
):
    expected = falls and SagaDate(year=year, month=falls[0], day=falls[1])
    assert entry.in_year(year) == expected


@pytest.mark.parametrize(
    ("viewer", "names"),
    [
        (ANA, {"OPEN-DAY"}),
        (OTHER_SG, {"OPEN-DAY", "SHARED-DAY"}),
        (DESKTOP, {"OPEN-DAY", "SHARED-DAY"}),
        (SG, {"OPEN-DAY", "SHARED-DAY", "CLOSED-DAY"}),
    ],
)
def test_a_closed_entry_reaches_only_a_storyguide_who_runs_it(
    path: Path, viewer: Viewer, names: set[str]
):
    with SagaReader.open(path) as saga:
        view = seat_view(saga, viewer)
    joined = parse_remote_view(dict(serialize_seat_view(view)))
    assert {each.name for each in joined.records_of(CalendarEntry)} == names
    for hidden in {"OPEN-DAY", "SHARED-DAY", "CLOSED-DAY"} - names:
        assert hidden not in repr(view)


def test_a_player_isnt_told_who_runs_an_open_entry_or_that_any_is_closed(
    tmp_path: Path, path: Path
):
    (tmp_path / "alone").mkdir()
    alone = new_saga(tmp_path / "alone", OPEN)
    views: list[Any] = []
    for each in (path, alone):
        with SagaReader.open(each) as saga:
            views.append(seat_view(saga, ANA).records)
    assert views[0] == views[1]
    (seen,) = views[0]
    assert {"known", "storyguide_id"}.isdisjoint(seen.fields)


def test_entries_are_exported_and_a_damaged_one_is_not_imported(
    path: Path, tmp_path: Path
):
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            tx.put(COUNCIL)
        kept, text = saga.find(CalendarEntry), export_saga(saga)
    with import_saga(text, tmp_path / "copy.armarius") as copy:
        found = copy.find(CalendarEntry)
    assert [each.record for each in found] == [each.record for each in kept]

    damaged = text.replace('"day": 29', '"day": 31')
    assert damaged != text
    with pytest.raises(ValueError, match="days from 1 to 29"):
        import_saga(damaged, tmp_path / "bad.armarius")
