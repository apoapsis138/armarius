"""One character's Diary, a page at a time: who reads what of it, and that
nothing a page says shows that an entry was left out."""

from __future__ import annotations

import asyncio
from itertools import pairwise
from pathlib import Path
from threading import Event
from time import perf_counter
from typing import TypedDict, Unpack

import pytest
from conftest import damage_saga, keep_line
from seat_kit import (
    connect,
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_json,
    saga_path_fixture,  # noqa: F401
    seat_player,
    send_json,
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
from armarius.port.diary import (
    PAGE_LENGTH,
    Activity,
    DiaryAsk,
    DiaryPage,
    diary_page,
)
from armarius.records import Character, SagaDate, Season
from armarius.remote import host as host_module
from armarius.remote import identity as ident
from armarius.remote import seat_pages
from armarius.remote.host import RemoteHost
from armarius.remote.page_asks import TurnedDown, write_asking
from armarius.seats import SeenEntry, Viewer, seat_view
from armarius.store import DamagedSaga, SagaReader, SagaStore

WHO = "ana-magus"


def _day(year: int, month: int = 3, *, night: bool = False) -> SagaDate:
    return SagaDate(year=year, month=month, day=1, night=night)


MARCH = _day(1220)


class Narrowed(TypedDict, total=False):
    search: str
    activity: Activity
    first_year: int
    last_year: int
    season: Season
    show_all: bool
    older: int


def _read(
    path: Path, viewer: Viewer, who: str = WHO, **asked: Unpack[Narrowed]
) -> DiaryPage:
    with SagaReader.open(path) as saga:
        return diary_page(saga, viewer, DiaryAsk(character_id=who, **asked))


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
            keep_line(tx, MARCH, "ana", words, {WHO}, as_player=True)
    before = page_of_each()
    assert before[ANA][0].count == before[OTHER_SG][0].count == 150
    assert before[BEN] == before[OTHER_PLAYING] == [DiaryPage()] * 4

    with SagaStore.open(path) as saga, saga.write() as tx:
        for about in ({WHO, "unknown-id"}, {WHO, "ben-magus"}, {WHO, "gone"}):
            for _ in range(40):
                keep_line(tx, MARCH, "sg", "Latin, hidden.", about)
    after = page_of_each()
    hidden_from = [viewer for viewer in VIEWERS if viewer != SG]
    assert {v: after[v] for v in hidden_from} == {v: before[v] for v in hidden_from}
    assert after[SG][0].count == 150 + 80


def test_a_players_page_never_touches_an_entry_kept_from_them(path: Path):
    def read(viewer: Viewer) -> tuple[DiaryPage, int]:
        """The page, and the steps SQLite takes to find it."""
        steps = 0

        def count() -> int:
            nonlocal steps
            steps += 1
            return 0

        with SagaReader.open(path) as saga:
            # SQLite counts steps only through the connection that takes them.
            connection = saga._connection  # pyright: ignore[reportPrivateUsage]
            connection.set_progress_handler(count, 1)
            page = diary_page(saga, viewer, DiaryAsk(character_id=WHO))
            connection.set_progress_handler(None, 1)
        return page, steps

    def hide(times: int) -> None:
        with SagaStore.open(path) as saga, saga.write() as tx:
            for actor, as_player in (("sg", False), ("ana", False), ("ben", True)):
                for _ in range(times):
                    keep_line(tx, MARCH, actor, "Hidden.", {WHO}, as_player=as_player)
                    keep_line(tx, MARCH, actor, "Hidden.", {WHO}, kind="aside")
                    keep_line(
                        tx,
                        *(MARCH, actor, "Hidden.", {WHO, "ch-unknown"}),
                        kind="wound",
                    )

    with SagaStore.open(path) as saga, saga.write() as tx:
        keep_line(tx, MARCH, "ana", "Mine.", {WHO}, as_player=True)
    hide(1)
    before = read(ANA)
    assert before[0].count == 1
    hide(500)
    assert read(ANA) == before
    # Nor does damage in one show.
    damage_saga(path, "UPDATE diary SET month = 13 WHERE words = 'Hidden.'")
    assert read(ANA) == before


def test_a_character_a_seat_may_not_know_of_reads_as_one_that_isnt_there(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        for who in ("ch-unknown", "durenmar"):
            keep_line(tx, MARCH, "sg", "Said to all.", {who}, read_by_all=True)
    for who in ("ch-unknown", "durenmar", "nobody"):
        assert _read(path, ANA, who) == DiaryPage()
    assert _words(_read(path, SG, "ch-unknown")) == ["Said to all."]


def test_a_used_again_id_shows_nothing_of_the_character_who_had_it(path: Path):
    again = Character(id="again", name="Hilda", owner="ana")
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            tx.put(again)
            keep_line(tx, MARCH, "ana", "Hilda's.", {"again"}, as_player=True)
        with saga.write() as tx:
            tx.delete(Character, "again")
        with saga.write() as tx:
            tx.put(again)
            keep_line(tx, MARCH, "ana", "The new one's.", {"again"}, as_player=True)
    assert _words(_read(path, ANA, "again")) == ["The new one's."]


def test_older_entries_follow_on_however_much_is_written_meanwhile(path: Path):
    def write(date: SagaDate, words: str) -> None:
        with SagaStore.open(path) as saga, saga.write() as tx:
            keep_line(tx, date, "ana", words, {WHO}, as_player=True)

    with SagaStore.open(path) as saga, saga.write() as tx:
        # Written out of order, as a date set back by hand leaves them.
        for year in (1221, 1220, 1222):
            for n in range(70):
                date = _day(year, night=n >= 35)
                keep_line(tx, date, "ana", f"{year}, {n}", {WHO}, as_player=True)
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
    path: Path, asked: Narrowed, found: list[str]
):
    with SagaStore.open(path) as saga, saga.write() as tx:
        for date, words in (
            (_day(1219, 6), "Read a Latin summa."),
            (_day(1220, 12), "Was hurt."),
            (_day(1221, 1), "Rested."),
        ):
            keep_line(tx, date, "ana", words, {WHO}, as_player=True)
    page = _read(path, ANA, **asked)
    assert _words(page) == found and page.count == len(found)


def test_a_search_past_its_length_is_refused():
    assert DiaryAsk(character_id=WHO, search="é" * 100)
    with pytest.raises(ValueError, match="100"):
        DiaryAsk(character_id=WHO, search="é" * 101)


def _write_beside(
    host: RemoteHost, path: Path, words: str, *, as_player: bool, month: int = 3
) -> None:
    """A Diary entry of Ana's, written with no record changed, and its host told
    as the writer tells it of a change of its own."""
    damage_saga(path, "UPDATE saga SET change_counter = change_counter + 1")
    damage_saga(
        path,
        "INSERT INTO diary (change_counter, year, month, day, night, actor, words, "
        "about, as_player) SELECT change_counter, 1220, CAST(? AS INTEGER), 1, 0, "
        "'ana', ?, '[\"ch-ana\"]', CAST(? AS INTEGER) FROM saga",
        (str(month), words, str(int(as_player))),
    )
    host.loop.call_soon_threadsafe(host._owe_views)


async def _told(seat: Seat, ask: DiaryAsk) -> tuple[tuple[SeenEntry, ...], int]:
    page = await seat(ask)
    assert isinstance(page, DiaryPage)
    return page.entries, page.count


async def test_a_seat_reads_its_diary_and_hears_only_of_entries_it_may_read(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)
    ask = DiaryAsk(character_id="ch-ana")
    assert await _told(seat, ask) == ((), 0)
    _write_beside(host, saga_path, "Mine.", as_player=True)
    heard = await recv_json(channel)
    assert heard["type"] == "view_update" and "Mine." not in repr(heard)
    told = (SeenEntry(MARCH, "ana", "Mine."),)
    assert await _told(seat, ask) == (told, 1)

    # Nothing is pushed for an entry that is the storyguide's alone: the next
    # view sent is of the edit after it.
    _write_beside(host, saga_path, "The storyguide's.", as_player=False)
    await send_json(
        channel,
        {
            "type": "page",
            "request_id": "q-next",
            "as_role": "player",
            "ask": write_asking(ask),
        },
    )
    answer = await recv_json(channel)
    assert answer["type"] == "page_answer" and "storyguide's" not in repr(answer)
    edit_ana(writer, saga_path, private_notes="New.")
    heard = await recv_json(channel)
    assert heard["type"] == "view_update" and "New." in repr(heard)

    damage_saga(saga_path, "UPDATE diary SET month = 13")
    refused = await seat.raw(write_asking(ask))
    assert refused["code"] == "unavailable"
    assert refused["message"] == "Saga cannot be read."
    pipe.close_peer()


async def test_damage_in_the_diary_holds_back_no_view_or_role(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    # Told of like any other, so none written beside it is missed.
    _write_beside(host, saga_path, "Damaged.", as_player=True, month=13)
    assert (await recv_json(channel))["type"] == "view_update"
    edit_ana(writer, saga_path, private_notes="New.")
    heard = await recv_json(channel)
    assert heard["type"] == "view_update" and "New." in repr(heard)
    _write_beside(host, saga_path, "Damaged too.", as_player=True, month=13)
    assert (await recv_json(channel))["type"] == "view_update"
    host.set_role("ana", "storyguide")
    heard = await recv_json(channel)
    assert heard["type"] == "view_update" and heard["role"] == "storyguide"
    pipe.close_peer()


async def test_a_seat_rests_between_diary_reads_and_holds_up_no_other(
    host: RemoteHost, identity: ident.HostIdentity, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[tuple[str, float, float]] = []

    def slow(_: object, viewer: Viewer, __: object) -> DiaryPage:
        began = perf_counter()
        Event().wait(0.05)
        ran.append((viewer.id, began, perf_counter()))
        return DiaryPage()

    monkeypatch.setattr(seat_pages, "diary_page", slow)
    home, home_pipe, computer, _ = await seat_player(host, identity.pin, "ana")
    away, away_pipe = await connect(host, identity.pin)
    assert (await computer.sign_in(away))["type"] == "welcome"
    ben, ben_pipe, _ = await join_and_sign_in(host, identity.pin, "ben")
    ask = DiaryAsk(character_id="ch-ana")
    await Seat(home)(ask)
    await asyncio.gather(*(Seat(each)(ask) for each in (home, away, ben)))
    hers = [(began, ended) for who, began, ended in ran if who == "ana"]
    for (began, ended), (after, _) in pairwise(hers):
        assert after - ended > 2.5 * (ended - began)
    assert [who for who, _, _ in ran] == ["ana", "ben", "ana", "ana"]
    for each in (home_pipe, away_pipe, ben_pipe):
        each.close_peer()


@pytest.mark.parametrize("lost", ["role", "computer"])
async def test_a_diary_read_isnt_made_once_its_seat_may_not_have_it(
    host: RemoteHost,
    identity: ident.HostIdentity,
    monkeypatch: pytest.MonkeyPatch,
    lost: str,
) -> None:
    read: list[str] = []

    def slow(_: object, viewer: Viewer, __: object) -> DiaryPage:
        read.append(viewer.id)
        Event().wait(0.05)
        return DiaryPage()

    monkeypatch.setattr(seat_pages, "diary_page", slow)
    monkeypatch.setattr(host_module, "_RESTS", 30)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    other, other_pipe, _ = await join_and_sign_in(host, identity.pin, "ben")
    ask, ana = DiaryAsk(character_id="ch-ana"), Seat(channel)
    await ana(ask)
    waiting = asyncio.create_task(ana(ask))
    # Sent, and its seat resting, once another seat's has been answered.
    assert await Seat(other)(ask) == DiaryPage()
    if lost == "role":
        host.set_role("ana", "storyguide")
        told = await waiting
        assert isinstance(told, TurnedDown) and "role has changed" in told.words
    else:
        host.revoke_seat("ana")
        with pytest.raises(AssertionError, match="revoked"):
            await waiting
    assert read == ["ana", "ben"]
    for each in (pipe, other_pipe):
        each.close_peer()


async def test_damage_met_in_a_role_since_lost_isnt_told(
    host: RemoteHost, identity: ident.HostIdentity, monkeypatch: pytest.MonkeyPatch
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    host.set_role("ana", "storyguide")
    assert (await recv_json(channel))["role"] == "storyguide"

    def damaged(*_: object) -> DiaryPage:
        host.set_role("ana", "player")
        raise DamagedSaga("A date is wrong.")

    monkeypatch.setattr(seat_pages, "diary_page", damaged)
    told = await Seat(channel, "storyguide")(DiaryAsk(character_id="ch-ana"))
    assert isinstance(told, TurnedDown) and "role has changed" in told.words
    pipe.close_peer()


def test_a_player_who_doesnt_play_a_character_reads_none_of_their_diary(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        keep_line(tx, MARCH, "ana", "Mine.", {WHO}, as_player=True)
    damage_saga(path, "UPDATE diary SET month = 13")
    for viewer in (BEN, OTHER_PLAYING):
        with SagaReader.open(path) as saga:
            assert saga.get(Character, WHO)
        assert _read(path, viewer) == DiaryPage()


def test_a_damaged_entry_stops_its_page_and_no_seats_view(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        keep_line(tx, MARCH, "ana", "Mine.", {WHO}, as_player=True)
    damage_saga(path, "UPDATE diary SET month = 13")
    with pytest.raises(DamagedSaga):
        _read(path, ANA)
    with SagaReader.open(path) as saga:
        assert seat_view(saga, ANA).records
