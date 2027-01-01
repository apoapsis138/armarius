"""Named days as a Content pack brings them into a saga."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from catalog_kit import HEAD
from conftest import assert_refused_unchanged, write_content_pack, writer_on
from sources_kit import bring_in

from armarius.calendarium import kinds_of_day, next_after
from armarius.catalog import (
    Catalog,
    CatalogError,
    NamedDay,
    load_definitive_edition,
    load_pack,
)
from armarius.commands import AddSource, Desk, SingleWriter
from armarius.port import saga_content_view
from armarius.records import SagaDate, SourceEntry
from armarius.seats import DESKTOP
from armarius.store import SagaReader

FIXED: dict[str, Any] = {
    **HEAD,
    "id": "practice:fair",
    "kind": "named_day",
    "month": 6,
    "day": 24,
    "day_kind": "neither",
}
MOVING: dict[str, Any] = {
    **HEAD,
    "id": "practice:procession",
    "kind": "named_day",
    "easter_offset": 60,
    "day_kind": "holy_day",
}


def with_days(folder: Path, *entries: dict[str, Any]) -> Catalog:
    """The book's catalog with a Content pack of `entries` on top, less each
    key an entry has None for."""
    said = [{k: v for k, v in each.items() if v is not None} for each in entries]
    write_content_pack(folder / "practice", {"days.json": said}, name="practice")
    return load_pack(folder / "practice", base=load_definitive_edition())


def day(year: int, month: int, day: int, *, night: bool = False) -> SagaDate:
    return SagaDate(year=year, month=month, day=day, night=night)


@pytest.mark.parametrize(
    ("entry", "patch", "where", "words"),
    [
        (FIXED, {"month": 0}, "month", "from 1 to 12"),
        (FIXED, {"month": 13}, "month", "from 1 to 12"),
        (FIXED, {"month": True}, "month", "integer"),
        (FIXED, {"month": "leak"}, "month", "integer"),
        (FIXED, {"day": 0}, "day", "from 1 to 30"),
        (FIXED, {"day": 31}, "day", "from 1 to 30"),
        (FIXED, {"month": 2, "day": 30}, "day", "from 1 to 29"),
        (FIXED, {"month": None}, "month", "go together"),
        (FIXED, {"day": None}, "day", "go together"),
        (FIXED, {"month": None, "day": None}, "", "or easter_offset"),
        (FIXED, {"easter_offset": 0}, "easter_offset", "not both"),
        (MOVING, {"day": 1}, "easter_offset", "not both"),
        (MOVING, {"easter_offset": -81}, "easter_offset", "from -80 to 250"),
        (MOVING, {"easter_offset": 251}, "easter_offset", "from -80 to 250"),
        (MOVING, {"easter_offset": 10**30}, "easter_offset", "from -80 to 250"),
        (MOVING, {"easter_offset": 1.5}, "easter_offset", "integer"),
        (FIXED, {"day_kind": "leak"}, "day_kind", "Input should be 'holy_day'"),
        (FIXED, {"day_kind": None}, "day_kind", "Field required"),
        (FIXED, {"name": " "}, "name", "must not be empty"),
        (FIXED, {"name": "Fair "}, "name", "spaces"),
        (FIXED, {"name": "leak" * 31}, "name", "at most 120 characters"),
        (FIXED, {"name": "Fair of {leak}"}, "name", "no blank"),
        (FIXED, {"year": 1220}, "year", "Unexpected keyword"),
    ],
)
def test_a_pack_with_a_bad_named_day_is_refused_whole_at_the_field_its_author_wrote(
    tmp_path: Path, entry: dict[str, Any], patch: dict[str, Any], where: str, words: str
) -> None:
    before = dict(load_definitive_edition().entries)
    good = {**FIXED, "id": "practice:good"}
    with pytest.raises(CatalogError) as raised:
        with_days(tmp_path, good, {**entry, **patch})
    assert dict(load_definitive_edition().entries) == before
    message = str(raised.value)
    place = ".".join(filter(None, ("entries.1", "named_day", where)))
    assert message.startswith(f"practice/days.json: {place}: ")
    assert words in message
    assert "leak" not in message
    assert str(tmp_path) not in message


def test_a_named_day_without_its_packs_prefix_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CatalogError, match="must use pack prefix 'practice:'"):
        with_days(tmp_path, {**FIXED, "id": "fair"})


def test_the_saga_keeps_nothing_of_a_source_with_a_bad_named_day(
    path: Path, writer: SingleWriter
) -> None:
    bad = {**MOVING, "easter_offset": 251}
    entries = tuple(
        SourceEntry(id=each["id"], entry=json.dumps(each)) for each in (FIXED, bad)
    )
    added = AddSource(
        actor=Desk(),
        prefix="practice",
        abbreviation="PP",
        title="Practice Pack",
        entries=entries,
    )
    assert_refused_unchanged(writer, path, added, match="easter_offset")


def test_armarius_ships_no_named_days() -> None:
    assert load_definitive_edition().named_days == ()


def test_a_named_day_falls_once_in_every_year(tmp_path: Path) -> None:
    """Easter was 29 March in 1220 and 11 April in 1221. The furthest offsets
    stay in the year of the earliest and the latest Easter there can be: 22
    March in 72 and 25 April in 45."""
    catalog = with_days(
        tmp_path,
        FIXED,
        MOVING,
        {**FIXED, "id": "practice:leap", "month": 2, "day": 29},
        {**MOVING, "id": "practice:first", "easter_offset": -80},
        {**MOVING, "id": "practice:last", "easter_offset": 250},
    )
    found = {entry.id.partition(":")[2]: entry for entry in catalog.named_days}
    assert all(isinstance(entry, NamedDay) for entry in found.values())

    def in_year(name: str, year: int) -> SagaDate | None:
        return next_after(found[name].recurrence, day(year, 1, 1))

    assert in_year("fair", 1220) == day(1220, 6, 24)
    assert in_year("procession", 1220) == day(1220, 5, 28)
    assert in_year("procession", 1221) == day(1221, 6, 10)
    assert in_year("leap", 1220) == day(1220, 2, 29)
    assert in_year("leap", 1221) == day(1221, 2, 28)
    for name in ("first", "last"):
        fell = [in_year(name, 1)]
        while fell[-1] is not None:
            fell.append(next_after(found[name].recurrence, fell[-1]))
        assert [date.year for date in fell if date] == list(range(1, 10_000)), name


@pytest.mark.parametrize(
    ("date", "kinds"),
    [
        (day(1220, 3, 27), ""),
        (day(1220, 3, 28), "easter_saturday"),
        (day(1220, 3, 29), "sunday"),
        (day(1220, 4, 4), ""),  # The Saturday after Easter.
        (day(1220, 3, 30, night=True), "night"),
        (day(1220, 5, 28), "holy_day"),
        (day(1221, 5, 28), ""),
        (day(1220, 6, 24), ""),
        (day(1221, 2, 28, night=True), "sunday evil_day night"),
        (day(1220, 2, 28), ""),
    ],
)
def test_a_day_has_every_kind_it_is_and_no_other(
    tmp_path: Path, date: SagaDate, kinds: str
) -> None:
    """Easter Saturday is the day between the Crucifixion and the Resurrection
    (DE p. 415)."""
    leap = {**FIXED, "id": "practice:leap", "month": 2, "day": 29}
    days = with_days(tmp_path, FIXED, MOVING, {**leap, "day_kind": "evil_day"})
    assert kinds_of_day(date, days.named_days) == set(kinds.split())


def test_easter_saturday_can_be_holy_evil_and_night_at_once(tmp_path: Path) -> None:
    """One mark from a pack and one from the saga's own calendar both count."""
    eve = {**MOVING, "easter_offset": -1}
    packed = with_days(tmp_path / "a", eve).named_days
    own = with_days(tmp_path / "b", {**eve, "day_kind": "evil_day"}).named_days
    found = kinds_of_day(day(1220, 3, 28, night=True), packed, own)
    assert found == {"easter_saturday", "holy_day", "evil_day", "night"}


def test_a_source_tells_how_many_named_days_it_holds(
    tmp_path: Path, path: Path
) -> None:
    with_days(tmp_path, FIXED, MOVING)
    with writer_on(path) as writer:
        bring_in(writer, tmp_path / "practice")
        with SagaReader.open(path) as saga:
            view = saga_content_view(saga, DESKTOP, writer.catalog_for(saga))
    assert [source.holds for source in view.sources] == ["2 Named Days"]
