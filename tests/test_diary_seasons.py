"""What a season leaves in the Diary: what was done, the book or teacher, and what
it gave, each in words its reader may have."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import enrol, new_saga, writer_on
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
from test_making_books import CROWS, HERMIT, OWLS, SCRIBE
from test_reading import MARCUS, SUMMA, reads

from armarius.commands import (
    Applied,
    Delete,
    DeleteBook,
    Desk,
    ForgetName,
    RecordsRead,
    Result,
    SingleWriter,
    UndoAdvance,
)
from armarius.port.diary import DiaryAsk, diary_page
from armarius.records import Activity, BookWork, Character, PlanSubject, Record
from armarius.seats import HOST, SeenEntry, Viewer
from armarius.store import InvalidRecord, SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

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
TITLE = ("On Watching",)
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


def _copy(writer: SingleWriter, path: Path, *books: str) -> None:
    work = BookWork(
        exposure=(PlanSubject(ability_id="ab_dead_language", detail="Latin"),),
        quickly=True,
    )
    copying = Activity(name="copying")
    _plan(writer, path, who="scribe", activity=copying, work=work, source_ids=books)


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


def _briefs(
    path: Path, viewer: Viewer, who: str = "marcus"
) -> list[tuple[str, str, tuple[str, ...]]]:
    """Each season in short."""
    briefs = [each.brief for each in _seasons(path, viewer, who)]
    return [(each.did, each.gained, each.titles) for each in briefs if each]


def _words(path: Path, viewer: Viewer) -> list[str]:
    return [each.words for each in _seasons(path, viewer)]


def test_a_book_read_is_named_to_whoever_knows_it_and_after_it_is_gone(tmp_path: Path):
    path = new_saga(tmp_path, HALL, HOME, MARCUS, SUMMA)
    enrol(path, sg="storyguide", other="storyguide")
    with _seated(path) as writer:
        _read(writer, path)
        _applied(advance(writer, path))
    (line,) = _seasons(path, PLAYER)
    assert (line.words, line.activity, line.bookkeeping) == (NAMED, "Study", False)
    assert _briefs(path, PLAYER) == [("Read On Watching", "7 xp in Awareness", TITLE)]
    # The host who looks as a player does plays nobody here.
    assert _words(path, Viewer(HOST, "player")) == _words(path, BEN) == []

    _put(path, HIDDEN_HOME)
    told = {viewer: _words(path, viewer) for viewer in (PLAYER, THEIRS, ANOTHER)}
    assert told == {PLAYER: [UNNAMED_BOOK], THEIRS: [NAMED], ANOTHER: [UNNAMED_BOOK]}
    assert _briefs(path, PLAYER) == [("Read a book", "7 xp in Awareness", ())]

    # Whoever it was hidden from as it went stays untold, and so does whoever
    # becomes a storyguide or the character's player later.
    _delete_the_book(path)
    assert {viewer: _words(path, viewer) for viewer in told} == told
    _change(path, "marcus", owner="ben")
    assert (_words(path, BEN), _words(path, PLAYER)) == ([UNNAMED_BOOK], [])
    assert _words(path, Viewer("ana", "storyguide")) == [UNNAMED_BOOK]


def test_a_book_hidden_as_it_was_read_and_known_as_it_went_is_named(tmp_path: Path):
    who = replace(MARCUS, storyguide_id="sg")
    path = new_saga(tmp_path, HALL, HIDDEN_HOME, who, SUMMA)
    with _seated(path) as writer:
        _read(writer, path)
        _applied(advance(writer, path))
    assert (_words(path, PLAYER), _words(path, THEIRS)) == ([UNNAMED_BOOK], [NAMED])
    _put(path, HOME)
    assert _words(path, PLAYER) == [NAMED]
    _delete_the_book(path)
    assert (_words(path, PLAYER), _words(path, THEIRS)) == ([NAMED], [NAMED])
    assert _words(path, ANOTHER) == []
    # Every storyguide would have known it, so one who comes later does too.
    _change(path, "marcus", owner="ben", storyguide_id="")
    assert (_words(path, BEN), _words(path, ANOTHER)) == ([NAMED], [NAMED])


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
    enrol(path, sg="storyguide", other="storyguide")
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
    _change(path, "isolde", owner="ana")
    assert " from Isolde. " in _words(path, PLAYER)[0]

    # A name forgotten isn't told again by the teacher's being deleted.
    _change(path, "isolde", owner="")
    gone = Delete(actor=SG, read=_versions(path, "isolde"), character_id="isolde")
    with _seated(path) as writer:
        _applied(writer.submit(gone).result(10))
    for viewer, source in (
        (PLAYER, "a teacher"),
        (THEIRS, "Isolde"),
        (ANOTHER, "a teacher"),
    ):
        assert f" from {source}. " in _words(path, viewer)[0]


def test_a_book_copied_is_named_only_to_who_knows_every_one_even_once_gone(
    tmp_path: Path,
):
    path = new_saga(tmp_path, HALL, HOME, SCRIBE, OWLS, CROWS, HERMIT)
    enrol(path, sg="storyguide", other="storyguide")

    def told(*viewers: Viewer) -> list[str]:
        with SagaReader.open(path) as saga:
            pages = [
                diary_page(saga, each, DiaryAsk(character_id="scribe", show_all=True))
                for each in viewers
            ]
        return [page.entries[0].words for page in pages]

    def delete(book_id: str) -> None:
        gone = DeleteBook(actor=SG, read=_versions(path, book_id), book_id=book_id)
        with _seated(path) as writer:
            _applied(writer.submit(gone).result(10))

    with _seated(path) as writer:
        _copy(writer, path, "owls", "crows")
    named = "Hugo is to spend Spring 1220 in Copying On Owls and On Crows."
    unnamed = "Hugo is to spend Spring 1220 in Copying a book."
    assert told(PLAYER, THEIRS, ANOTHER) == [named] * 3
    _put(path, replace(OWLS, covenant_id=None, character_id="hermit"))
    assert told(PLAYER, THEIRS, ANOTHER) == [unnamed, named, unnamed]
    delete("owls")
    assert told(PLAYER, THEIRS, ANOTHER) == [unnamed, named, unnamed]
    # Everyone knows the other as it goes, which tells nobody of the first.
    delete("crows")
    assert told(PLAYER, THEIRS, ANOTHER) == [unnamed, named, unnamed]


def test_a_book_made_is_named_to_whoever_knows_it_and_once_undone(tmp_path: Path):
    path = new_saga(tmp_path, HALL, HOME, SCRIBE, OWLS, HERMIT)
    enrol(path, sg="storyguide", other="storyguide")
    with _seated(path) as writer:
        _copy(writer, path, "owls")
        _applied(advance(writer, path))
    readers = (PLAYER, THEIRS, ANOTHER)

    def named() -> list[bool]:
        told = [_seasons(path, each, "scribe")[0].words for each in readers]
        assert all(" They finished " in words for words in told)
        knows = ["On Owls" in words for words in told]
        assert knows == [" They finished a book." not in words for words in told]
        return knows

    assert named() == [True, True, True]
    with SagaReader.open(path) as saga:
        (copy,) = [each.record for each in saga.books(character_id="scribe")]
    _put(path, replace(copy, character_id="hermit"))
    assert named() == [False, True, False]
    with SagaReader.open(path) as saga:
        undo = UndoAdvance(actor=Desk(), confirm_at=saga.change_counter)
    with _seated(path) as writer:
        _applied(writer.submit(undo).result(10))
    with SagaReader.open(path) as saga:
        assert not saga.versions([copy.id])
    assert named() == [False, True, False]


def test_an_export_keeps_a_season_in_short(tmp_path: Path):
    path = new_saga(tmp_path, HALL, HOME, SCRIBE, OWLS)
    with _seated(path) as writer:
        _copy(writer, path, "owls")
        _applied(advance(writer, path))
    (short,) = _briefs(path, PLAYER, "scribe")
    assert short == ("Copying", "2 xp in Dead Language: Latin", ("On Owls",))
    with SagaReader.open(path) as saga:
        document = json.loads(export_saga(saga))
    copy = tmp_path / "copy.armarius"
    with import_saga(json.dumps(document), copy):
        pass
    assert _briefs(copy, PLAYER, "scribe") == [short]
    (line,) = [each for each in document["diary"] if each["brief"]]
    line["brief"]["titles"] = ["On Crows"]
    with pytest.raises(InvalidRecord):
        import_saga(json.dumps(document), tmp_path / "other.armarius")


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
