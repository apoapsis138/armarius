"""Making a new saga: what it is asked for, the file it is given in the save folder, and that no file
already there is written over."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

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


def nothing_seen(_path: Path) -> None:
    """The store looks, and there is no file there yet."""


def test_a_file_already_there_is_left_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    taken = make_saga(tmp_path, INFO)
    assert isinstance(taken, Path)
    before = taken.read_bytes()

    refused = make_saga(tmp_path, replace(INFO, year=1300))

    words = "A saga file named Durenmar is already in the save folder. "
    assert refused == Refused("invalid", words + "Give this saga another name.")
    assert taken.read_bytes() == before

    # One that lands there after the store has looked is no different.
    notes = tmp_path / "Notes.armarius"
    notes.write_text("Not a saga.")
    monkeypatch.setattr("armarius.store.writer.check_free", nothing_seen)
    with pytest.raises(FileExistsError):
        SagaStore.create(notes, INFO)
    assert notes.read_text() == "Not a saga."
