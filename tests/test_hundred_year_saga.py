"""How big a Diary gets in a hundred years of play, and how long it takes to
open one, search it and save a change beside it.

One year is played through the single writer, so its lines are the app's own,
and the other ninety-nine are laid down as copies of it. Each test prints what it
measured: `pytest -s` shows it.
"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from time import perf_counter

import pytest
from conftest import MAY_CAST, keep_line, new_saga, writer_on
from season_kit import advance, planning

from armarius.calendarium import next_season
from armarius.commands import (
    Applied,
    AwardConfidence,
    Command,
    Desk,
    FatigueLost,
    Put,
    RecordsRead,
    RecordWound,
    RemoveWound,
    Rest,
    Seat,
    SingleWriter,
)
from armarius.port.diary import DiaryAsk, diary_page
from armarius.records import Character, Covenant, SagaDate, SeasonPlan, SeasonYear
from armarius.remote.protocol import serialize_seat_view
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader, SagaStore

YEARS = 100
PEOPLE = [f"ch-{n}" for n in range(10)]
#: Who plays the first four, the busiest.
PLAYERS = [f"player-{n}" for n in range(4)]
#: An evening of changes, as fast as a seat's messages are let in, each in as
#: many words as a seat may send.
FLOOD = 4 * 60 * 60
FLOODED, FLOODER = PEOPLE[0], PLAYERS[0]


def _saved(path: Path, who: str) -> tuple[Character, RecordsRead]:
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, who)
    return stored.record, RecordsRead({who: stored.version})


def _do(writer: SingleWriter, asked: Command) -> None:
    done = writer.submit(asked).result(30)
    assert isinstance(done, Applied), done


def _busy_season(writer: SingleWriter, path: Path, who: str, player: str) -> None:
    """What a busy player's character does besides what they planned."""
    for actor, kind, more in (
        (Seat(player), Rest, {"to": FatigueLost(short_term=1, long_term=0)}),
        (Seat(player), Rest, {"to": FatigueLost(short_term=2, long_term=0)}),
        (Seat(player), Rest, {"to": "all"}),
        (Seat(player), RecordWound, {"cause": "injury", "harm": "Light"}),
        (Desk(), AwardConfidence, {"points": 1}),
    ):
        read = _saved(path, who)[1]
        _do(writer, kind(actor=actor, read=read, character_id=who, **more))
    hurt, read = _saved(path, who)
    _do(
        writer,
        RemoveWound(
            actor=Desk(), read=read, character_id=who, wound_id=hurt.wounds[0].id
        ),
    )
    for times in range(4):
        now, read = _saved(path, who)
        noted = replace(now, private_notes=f"{now.private_notes}{times}")
        words = f"{now.name}'s Private Notes changed."
        _do(writer, Put(actor=Seat(player), read=read, record=noted, words=words))


def _play_a_year(path: Path) -> None:
    season = SeasonYear("Spring", 1220)
    with writer_on(path) as writer:
        for player in PLAYERS:
            writer.admit(player, "player")
        for _ in range(4):
            for who in PEOPLE:
                _do(writer, planning(path, Desk(), season, who=who))
            for who, player in zip(PEOPLE, PLAYERS, strict=False):
                _busy_season(writer, path, who, player)
            assert isinstance(advance(writer, path), Applied)
            season = next_season(season)


def _later(date: SagaDate, years: int) -> SagaDate:
    return replace(date, year=date.year + years)


def _repeat(path: Path, years: int) -> None:
    """Lay the year just played down again for each of `years` more."""
    with SagaStore.open(path) as saga:
        lines = saga.diary()
        plans = [stored.record for stored in saga.find(SeasonPlan)]
        info = saga.info()
        for more in range(1, years + 1):
            with saga.write() as tx:
                for plan in plans:
                    again = f"{plan.id}-{more}"
                    tx.put(replace(plan, id=again, year=plan.year + more))
                for line in lines:
                    keep_line(
                        tx,
                        _later(line.date, more),
                        line.actor,
                        line.words,
                        line.about,
                        as_player=line.as_player,
                        read_by_all=line.read_by_all,
                        kind=line.kind,
                        named=line.named,
                        named_known_to=line.named_known_to,
                        source=line.source,
                        activity=line.activity,
                        undone=line.undone,
                    )
                tx.set_info(replace(info, date=_later(info.date, more)))


