"""Making a new saga: what it is asked for, the file it is given in the save folder, and that no file
already there is written over."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO

from armarius.commands import Refused
from armarius.port import Answer, new_saga_form
from armarius.records import SagaDate, SagaInfo
from armarius.saga_list import make_saga
from armarius.store import SagaReader, SagaStore, UnreadableSaga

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

    bare = SagaInfo(name="Matrix", date=SagaDate(year=1220, month=3, day=1))
    assert form.command(ANSWERS) == bare
    # Pasted over two lines, a name is still one.
    told = {"name": " The\n Matrix ", "storyguide": "Alex ", "season": "Winter"}
    assert form.command({**ANSWERS, **told, "description": "x" * 2000}) == SagaInfo(
        name="The Matrix",
        date=SagaDate(year=1220, month=12, day=1),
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
        ("year", "0", "Start Year: a year such as 1220."),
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
    # Longer than the form takes, as another Armarius may have saved it.
    info = replace(INFO, name=name, description="x" * 2001)

    made = make_saga(folder, info)

    assert made == folder / f"{file}.armarius" and isinstance(made, Path)
    with SagaReader.open(made) as reader:
        assert reader.info() == info


def test_a_file_already_there_is_left_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def refused(info: SagaInfo, there: str) -> None:
        before = {each: each.is_file() and each.read_bytes() for each in files()}
        again = make_saga(tmp_path, info)
        assert isinstance(again, Refused)
        assert (
            again.words == f"{there} in the save folder. Give this saga another name."
        )
        assert {
            each: each.is_file() and each.read_bytes() for each in files()
        } == before

    def files() -> list[Path]:
        return sorted(tmp_path.iterdir())

    assert isinstance(make_saga(tmp_path, INFO), Path)
    refused(replace(INFO, storyguide="Alex"), "A saga file named Durenmar is already")
    # What a saga deleted by hand left would be taken for the new one's.
    (tmp_path / "Matrix.pictures").mkdir()
    left = "Files an older saga named Matrix left are still"
    refused(replace(INFO, name="Matrix"), left)
    (tmp_path / "Matrix.pictures").rmdir()
    log = tmp_path / "Matrix.armarius-wal"
    log.write_text("Not yet saved.")
    refused(replace(INFO, name="Matrix"), left)
    log.write_text("")  # as reading a saga leaves one
    assert isinstance(make_saga(tmp_path, replace(INFO, name="Matrix")), Path)

    # One that lands there while the new saga is made is no different.
    make = SagaStore.create

    def and_another(path: Path, info: SagaInfo) -> SagaStore:
        (tmp_path / f"{info.name}.armarius").write_text("Not a saga.")
        return make(path, info)

    def no_links(source: Path, target: Path) -> None:
        raise OSError("This drive has no hard links.")

    for name in ("Notes", "Notes without links"):
        monkeypatch.setattr(SagaStore, "create", and_another)
        made = make_saga(tmp_path, replace(INFO, name=name))
        assert isinstance(made, Refused) and f"named {name} is" in made.words
        assert (tmp_path / f"{name}.armarius").read_text() == "Not a saga."
        monkeypatch.setattr(SagaStore, "create", make)
        monkeypatch.setattr(os, "link", no_links)
    assert isinstance(make_saga(tmp_path, replace(INFO, name="Magvillus")), Path)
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
    with pytest.raises(UnreadableSaga):
        SagaStore.create(folder / "Durenmar.armarius", INFO)
    assert not (folder / "Durenmar.armarius").exists()
