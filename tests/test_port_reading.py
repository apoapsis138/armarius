"""Plan Season as it asks for a book to read, and what a sheet says of one that is
being read (DE pp. 378 and 116)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on
from lesson_kit import HALL, HOME, scores
from season_kit import SPRING, plans
from test_reading import (
    HERMIT,
    JULIA,
    LETTERED,
    MARCUS,
    SECRET,
    SUMMA,
    TRACT,
    admit,
    held,
    reads,
)

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, SingleWriter
from armarius.port import Asked, character_sheet
from armarius.port.forms import Answer
from armarius.port.plan_season import DefaultPlanForm, EditSeasonForm, PlanSeasonForm
from armarius.records import SeasonPlan
from armarius.seats import Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer(id="ana", role="player")
RUNS = Viewer(id="sg", role="storyguide")
SUMMER = SeasonYear("Summer", 1220)
OWN = replace(SUMMA, id="own", title="Night", covenant_id=None, character_id="marcus")
#: What Julia is to do with this season.
HERS = SeasonPlan(
    id="hers",
    character_id="julia",
    year=1220,
    season="Spring",
    activity=reads(),
    book_id="summa",
)
PLAN = PlanSeasonForm(character_id="marcus", season=SPRING)
EDIT = EditSeasonForm(character_id="marcus", season=SPRING)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    people = (MARCUS, JULIA, HERMIT)
    return new_saga(tmp_path, HALL, HOME, *people, SUMMA, TRACT, SECRET, OWN, HERS)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def _request(path: Path, form: Any, viewer: Viewer = ANA) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _asked(path: Path, form: Any = PLAN, viewer: Viewer = ANA, **given: Answer):
    asked = _request(path, form, viewer).asked({"activity": "reading"} | given)
    assert isinstance(asked, Asked)
    return asked


def _save(
    writer: SingleWriter, path: Path, form: Any, viewer: Viewer, **given: Answer
) -> None:
    request = _request(path, form, viewer)
    asked = request.asked(given)
    answers = {each.key: each.now for each in asked.questions} | given
    done = writer.submit(request.command(answers)).result(10)
    assert isinstance(done, Applied), done


def _choices(asked: Asked, key: str) -> dict[str, str]:
    (question,) = (each for each in asked.questions if each.key == key)
    return {each.value: each.label for each in question.choices}


def _said(path: Path, viewer: Viewer = ANA, who: str = "marcus") -> dict[str, str]:
    """What This Season says, by its label."""
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, who, CATALOG)
    assert sheet is not None
    (this,) = (each for each in sheet.sections if each.key == "this_season")
    return {each.cells[0]: each.cells[1] for each in this.entries}


def test_plan_season_asks_for_a_book_among_those_they_have(
    writer: SingleWriter, path: Path
):
    asked = _asked(path)
    assert asked.problem == "Book: choose one."
    assert _choices(asked, "book") == {
        "own": "Night (summa, Level 3, Quality 7)",
        "tract": "On Owls (tractatus, Quality 7)",
        "summa": "On Watching (summa, Level 3, Quality 7)",
    }
    (listed,) = asked.tables
    assert [each.cells for each in listed.entries] == [
        ("Night", "Summa", "3", "7", "Their own", "Yes"),
        ("On Owls", "Tractatus", "", "7", "Durenmar library", "Yes"),
        ("On Watching", "Summa", "3", "7", "Durenmar library", "✘ Taken"),
    ]
    asked = _asked(path, book="tract")
    books, gives = asked.tables
    assert books.chosen == "tract"
    assert gives.entries[0].cells[:2] == ("Awareness", "+7 xp")
    _save(writer, path, PLAN, ANA, activity="reading", book="tract")
    assert _said(path)["Book"] == "On Owls"
    assert _said(path)["Would give"] == "Awareness +7 xp"
    # It is no way to spend every season nobody planned.
    (default,) = (
        _request(path, DefaultPlanForm(character_id="marcus"), RUNS).asked({}).questions
    )
    assert "reading" not in {each.key for each in default.listing.entries}


@pytest.mark.parametrize("hidden", [False, True])
def test_a_taken_book_names_its_reader_only_to_who_may_know_them(
    tmp_path: Path, hidden: bool
):
    """The storyguide, who may let them share it, is asked whether to."""
    julia = replace(JULIA, owner="", storyguide_id="sg") if hidden else JULIA
    path = new_saga(tmp_path, HALL, HOME, MARCUS, julia, SUMMA, HERS)
    asked = _asked(path, book="summa")
    named = ("Julia is to read On Watching that season.",)
    assert asked.problem == "Somebody else is to read this copy that season."
    assert asked.tables[0].notes == (() if hidden else named)
    assert "shared" not in {each.key for each in asked.questions}
    # Whoever has it this season doesn't have it the next.
    assert _asked(path, book="summa", season="1220 Summer").problem == ""

    asked = _asked(path, PLAN, RUNS, book="summa")
    assert asked.problem and asked.tables[0].notes == named
    assert asked.questions[-1].key == "shared"
    assert _asked(path, PLAN, RUNS, book="summa", shared=True).problem == ""
    with writer_on(path) as writer:
        admit(writer)
        given: dict[str, Answer] = {"activity": "reading", "book": "summa"}
        _save(writer, path, PLAN, RUNS, **given, shared=True)
        assert plans(path)[0].book_shared
        # It stays so as either of them changes the plan.
        _save(writer, path, EDIT, ANA, place="hall")
        _save(writer, path, EDIT, RUNS, days_away=3)
        assert plans(path)[0].book_shared
        _save(writer, path, EDIT, RUNS, book="summa", shared=True)
    assert _said(path)["Would give"] == "Awareness +7 xp"


def test_two_copies_alike_are_told_apart(tmp_path: Path):
    copy = replace(SUMMA, id="summa2")
    path = new_saga(tmp_path, HALL, HOME, MARCUS, JULIA, SUMMA, copy, HERS)
    asked = _asked(path)
    assert [each.cells[4:] for each in asked.tables[0].entries] == [
        ("Durenmar library, copy 1", "✘ Taken"),
        ("Durenmar library, copy 2", "Yes"),
    ]
    assert [name.rsplit(", ", 1)[1] for name in _choices(asked, "book").values()] == [
        "copy 1",
        "copy 2",
    ]


def test_a_run_shared_in_a_later_season_opens_as_it_was_ruled(tmp_path: Path):
    hers = replace(HERS, season="Summer")
    run = [
        replace(HERS, id=f"m{at}", character_id="marcus", run_id="run", **said)
        for at, said in enumerate(
            ({"season": "Spring"}, {"season": "Summer", "book_shared": True})
        )
    ]
    path = new_saga(tmp_path, HALL, HOME, MARCUS, JULIA, SUMMA, hers, *run)
    form = replace(PLAN, changes=("m0", "m1"))
    asked = _request(path, form, RUNS).asked({})
    assert asked.problem == ""
    assert {each.key: each.now for each in asked.questions}["shared"] is True
    with writer_on(path) as writer:
        admit(writer)
        _save(writer, path, form, RUNS)
        assert [each.book_shared for each in plans(path)] == [False, True]


def test_a_book_the_asker_isnt_shown_is_kept_and_never_named(tmp_path: Path):
    closed = replace(HOME, known=False, storyguide_id="sg")
    book = replace(SUMMA, title="Ashes of Ignis")
    mine = replace(HERS, id="mine", character_id="marcus")
    path = new_saga(tmp_path, HALL, closed, MARCUS, book, OWN, mine)
    asked = _asked(path, EDIT)
    assert asked.problem == ""
    assert _choices(asked, "book")["(kept)"] == "The one they read already"
    assert "Book" not in _said(path) and "Ashes" not in repr(asked)
    assert _said(path)["Would give"] == "Awareness +7 xp"
    assert _said(path, RUNS)["Book"] == "Ashes of Ignis"
    with writer_on(path) as writer:
        admit(writer)
        _save(writer, path, EDIT, ANA, place="hall")
        assert plans(path)[0].book_id == "summa"
    # The same again is a new plan, which they pick a book of their own for.
    again = replace(PLAN, season=SUMMER, repeats=True)
    assert "(kept)" not in _choices(_asked(path, again), "book")
    assert "Ashes" not in repr(_asked(path, again))


def test_wisdom_from_ignorance_asks_what_the_book_teaches_them(tmp_path: Path):
    sufi = replace(
        MARCUS, abilities=scores(), virtues_and_flaws=held("vf_wisdom_from_ignorance")
    )
    useless = replace(OWN, id="useless", title="Scrawls", quality=0)
    path = new_saga(tmp_path, HALL, HOME, sufi, SUMMA, OWN, useless)
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, ANA, "marcus", CATALOG)
    assert sheet is not None
    (books,) = (each for each in sheet.sections if each.key == "books")
    told, empty = (each.details for each in books.entries)
    assert told is not None and empty is not None
    assert "Would give" not in {each.label for each in empty.facts}
    (gives,) = (each.value for each in told.facts if each.label == "Would give")
    assert "7 experience in Theology: Islam" in gives and "Awareness" not in gives
    made, nothing = (each.breakdown for each in books.entries)
    assert nothing is None
    assert made and [each.label for each in made.terms] == ["Book's Quality"]
    asked = _asked(path, book="summa")
    assert "Theology: Islam" in _choices(asked, "instead").values()
    picked = next(
        key for key, name in _choices(asked, "instead").items() if "Islam" in name
    )
    asked = _asked(path, book="summa", instead=picked)
    assert asked.problem == ""
    assert asked.tables[1].entries[0].cells[:2] == ("Theology: Islam", "+7 xp")


def test_who_has_no_book_is_told_so(tmp_path: Path):
    path = new_saga(tmp_path, HALL, HOME, replace(MARCUS, abilities=LETTERED))
    asked = _asked(path)
    assert asked.problem == "They have no book to read."
    assert asked.tables[0].empty == asked.problem and not asked.tables[0].entries


def test_what_a_books_author_has_is_named_only_to_who_may_read_them(tmp_path: Path):
    """Even its page would say which Flaw it is, and a signed book tells no more."""
    flawed = held("vf_incomprehensible")
    hidden = replace(HERMIT, virtues_and_flaws=flawed)
    known = replace(JULIA, virtues_and_flaws=flawed)
    signed = replace(OWN, author="Tytalus", author_id="hermit")
    hers = replace(OWN, id="hers", title="Owls", author="Julia", author_id="julia")
    path = new_saga(tmp_path, HALL, HOME, MARCUS, hidden, known, signed, hers)

    def lines(viewer: Viewer, title: str) -> list[tuple[str, int]]:
        with SagaReader.open(path) as saga:
            sheet = character_sheet(saga, viewer, "marcus", CATALOG)
        assert sheet is not None
        (books,) = (each for each in sheet.sections if each.key == "books")
        (row,) = (each for each in books.entries if each.cells[0] == title)
        assert row.breakdown
        if viewer == ANA and title == "Night":
            assert "ncomprehensible" not in repr(row) and "134" not in repr(row)
        return [(each.label, each.amount) for each in row.breakdown.terms]

    quality = ("Book's Quality", 7)
    assert lines(ANA, "Night") == [quality, ("Hard to learn from", -4)]
    assert lines(RUNS, "Night") == [quality, ("Incomprehensible", -4)]
    other = Viewer("other", "storyguide")
    assert lines(other, "Night") == [quality, ("Hard to learn from", -4)]
    assert lines(ANA, "Owls") == [quality, ("Incomprehensible", -4)]


def test_a_plan_to_read_a_book_since_given_away_keeps_nobody_from_it(
    tmp_path: Path,
):
    """Nor tells its new reader that somebody hidden had planned to."""
    was = replace(HERS, character_id="hermit", book_id="own")
    path = new_saga(tmp_path, HALL, HOME, MARCUS, HERMIT, OWN, was)
    asked = _asked(path, book="own")
    assert asked.problem == ""
    assert asked.tables[0].entries[0].cells[-1] == "Yes"
