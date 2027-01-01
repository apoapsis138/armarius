"""One character's Diary, a page at a time: who reads what of it, and that
nothing a page says shows that an entry was left out."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from conftest import damage_saga
from seat_kit import (
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_json,
    saga_path_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)
from test_remote_pages import Seat
from test_seat_view import (
    ANA,
    BEN,
    OTHER_PLAYING,
    OTHER_SG,
    SG,
    VIEWERS,
    path_fixture,  # noqa: F401
)

from armarius.commands import SingleWriter
from armarius.port.diary import PAGE_LENGTH, DiaryAsk, DiaryPage, diary_page
from armarius.records import SagaDate
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.page_asks import write_asking
from armarius.seats import SeenEntry, Viewer, seat_view
from armarius.store import DamagedSaga, SagaReader, SagaStore

WHO = "ana-magus"


def _day(year: int, month: int = 3, *, night: bool = False) -> SagaDate:
    return SagaDate(year=year, month=month, day=1, night=night)


MARCH = _day(1220)


def _read(path: Path, viewer: Viewer, **asked: object) -> DiaryPage:
    ask = DiaryAsk(**{"character_id": WHO, **asked})  # type: ignore[arg-type]
    with SagaReader.open(path) as saga:
        return diary_page(saga, viewer, ask)


def _words(page: DiaryPage) -> list[str]:
    return [entry.words for entry in page.entries]


def test_no_count_page_or_search_shows_that_an_entry_was_left_out(path: Path):
    def page_of_each() -> dict[Viewer, list[DiaryPage]]:
        return {
            viewer: [
                _read(path, viewer),
                _read(path, viewer, older=130),
                _read(path, viewer, search="latin"),
                _read(path, viewer, first_year=1220, last_year=1220),
            ]
            for viewer in VIEWERS
        }

    with SagaStore.open(path) as saga, saga.write() as tx:
        for n in range(150):
            words = f"Read Latin, season {n}."
            tx.keep_diary(MARCH, "ana", words, {WHO}, as_player=True)
    before = page_of_each()
    assert before[ANA][0].count == before[OTHER_SG][0].count == 150
    assert before[BEN] == before[OTHER_PLAYING] == [DiaryPage()] * 4

    with SagaStore.open(path) as saga, saga.write() as tx:
        for about in ({WHO, "unknown-id"}, {WHO, "ben-magus"}, {WHO, "gone"}):
            for _ in range(40):
                tx.keep_diary(MARCH, "sg", "Latin, hidden.", about)
    after = page_of_each()
    hidden_from = [viewer for viewer in VIEWERS if viewer != SG]
    assert {v: after[v] for v in hidden_from} == {v: before[v] for v in hidden_from}
    assert after[SG][0].count == 150 + 80


def test_a_character_a_seat_may_not_know_of_reads_as_one_that_isnt_there(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        for who in ("ch-unknown", "durenmar"):
            tx.keep_diary(MARCH, "sg", "Said to all.", {who}, read_by_all=True)
    for who in ("ch-unknown", "durenmar", "nobody"):
        assert _read(path, ANA, character_id=who) == DiaryPage()
    assert _words(_read(path, SG, character_id="ch-unknown")) == ["Said to all."]


def test_older_entries_follow_on_however_much_is_written_meanwhile(path: Path):
    def write(date: SagaDate, words: str) -> None:
        with SagaStore.open(path) as saga, saga.write() as tx:
            tx.keep_diary(date, "ana", words, {WHO}, as_player=True)

    with SagaStore.open(path) as saga, saga.write() as tx:
        # Written out of order, as a date set back by hand leaves them.
        for year in (1221, 1220, 1222):
            for n in range(70):
                date = _day(year, night=n >= 35)
                tx.keep_diary(date, "ana", f"{year}, {n}", {WHO}, as_player=True)
    expected = [f"{y}, {n}" for y in (1222, 1221, 1220) for n in reversed(range(70))]

    read: list[str] = []
    page = _read(path, ANA)
    assert page.entries[0] == SeenEntry(_day(1222, night=True), "ana", "1222, 69")
    while True:
        assert page.count == 210 + len(read) // PAGE_LENGTH
        read += _words(page)
        if not page.older:
            break
        write(_day(1223), "Written since.")
        page = _read(path, ANA, older=page.older)
    assert read == expected
    assert _read(path, ANA, older=0).entries == ()


@pytest.mark.parametrize(
    ("asked", "found"),
    [
        ({"search": "  SUMMA latin "}, ["Read a Latin summa."]),
        ({"search": "greek"}, []),
        ({"season": "Winter"}, ["Rested.", "Was hurt."]),
        # January is in the year its Winter began.
        ({"first_year": 1221}, []),
        ({"last_year": 1219}, ["Read a Latin summa."]),
        ({"first_year": 1220, "last_year": 1220}, ["Rested.", "Was hurt."]),
        ({"first_year": 1220, "season": "Winter", "search": "hurt"}, ["Was hurt."]),
        ({"activity": "Study"}, []),
        ({"show_all": True}, ["Rested.", "Was hurt.", "Read a Latin summa."]),
    ],
)
def test_a_diary_is_narrowed_by_words_years_and_season(
    path: Path, asked: dict[str, object], found: list[str]
):
    with SagaStore.open(path) as saga, saga.write() as tx:
        for date, words in (
            (_day(1219, 6), "Read a Latin summa."),
            (_day(1220, 12), "Was hurt."),
            (_day(1221, 1), "Rested."),
        ):
            tx.keep_diary(date, "ana", words, {WHO}, as_player=True)
    page = _read(path, ANA, **asked)
    assert _words(page) == found and page.count == len(found)


def test_a_search_past_its_length_is_refused():
    assert DiaryAsk(character_id=WHO, search="é" * 100)
    with pytest.raises(ValueError, match="100"):
        DiaryAsk(character_id=WHO, search="é" * 101)


async def test_a_seat_reads_its_diary_and_hears_only_of_entries_it_may_read(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    def read_by_ana(words: str, as_player: bool) -> None:
        line = (MARCH.year, MARCH.month, MARCH.day, words, '["ch-ana"]', as_player)
        with closing(sqlite3.connect(saga_path)) as raw, raw:
            raw.execute("UPDATE saga SET change_counter = change_counter + 1")
            raw.execute(
                "INSERT INTO diary (change_counter, year, month, day, night, actor, "
                "words, about, as_player) "
                "SELECT change_counter, ?, ?, ?, 0, 'ana', ?, ?, ? FROM saga",
                line,
            )
        # As the writer tells its host of a change of its own.
        host.loop.call_soon_threadsafe(host._owe_views)

    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)
    ask = DiaryAsk(character_id="ch-ana")
    assert await seat(ask) == DiaryPage()
    read_by_ana("Mine.", True)
    heard = await recv_json(channel)
    assert heard["type"] == "view_update" and "Mine." not in repr(heard)
    told = DiaryPage(entries=(SeenEntry(MARCH, "ana", "Mine."),), count=1)
    assert await seat(ask) == told

    # Nothing is pushed for an entry that is the storyguide's alone: the next
    # message is the answer.
    read_by_ana("The storyguide's.", False)
    assert await seat(ask) == told
    edit_ana(writer, saga_path, private_notes="New.")
    assert (await recv_json(channel))["type"] == "view_update"

    damage_saga(saga_path, "UPDATE diary SET month = 13")
    refused = await seat.raw(write_asking(ask))
    assert refused["code"] == "unavailable"
    assert refused["message"] == "Saga cannot be read."
    pipe.close_peer()


def test_a_damaged_entry_stops_its_page_and_no_seats_view(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.keep_diary(MARCH, "ana", "Mine.", {WHO}, as_player=True)
    damage_saga(path, "UPDATE diary SET month = 13")
    with pytest.raises(DamagedSaga):
        _read(path, ANA)
    with SagaReader.open(path) as saga:
        assert seat_view(saga, ANA).records
