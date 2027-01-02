"""Books at the port: what a sheet lists of the books someone has, what each form
asks, and what its answers change.

Ars Magica Fifth Edition: Definitive Edition pp. 378-380.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on
from seat_permissions_kit import ANAS, BENS, KNOWN, OPEN, UNSEEN, outcome
from sources_kit import answer

from armarius.catalog import load_definitive_edition
from armarius.commands import SingleWriter
from armarius.commands.books import KEEPS_HOLDER
from armarius.port import SectionView, character_sheet
from armarius.port.books import (
    AddBookForm,
    DeleteBookForm,
    EditBookForm,
    GiveBookForm,
)
from armarius.port.forms import ActForm, Answer, FormRequest
from armarius.records import Book, PlanSubject
from armarius.seats import Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer(id="ana", role="player")
BEN = Viewer(id="ben", role="player")
#: Whoever runs the covenants and the hidden one.
RUNS = Viewer(id="sg", role="storyguide")
FIRE = Book(
    id="fire",
    title="Of Fire",
    kind="summa",
    subject=PlanSubject(art="ignem"),
    quality=9,
    level=12,
    language="Latin",
    author="Bonisagus",
    character_id="anas",
)
FORCES = replace(
    FIRE,
    id="forces",
    title="of Forms and Forces",
    kind="tractatus",
    subject=PlanSubject(ability_id="ab_magic_theory"),
    quality=8,
    level=None,
    author="",
    corrupted=True,
)
#: Being written by Ben's character, for Ana's to have.
DRAFT = replace(FIRE, id="draft", title="Sparks", maker_id="bens", points=3)
ROWS = [
    ("Of Fire", "Summa", "Ignem", "12", "9", "Latin", "Bonisagus", ""),
    (
        "of Forms and Forces",
        "Tractatus",
        "Magic Theory",
        "",
        "8",
        "Latin",
        "Unknown",
        "✘ Corrupted",
    ),
]


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    ana = replace(ANAS, known=True, covenant_id=None)
    people = (ana, replace(BENS, known=True), OPEN, UNSEEN)
    return new_saga(tmp_path, KNOWN, *people, FORCES, FIRE, DRAFT)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("sg", "storyguide")
        yield single


def _listed(path: Path, viewer: Viewer, *, for_players: bool = False) -> SectionView:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, "anas", CATALOG, for_players=for_players)
    assert sheet is not None
    return next(each for each in sheet.sections if each.key == "books")


def _asked(path: Path, form: ActForm, viewer: Viewer = ANA) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _command(request: FormRequest, **given: Answer) -> Any:
    rest = {each.key: each.now for each in request.asked(given).questions}
    return request.command(rest | given)


def _books(path: Path) -> dict[str, Book]:
    with SagaReader.open(path) as saga:
        return {each.record.title: each.record for each in saga.find(Book)}


def test_a_sheet_lists_the_books_they_have_by_title(path: Path):
    hers = _listed(path, ANA)
    assert [each.cells for each in hers.entries] == ROWS
    assert [each.label for each in hers.acts] == ["Add Book"]
    offered = ["Edit", "Delete", "Give to…"]
    assert all([a.label for a in e.acts] == offered for e in hers.entries)
    told = hers.entries[1].details
    assert told and [each.words for each in told.remarks] == [
        "Corrupted, so nobody can learn from it."
    ]
    assert "Level" not in [each.label for each in told.facts]


def test_a_book_being_written_is_listed_for_its_author_and_the_storyguide(path: Path):
    """And never in what the players see of the sheet."""
    for viewer in (BEN, RUNS):
        listed = _listed(path, viewer)
        assert [each.key for each in listed.entries] == ["fire", "forces", "draft"]
    players = _listed(path, RUNS, for_players=True)
    assert [each.cells for each in players.entries] == ROWS
    theirs = _listed(path, BEN)
    assert not theirs.acts and not any(each.acts for each in theirs.entries)


def test_a_book_being_written_keeps_its_author_in_the_form(path: Path):
    form = EditBookForm(character_id="anas", book_id="draft")
    request = _asked(path, form, RUNS)
    assert request.asked({}).problem == ""
    assert "keeps its author" in request.asked({"author": "Another"}).problem
    for other in ({"kind": "tractatus"}, {"level": 2}, {"language": "Greek"}):
        assert "keeps its kind" in request.asked(other).problem


def test_a_form_asks_a_level_of_a_summa_alone_and_says_what_is_missing(path: Path):
    request = _asked(path, AddBookForm(character_id="anas"))
    assert [each.label for each in request.asked().questions] == [
        "Title",
        "Kind",
        "Subject",
        "Level",
        "Quality",
        "Language",
        "Author",
        "Held by",
        "Corrupted",
    ]
    tract = request.asked({"kind": "tractatus"})
    assert "Level" not in [each.label for each in tract.questions]
    assert request.asked().problem == "Say what it is called."
    for given in ({"level": 0}, {"quality": 1000}):
        said = request.asked({"title": "A", "subject": "ignem"} | given)
        assert "must" in said.problem or "from" in said.problem, said.problem


@pytest.mark.parametrize(
    ("viewer", "holders"),
    [(ANA, ["anas"]), (RUNS, ["anas", "bens", "known", "open", "unseen"])],
)
def test_a_book_is_held_by_someone_whose_books_the_asker_changes(
    path: Path, viewer: Viewer, holders: list[str]
):
    request = _asked(path, AddBookForm(character_id="anas"), viewer)
    offered = next(e for e in request.asked().questions if e.key == "holder")
    assert sorted(each.value for each in offered.choices) == holders


def test_books_are_added_changed_handed_on_and_deleted(
    writer: SingleWriter, path: Path
):
    add = _asked(path, AddBookForm(character_id="anas"))
    given: dict[str, Answer] = {
        "title": " Of  Lands ",
        "kind": "tractatus",
        "subject": "ab_area_lore",
        "subject:ab_area_lore": "Provence",
        "quality": 7,
    }
    assert add.asked(given | {"subject:ab_area_lore": ""}).problem
    assert outcome(answer(writer, _command(add, **given))) == "applied"
    made = _books(path)["Of Lands"]
    assert made.subject == PlanSubject(ability_id="ab_area_lore", detail="Provence")
    assert (made.character_id, made.level, made.author) == ("anas", None, "")

    edit = _asked(path, EditBookForm(character_id="anas", book_id=made.id), RUNS)
    hand_on = _command(edit, holder="known")
    assert outcome(answer(writer, hand_on)) == "applied"
    assert _books(path)["Of Lands"] == replace(
        made, character_id=None, covenant_id="known"
    )
    assert_refused_unchanged(writer, path, hand_on)

    delete = _asked(path, DeleteBookForm(character_id="anas", book_id="fire"))
    assert delete.asked().says == "Delete Of Fire?"
    assert outcome(answer(writer, _command(delete))) == "applied"
    assert "Of Fire" not in _books(path)


def test_a_book_is_given_to_someone_the_asker_knows_of(
    writer: SingleWriter, path: Path
):
    form = GiveBookForm(character_id="anas", book_id="fire")
    for viewer, known in ((ANA, {"bens", "open"}), (RUNS, {"bens", "open", "unseen"})):
        (to,) = _asked(path, form, viewer).asked().questions
        assert {each.value for each in to.choices} == known
    gift = _command(_asked(path, form), to="bens")
    assert outcome(answer(writer, gift)) == "applied"
    assert _books(path)["Of Fire"] == replace(FIRE, character_id="bens")
    assert_refused_unchanged(writer, path, gift)


def test_a_book_being_written_and_one_of_somebody_in_creation_arent_given(
    path: Path, tmp_path: Path
):
    draft = next(each for each in _listed(path, RUNS).entries if each.key == "draft")
    assert draft.acts[-1].why_not == KEEPS_HOLDER
    form = GiveBookForm(character_id="anas", book_id="draft")
    assert _asked(path, form, RUNS) is None

    made = replace(ANAS, known=True, covenant_id=None, play_state="In Creation")
    (other := tmp_path / "other").mkdir()
    path = new_saga(other, KNOWN, made, BENS, FIRE)
    listed = _listed(path, ANA)
    assert listed.entry_acts == ("Edit", "Delete")
    assert "Give to…" not in [each.label for each in listed.entries[0].acts]
    assert _asked(path, replace(form, book_id="fire")) is None


def test_nobody_else_is_asked_about_a_book(path: Path):
    for form in (EditBookForm, DeleteBookForm, GiveBookForm):
        for who, book, viewer in (
            ("anas", "fire", BEN),
            ("anas", "draft", ANA),
            ("bens", "fire", RUNS),
            ("anas", "gone", RUNS),
        ):
            assert _asked(path, form(character_id=who, book_id=book), viewer) is None
    assert _asked(path, AddBookForm(character_id="anas"), BEN) is None
