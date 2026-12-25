"""Making a new saga: what it is asked for, the file it is given in the save folder, and that no file
already there is written over."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO

from armarius.commands import Refused
from armarius.port import Answer, new_saga_form
from armarius.records import SagaInfo
from armarius.saga_list import make_saga
from armarius.store import SagaReader, SagaStore

ANSWERS: dict[str, Answer] = {
    "name": "Matrix",
    "storyguide": "",
    "year": "1220",
    "season": "Spring",
    "description": "",
}


def test_a_new_saga_is_as_its_answers_say():
    form = new_saga_form()
    asked = form.asked()
    assert {each.key: each.now for each in asked.questions} == {**ANSWERS, "name": ""}
    assert not asked.problem

    bare = SagaInfo(name="Matrix", year=1220, season="Spring")
    assert form.command(ANSWERS) == bare
    # Pasted over two lines, a name is still one.
    told = {"name": " The\n Matrix ", "storyguide": "Alex ", "season": "Winter"}
    assert form.command({**ANSWERS, **told, "description": "x" * 2000}) == SagaInfo(
        name="The Matrix",
        year=1220,
        season="Winter",
        storyguide="Alex",
        description="x" * 2000,
    )


@pytest.mark.parametrize(
    ("key", "answer", "problem"),
    [
        ("name", "  ", "Name: give the saga one."),
        ("name", "x" * 101, "Name: 100 characters at most. This has 101."),
        ("storyguide", "x" * 101, "Storyguide: 100 characters at most. This has 101."),
        ("year", "", "Start Year: a year such as 1220."),
        ("year", "-20", "Start Year: a year such as 1220."),
        (
            "description",
            "x" * 2001,
            "Description: 2,000 characters at most. This has 2,001.",
        ),
    ],
)
def test_a_new_saga_says_which_answer_is_wrong(key: str, answer: str, problem: str):
    assert new_saga_form().asked({**ANSWERS, key: answer}).problem == problem


@pytest.mark.parametrize(
    ("name", "file"),
    [
        ("Dammerstein", "Dammerstein"),
        ("Saints & Sinners: Who/What?", "Saints & Sinners- Who-What-"),
        ("..\\..\\Elsewhere", "-..-Elsewhere"),
        ("The End...", "The End"),
        ("...", "Saga"),
        ("con", "Saga con"),
        ("é" * 60, "é" * 40),
    ],
)
def test_a_new_sagas_file_is_named_for_it_as_far_as_a_file_may_be(
    tmp_path: Path, name: str, file: str
):
    folder = tmp_path / "not made yet" / "sagas"
    info = replace(INFO, name=name)

    made = make_saga(folder, info)

    assert made == folder / f"{file}.armarius" and isinstance(made, Path)
    with SagaReader.open(made) as reader:
        assert reader.info() == info


def test_a_file_already_there_is_left_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def refused(info: SagaInfo) -> None:
        before = {each: each.is_file() and each.read_bytes() for each in files()}
        words = f"A saga file named {info.name} is already in the save folder. "
        again = make_saga(tmp_path, info)
        assert again == Refused("invalid", words + "Give this saga another name.")
        assert {
            each: each.is_file() and each.read_bytes() for each in files()
        } == before

    def files() -> list[Path]:
        return sorted(tmp_path.iterdir())

    assert isinstance(make_saga(tmp_path, INFO), Path)
    refused(replace(INFO, year=1300))
    # What a saga deleted by hand left would be taken for the new one's.
    (tmp_path / "Matrix.pictures").mkdir()
    refused(replace(INFO, name="Matrix"))
    (tmp_path / "Magvillus.armarius-wal").write_text("Not yet saved.")
    refused(replace(INFO, name="Magvillus"))

    # One that lands there while the new saga is made is no different.
    make = SagaStore.create

    def and_another(path: Path, info: SagaInfo) -> SagaStore:
        (tmp_path / "Notes.armarius").write_text("Not a saga.")
        return make(path, info)

    monkeypatch.setattr(SagaStore, "create", and_another)
    made = make_saga(tmp_path, replace(INFO, name="Notes"))
    assert isinstance(made, Refused) and "named Notes" in made.words
    assert (tmp_path / "Notes.armarius").read_text() == "Not a saga."
    assert not list(tmp_path.glob(".making-*"))


class FullDisk(sqlite3.Connection):
    """A database whose first write finds no room, its file already open."""

    def execute(self, sql: str, parameters: Any = (), /) -> sqlite3.Cursor:
        if "journal_mode" in sql:
            super().execute("SELECT count(*) FROM sqlite_schema")
            raise sqlite3.OperationalError("database or disk is full")
        return super().execute(sql, parameters)


def test_a_saga_that_cannot_be_made_says_why_and_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    folder = tmp_path / "sagas"
    folder.write_text("In the way.")
    refused = make_saga(folder, INFO)
    assert isinstance(refused, Refused)
    assert refused.words.startswith(f"The saga can't be saved in {folder}: ")
    folder.unlink()

    folder.mkdir()
    connect = sqlite3.connect

    def on_a_full_disk(path: Path, **options: Any) -> sqlite3.Connection:
        return connect(path, factory=FullDisk, **options)

    monkeypatch.setattr(sqlite3, "connect", on_a_full_disk)
    words = f"The saga can't be saved in {folder}: database or disk is full."
    assert make_saga(folder, INFO) == Refused("invalid", words)
    assert list(folder.iterdir()) == []