def _took(what: Callable[[], object]) -> float:
    """The milliseconds `what` takes, at its best of three."""
    times: list[float] = []
    for _ in range(3):
        began = perf_counter()
        what()
        times.append((perf_counter() - began) * 1000)
    return min(times)


def _measured(path: Path, label: str) -> tuple[float, dict[str, float]]:
    """The file's megabytes, and the milliseconds to open the busiest
    character's Diary, search it, and save a change beside it."""
    player = Viewer(FLOODER, "player")
    with SagaReader.open(path) as saga:
        lines = saga.diary()
        by = Counter(line.actor or "the host" for line in lines)
        letters = Counter[str]()
        for line in lines:
            letters[line.actor or "the host"] += len(line.words.encode())
        took = {
            name: _took(partial(diary_page, saga, player, ask))
            for name, ask in (
                ("open", DiaryAsk(character_id=FLOODED)),
                ("search", DiaryAsk(character_id=FLOODED, search="private gunnar")),
            )
        }
        took["hear of it"] = _took(partial(seat_view, saga, player))
    with writer_on(path) as writer:
        writer.admit(FLOODER, "player")

        def save() -> None:
            now, read = _saved(path, FLOODED)
            noted = replace(now, private_notes=f"{now.private_notes}.")
            asked = Put(actor=Seat(FLOODER), read=read, record=noted, words="Noted.")
            _do(writer, asked)

        took["save"] = _took(save)
    size = path.stat().st_size / 1e6
    print(f"\n{label}: {size:.1f} MB, {len(lines):,} lines")
    for who, count in by.most_common():
        share = letters[who] / letters.total()
        print(f"  {who}: {count:,} lines, {share:.0%} of the words")
    print("  " + ", ".join(f"{name} {ms:.0f} ms" for name, ms in took.items()))
    return size, took


@pytest.fixture(name="century", scope="module")
def century_fixture(tmp_path_factory: pytest.TempPathFactory) -> Path:
    people = [
        Character(
            id=who,
            name=f"Magus {n}",
            owner=PLAYERS[n] if n < len(PLAYERS) else "",
            covenant_id="cov",
            virtues_and_flaws=MAY_CAST,
        )
        for n, who in enumerate(PEOPLE)
    ]
    covenant = Covenant(id="cov", name="Durenmar", known=True)
    path = new_saga(tmp_path_factory.mktemp("century"), covenant, *people)
    _play_a_year(path)
    _repeat(path, YEARS - 1)
    return path


@pytest.fixture(name="played")
def played_fixture(century: Path, tmp_path: Path) -> Path:
    """Each test's own copy, since laying the years down takes longest."""
    return Path(shutil.copy(century, tmp_path))


def test_a_hundred_years_of_play_open_search_and_save_at_once(played: Path):
    size, took = _measured(played, "A hundred years")
    assert size < 15
    # Reading every record takes a slow machine past the Diary's limit, so the
    # seat's view is held to reading no Diary, and its time only loosely.
    assert took.pop("hear of it") < 2000
    assert max(took.values()) < 500
    asked: list[str] = []
    with SagaReader.open(played) as saga:
        # SQLite traces statements only on the connection that runs them.
        connection = saga._connection  # pyright: ignore[reportPrivateUsage]
        connection.set_trace_callback(asked.append)
        for viewer in (Viewer(FLOODER, "player"), Viewer("sg", "storyguide")):
            seat_view(saga, viewer)
    assert asked
    assert not [sql for sql in asked if "diary" in sql.lower()]


def test_a_flooded_diary_still_opens_and_no_seats_view_grows(played: Path):
    def sent() -> str:
        with SagaReader.open(played) as saga:
            view = seat_view(saga, Viewer(FLOODER, "player"))
        return json.dumps(serialize_seat_view(replace(view, change_counter=0)))

    before = sent()
    with SagaStore.open(played) as saga, saga.write() as tx:
        today = saga.info().date
        for _ in range(FLOOD):
            keep_line(tx, today, FLOODER, "é" * 500, {FLOODED}, as_player=True)
    assert sent() == before
    size, took = _measured(played, "And an evening's flood")
    assert size < 60
    assert max(took.values()) < 2000
