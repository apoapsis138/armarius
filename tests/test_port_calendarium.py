"""The Calendarium at the port: what a month shows each viewer, and the forms
that move the date and change a Calendar entry."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import made_up_pack, new_saga
from rules_kit import wound

from armarius.catalog import Catalog, load_definitive_edition
from armarius.port import DayView, MonthGridView, saga_view
from armarius.records import CalendarEntry, Character, Recurrence, SagaDate, SagaInfo
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

ANA = Viewer("ana", "player")
SG = Viewer("sg", "storyguide")
#: A Wednesday.
NOW = SagaDate(year=1220, month=6, day=10)
INFO = SagaInfo(name="Matrix", date=NOW)
JUNE = 1220 * 12 + 5

COUNCIL = CalendarEntry(
    id="council",
    name="Council at Fengheld",
    recurrence=Recurrence(recurs="once", year=1220, month=6, day=18),
    day_kind="neither",
)
BELL = CalendarEntry(
    id="bell",
    name="The drowned bell tolls",
    recurrence=Recurrence(recurs="once", year=1220, month=6, day=13),
    day_kind="evil_day",
    known=True,
)
MARKET = CalendarEntry(
    id="market",
    name="Market at the ford",
    recurrence=Recurrence(
        recurs="monthly_weekday",
        weekday="thursday",
        which=3,
        first_year=1220,
        last_year=1240,
    ),
    day_kind="neither",
)
GUNNAR = Character(
    id="gunnar",
    name="Gunnar",
    type="grog",
    play_state="In Play",
    wounds=(
        replace(wound("Light"), interval_from=SagaDate(year=1220, month=6, day=8)),
    ),
)


NATIVITY = {
    "id": "nativity",
    "name": "Nativity of Saint John",
    "kind": "event",
    "day_kind": "holy_day",
    "recurs": "yearly",
    "month": 6,
    "day": 24,
}


@pytest.fixture(name="catalog", scope="module")
def catalog_fixture(tmp_path_factory: pytest.TempPathFactory) -> Catalog:
    """With one holy day that two sources both name."""
    again = {**NATIVITY, "id": "nativity-2", "name": "nativity of saint john"}
    folder = tmp_path_factory.mktemp("pack") / "events"
    return made_up_pack(folder, NATIVITY, again, base=load_definitive_edition())


def grid(
    path: Path, catalog: Catalog, viewer: Viewer = DESKTOP, month: int | None = None
) -> MonthGridView:
    with SagaReader.open(path) as reader:
        return saga_view(reader, viewer, catalog, month=month).calendarium


def on(view: MonthGridView, day: int) -> DayView:
    return view.days[day - 1]


def names(view: MonthGridView, day: int) -> list[tuple[str, str]]:
    return [(each.name, each.mark) for each in on(view, day).events]


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, COUNCIL, BELL, MARKET, GUNNAR, info=INFO)


def test_a_month_shows_a_storyguide_every_day_and_what_lies_on_the_way(
    path: Path, catalog: Catalog
) -> None:
    view = grid(path, catalog)
    assert (view.title, view.month, view.blanks) == ("June 1220", JUNE, 1)
    assert (view.season, view.year) == ("Summer", 1220)
    assert len(view.days) == 30
    assert [d.number for d in view.days if d.is_today] == [10]
    assert [d.number for d in view.days if d.is_sunday] == [7, 14, 21, 28]
    assert names(view, 13) == [("The drowned bell tolls", "evil_day")]
    assert names(view, 15) == [("Recovery roll: Gunnar", "due")]
    # A Calendar entry each, but what two imports both name once.
    assert names(view, 18) == [
        ("Council at Fengheld", "entry"),
        ("Market at the ford", "entry"),
    ]
    assert names(view, 24) == [("Nativity of Saint John", "holy_day")]
    chosen = on(view, 18)
    assert (chosen.title, chosen.subtitle) == ("18 June 1220", "Thursday, in Summer")
    council, market = chosen.events
    assert [(f.label, f.value) for f in council.facts] == [("Recurs", "once")]
    assert [(f.label, f.value) for f in market.facts] == [
        ("Recurs", "every month, third Thursday"),
        ("Years", "1220 to 1240"),
    ]
    assert (council.kind, council.note) == (
        "Calendar entry",
        "Only the storyguide sees it.",
    )
    assert chosen.away == "8 days"
    assert chosen.on_the_way == (
        "13 June, The drowned bell tolls",
        "15 June, Recovery roll: Gunnar",
    )
    # A move goes only forward, and no further than this season.
    assert [d.number for d in view.days if d.advance] == [*range(11, 31)]
    assert view.after is not None
    assert not [d for d in grid(path, catalog, month=1220 * 12 + 8).days if d.advance]


def test_a_player_reads_no_closed_entry_due_roll_or_sign_of_either(
    path: Path, catalog: Catalog
) -> None:
    view = grid(path, catalog, ANA)
    assert names(view, 13) == [("The drowned bell tolls", "evil_day")]
    assert names(view, 15) == names(view, 18) == []
    assert names(view, 24) == [("Nativity of Saint John", "holy_day")]
    assert not view.acts and not view.until
    for day in view.days:
        assert day.advance is None and day.add is None and not day.on_the_way
        assert not any(each.acts or each.note for each in day.events)
    said = repr(view)
    assert not any(word in said for word in ("Fengheld", "Gunnar", "ford"))


def test_advance_until_offers_each_event_once_by_the_seasons_end(
    path: Path, catalog: Catalog
) -> None:
    said = [(u.group, u.name, u.date, u.away) for u in grid(path, catalog, SG).until]
    assert said == [
        ("next", "Nightfall", "Wed 10 June", "tonight"),
        ("next", "Next thing due: Recovery roll, Gunnar", "Mon 15 June", "5 days"),
        ("events", "The drowned bell tolls", "Sat 13 June", "3 days"),
        ("events", "Council at Fengheld", "Thu 18 June", "8 days"),
        ("events", "Market at the ford", "Thu 18 June", "8 days"),
        ("events", "Nativity of Saint John", "Wed 24 June", "14 days"),
        ("end", "Season's end", "Mon 31 August", "82 days"),
    ]
