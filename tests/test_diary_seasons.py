"""What a season leaves in the Diary: what was done, the book or teacher, and what
it gave, each in words its reader may have."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on
from lesson_kit import (
    HALL,
    HOME,
    SG,
    person,
    scores,
    taught,
    teaching,
    trained,
    training,
)
from season_kit import advance, planning
from test_reading import MARCUS, SUMMA, reads

from armarius.commands import (
    Applied,
    DeleteBook,
    Desk,
    ForgetName,
    RecordsRead,
    Result,
    SingleWriter,
    UndoAdvance,
)
from armarius.port.diary import DiaryAsk, diary_page
from armarius.records import Activity, Character, PlanSubject, Record
from armarius.seats import HOST, SeenEntry, Viewer
from armarius.store import SagaReader, SagaStore

PLAYER, BEN = Viewer("ana", "player"), Viewer("ben", "player")
THEIRS, ANOTHER = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
BRAWL = PlanSubject(ability_id="ab_brawl")
#: Whom no player reads.
ISOLDE = person(
    "isolde",
    "Isolde",
    storyguide_id="sg",
    abilities=scores(awareness=5, teaching=1, brawl=5),
)
HIDDEN_HOME = replace(HOME, known=False, storyguide_id="sg")
GAINED = "They gained 7 xp: 7 in Awareness."
NAMED = f"Marcus spent Spring 1220 reading On Watching. {GAINED}"
UNNAMED_BOOK = f"Marcus spent Spring 1220 reading a book. {GAINED}"


@contextmanager
def _seated(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        yield writer


def _applied(result: Result) -> None:
    assert isinstance(result, Applied), result


def _plan(writer: SingleWriter, path: Path, **said: Any) -> None:
    _applied(writer.submit(planning(path, SG, **said)).result(10))


def _read(writer: SingleWriter, path: Path) -> None:
    _plan(writer, path, activity=reads(), book_id="summa")


def _put(path: Path, record: Record) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(record)


def _change(path: Path, who: str, **said: Any) -> None:
    with SagaReader.open(path) as saga:
        record = saga.get(Character, who).record
    _put(path, replace(record, **said))


def _versions(path: Path, record_id: str) -> RecordsRead:
    with SagaReader.open(path) as saga:
        return RecordsRead(saga.versions([record_id]))


def _delete_the_book(path: Path) -> None:
    gone = DeleteBook(actor=SG, read=_versions(path, "summa"), book_id="summa")
    with _seated(path) as writer:
        _applied(writer.submit(gone).result(10))


def _seasons(path: Path, viewer: Viewer, who: str = "marcus") -> list[SeenEntry]:
    with SagaReader.open(path) as saga:
        page = diary_page(saga, viewer, DiaryAsk(character_id=who, show_all=True))
    return [each for each in page.entries if each.activity]


def _words(path: Path, viewer: Viewer) -> list[str]:
    return [each.words for each in _seasons(path, viewer)]


def test_a_book_read_is_named_to_whoever_knows_it_and_after_it_is_gone(tmp_path: Path):
    path = new_saga(tmp_path, HALL, HOME, MARCUS, SUMMA)
    with _seated(path) as writer:
        _read(writer, path)
        _applied(advance(writer, path))
    (line,) = _seasons(path, PLAYER)
    assert (line.words, line.activity, line.bookkeeping) == (NAMED, "Study", False)
    # The host who looks as a player does plays nobody here.
    assert _words(path, Viewer(HOST, "player")) == _words(path, BEN) == []

    _put(path, HIDDEN_HOME)
    told = {viewer: _words(path, viewer) for viewer in (PLAYER, THEIRS, ANOTHER)}
    assert told == {PLAYER: [UNNAMED_BOOK], THEIRS: [NAMED], ANOTHER: [UNNAMED_BOOK]}

    _delete_the_book(path)
    assert _words(path, PLAYER) == [NAMED]
    # Whoever plays them next reads it as they did, and they no longer do.
    _change(path, "marcus", owner="ben")
    assert (_words(path, BEN), _words(path, PLAYER)) == ([NAMED], [])
    assert _words(path, Viewer("ana", "storyguide")) == [NAMED]


def test_a_book_hidden_as_it_was_read_is_named_once_revealed_and_not_once_gone(
    tmp_path: Path,
):
    who = replace(MARCUS, storyguide_id="sg")
    path = new_saga(tmp_path, HALL, HIDDEN_HOME, who, SUMMA)
    with _seated(path) as writer:
        _read(writer, path)
        _applied(advance(writer, path))
    assert (_words(path, PLAYER), _words(path, THEIRS)) == ([UNNAMED_BOOK], [NAMED])
    _put(path, HOME)
    assert _words(path, PLAYER) == [NAMED]
    _delete_the_book(path)
    assert (_words(path, PLAYER), _words(path, THEIRS)) == ([UNNAMED_BOOK], [NAMED])
    assert _words(path, ANOTHER) == []


@pytest.mark.parametrize(
    ("gives", "takes", "teacher_did", "student_did"),
    [
        (teaching(), taught(), "Teaching Awareness", "Lessons in Awareness"),
        (training(BRAWL), trained(BRAWL), "Training another in Brawl", "Training in"),
    ],
)
def test_a_hidden_teacher_is_named_to_who_knows_them_by_name(
    tmp_path: Path,
    gives: Activity,
    takes: Activity,
    teacher_did: str,
    student_did: str,
):
    path = new_saga(tmp_path, HALL, HOME, MARCUS, ISOLDE)
    with _seated(path) as writer:
        _plan(writer, path, who="isolde", activity=gives)
        _plan(writer, path, activity=takes, teacher_id="isolde")
        _applied(advance(writer, path))

    (taught_it,) = _seasons(path, THEIRS, "isolde")
    assert f"spent Spring 1220 in {teacher_did}. They gained" in taught_it.words
    assert taught_it.activity == "Teaching & Writing"
    assert "Marcus" not in taught_it.words
    for viewer, source in (
        (PLAYER, "Isolde"),
        (THEIRS, "Isolde"),
        (ANOTHER, "a teacher"),
    ):
        (line,) = _seasons(path, viewer)
        assert line.activity == "Study"
        assert f"in {student_did}" in line.words and f" from {source}. " in line.words

    forget = ForgetName(
        actor=SG,
        read=_versions(path, "isolde"),
        character_id="isolde",
        player_id="ana",
    )
    with _seated(path) as writer:
        _applied(writer.submit(forget).result(10))
    assert " from a teacher. " in _words(path, PLAYER)[0]
    # One of their own, whom nobody else knows of.
    _change(path, "isolde", owner="ana")
    assert " from Isolde. " in _words(path, PLAYER)[0]


def test_a_season_not_spent_as_planned_names_no_book(tmp_path: Path):
    path = new_saga(tmp_path, HALL, HOME, replace(MARCUS, owner=""), SUMMA)
    with _seated(path) as writer:
        _read(writer, path)
    _delete_the_book(path)
    with _seated(path) as writer:
        _applied(advance(writer, path))
    (line,) = _seasons(path, THEIRS)
    assert "couldn't do what was planned for Spring 1220, and spent it" in line.words
    assert line.activity == "Work" and "book" not in line.words


def test_a_season_played_again_keeps_both_lines_and_marks_the_first(tmp_path: Path):
    path = new_saga(tmp_path, HALL, HOME, MARCUS, SUMMA)
    with _seated(path) as writer:
        _read(writer, path)
        _applied(advance(writer, path))
        _applied(writer.submit(UndoAdvance(actor=Desk())).result(10))
        _applied(advance(writer, path))
    for viewer in (PLAYER, THEIRS):
        lines = [(each.words, each.undone) for each in _seasons(path, viewer)]
        assert lines == [(NAMED, False), (NAMED, True)]
