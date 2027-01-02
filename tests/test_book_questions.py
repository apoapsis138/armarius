"""What one who writes or copies a book is asked on Plan Season, and what its
player is never told of a book they can't read (DE pp. 376, 379-381)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on
from lesson_kit import (
    HALL,
    HOME,
    LATIN,
    OCCITAN,
    SG,
    STORYGUIDE,
    a_saga,
    admit,
    agreed,
    change,
    done,
    person,
    planning_for,
    request,
    rows,
    scores,
    table,
)
from season_kit import SPRING, advance, planning, plans

from armarius.calendarium import next_season
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    DeleteBook,
    Desk,
    EditBook,
    RecordsRead,
    SeasonRuling,
    SingleWriter,
    UndoAdvance,
)
from armarius.port import Asked, planned_seasons
from armarius.port.forms import Question
from armarius.port.plan_season import EditSeasonForm
from armarius.records import (
    Activity,
    ActivityName,
    ArtXp,
    Book,
    BookWork,
    Chosen,
    NewBook,
    PlanSubject,
    TakenEntry,
)
from armarius.seats import TABLE, Viewer, readable, seat_view
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
SUMMER = next_season(SPRING)
CREO = PlanSubject(art="creo")
LETTERS = scores(dead_language=5, artes_liberales=1, magic_theory=1)
#: With a score of 10 in Creo.
LEANDRO = person(
    "leandro",
    "Leandro",
    type="magus",
    gifted=True,
    owner="ana",
    covenant_id="home",
    communication=-1,
    abilities=LETTERS,
    arts=(ArtXp(art="creo", xp=55),),
)
SUMMA = Book(
    id="summa",
    title="On Creo",
    kind="summa",
    subject=CREO,
    quality=11,
    level=10,
    language="Latin",
    covenant_id="home",
)
SEEDS = replace(SUMMA, id="seeds", title="Seeds", kind="tractatus", level=None)
FLAME = replace(SEEDS, id="flame", title="On Flame", quality=10)
SECRET = replace(SUMMA, id="secret", title="Hidden", covenant_id="veiled")
VEILED = replace(HOME, id="veiled", name="Val-Negra", known=False, storyguide_id="sg")
WRITE, COPY = {"activity": "writing"}, {"activity": "copying"}
FORM = {"about": "creo", "title": "On Making"}


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, HALL, HOME, LEANDRO, SUMMA, SEEDS, FLAME)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def asked_of(asked: Asked, key: str) -> Question:
    return next(each for each in asked.questions if each.key == key)


def labels(asked: Asked) -> list[str]:
    return [each.label for each in asked.questions]


def choices(asked: Asked, key: str) -> list[str]:
    return [each.label for each in asked_of(asked, key).choices]


def form_of(path: Path, **said: Any) -> Any:
    return request(path, planning_for("leandro", **said))


def turn(writer: SingleWriter, path: Path) -> None:
    assert isinstance(advance(writer, path), Applied)


def test_a_summa_is_begun_and_gone_on_with(path: Path, writer: SingleWriter):
    form = form_of(path)
    untitled = form.asked(WRITE | {"about": "creo"})
    assert untitled.problem == "Say what it is called."
    assert rows(untitled, "the_work") == [("5", "0", "5", "2")]
    asked = form.asked(WRITE | FORM)
    assert labels(asked) == [
        "Season",
        "Activity",
        "Write a",
        "On",
        "Level",
        "Title",
        "Your Exposure in",
        "…and in",
        "Place",
        "For",
    ]
    assert asked_of(asked, "level").note == "Up to half your score."
    assert table(asked, "the_work").title == "The work"
    assert rows(asked, "would_give")[0][:2] == (
        "Dead Language: Latin (your Exposure)",
        "+2 xp",
    )
    too_high = form.asked(WRITE | FORM | {"level": 6})
    assert "Level 5 at most" in too_high.problem
    done(writer, agreed(form, **WRITE, **FORM))
    turn(writer, path)

    again = form_of(path, repeats=True)
    asked = again.asked({})
    assert labels(asked)[:4] == ["Season", "Activity", "Book", "Your Exposure in"]
    assert choices(asked, "book") == [
        "Go on with On Making (summa, Level 5)",
        "(a new book)",
    ]
    assert rows(asked, "the_work") == [("5", "4", "5", "1")]
    done(writer, agreed(again))
    turn(writer, path)
    with_none = form_of(path, repeats=True).asked({})
    assert "Book" not in labels(with_none)
    assert asked_of(with_none, "title").now == ""


def test_a_run_until_done_keeps_its_length_however_it_is_edited(
    path: Path, writer: SingleWriter
):
    done(writer, agreed(form_of(path), **WRITE, **FORM, **{"for": "until"}))
    first = plans(path, "leandro")
    assert len(first) == 2 and all(e.work and e.work.until_done for e in first)
    edits = EditSeasonForm(character_id="leandro", season=SPRING)
    which = request(path, edits)
    for how, offered in (
        ("once", ["This season only"]),
        ("rest", ["Until done"]),
    ):
        form = request(path, which.command({"which": how}))
        assert choices(form.asked({}), "for") == offered
        done(writer, agreed(form, second="ab_magic_theory"))
        held = plans(path, "leandro")
        assert all(each.work and each.work.until_done for each in held)
        assert held[0].run_id == held[1].run_id
        assert held[0].work and len(held[0].work.exposure) == 2
    # With the season between them free, the two left are still of the one run.
    done(writer, planning(path, SG, SPRING, None, "leandro", later=True))
    done(writer, agreed(form_of(path), **WRITE, **FORM, **{"for": "several"}, times=3))
    done(writer, planning(path, SG, SUMMER, None, "leandro"))
    alone = request(path, request(path, edits).command({"which": "once"}))
    assert choices(alone.asked({}), "for") == ["This season only"]
    done(writer, agreed(alone))


def test_a_tractatus_takes_one_season(path: Path, writer: SingleWriter):
    form = form_of(path)
    said = WRITE | FORM | {"kind": "tractatus"}
    asked = form.asked(said)
    assert "Level" not in labels(asked)
    assert choices(asked, "for") == ["This season only"]
    assert table(asked, "the_work").columns == ("Quality", "Seasons left")
    done(writer, agreed(form, **said))
    turn(writer, path)
    assert "with this title already" in form_of(path).asked(said).problem
    again = form_of(path, repeats=True).asked({})
    assert asked_of(again, "about").now == "creo"
    assert asked_of(again, "title").now == ""


@pytest.mark.parametrize("name", ["writing", "copying"])
def test_a_tractatus_cut_short_is_gone_on_with(
    path: Path, writer: SingleWriter, name: ActivityName
):
    """However often it was planned, one book comes of it (DE p. 379)."""
    title, quality = "Seeds", "11"
    doing: dict[str, Any] = {"work": BookWork(exposure=(LATIN,))}
    if name == "writing":
        title, quality = "On Making", "5"
        new = NewBook(title=title, kind="tractatus", subject=CREO, language="Latin")
        doing = {"work": BookWork(exposure=(LATIN,), begins=new)}
        # The same title to the rules, which take no heed of capitals.
        again = replace(doing["work"], begins=replace(new, title="on making"))
        later = planning(path, SG, SUMMER, Activity(name=name), "leandro", work=again)
        done(writer, later)
    else:
        doing["source_ids"] = ("seeds",)
    away = SeasonRuling(days_away=30)
    spring = planning(path, SG, SPRING, Activity(name=name), "leandro", **doing)
    done(writer, replace(spring, ruling=away))
    edits = EditSeasonForm(character_id="leandro", season=SPRING)
    short = request(path, edits, STORYGUIDE).asked({})
    assert rows(short, "the_work") == [(quality, "0", "3", "2")]
    planned = plans(path, "leandro")
    turn(writer, path)
    done(writer, UndoAdvance(actor=Desk()))
    assert (_held(path), plans(path, "leandro")) == ([], planned)
    turn(writer, path)
    (begun,) = _held(path)
    assert (begun.title, begun.points, begun.level) == (title, 2, None)
    _assert_only_its_makers(path, begun)
    if name == "writing":
        edits = EditSeasonForm(character_id="leandro", season=SUMMER)
        asked = request(path, edits).asked({})
    else:
        form = form_of(path)
        asked = form.asked(COPY)
        assert choices(asked, "book")[0] == "Go on with Seeds (tractatus)"
        assert "Until done" in choices(asked, "for")
        twice = BookWork(exposure=(LATIN,), goes_on=True, quickly=True)
        doing = {"work": twice, "source_ids": ("seeds",) * 2, "making_id": begun.id}
        both = planning(path, SG, SUMMER, Activity(name=name), "leandro", **doing)
        assert_refused_unchanged(writer, path, both, match="is of another book")
        done(writer, agreed(form, **COPY, **{"for": "until"}))
    assert rows(asked, "the_work") == [(quality, "2", "3", "1")]
    turn(writer, path)
    (book,) = _held(path)
    assert (book.id, book.points, book.maker_id) == (begun.id, None, None)
    assert [each.making_id for each in plans(path, "leandro")] == [book.id] * 2
    with SagaReader.open(path) as saga:
        told = " ".join(each.words for each in saga.diary())
    assert f"{title} has 2 of the 3 points it takes." in told
    assert "They finished" in told


def test_a_tractatus_finished_leaves_a_later_plan_to_write_it(
    path: Path, writer: SingleWriter
):
    """It says why nothing comes of it (DE p. 379)."""
    new = NewBook(title="Seed", kind="tractatus", subject=CREO, language="Latin")
    work = BookWork(exposure=(LATIN,), begins=new)
    for season in (SUMMER, SPRING):
        writes = Activity(name="writing")
        done(writer, planning(path, SG, season, writes, "leandro", work=work))
    (_, later) = plans(path, "leandro")
    turn(writer, path)
    (book,) = _held(path)
    assert book.points is None
    assert plans(path, "leandro")[1] == later
    with SagaReader.open(path) as saga:
        shown = planned_seasons(saga, STORYGUIDE, "leandro", CATALOG) or ()
    assert shown[1].problem.startswith("They write a tractatus with this title")


def test_three_tractatus_are_copied_at_once(path: Path, writer: SingleWriter):
    form = form_of(path)
    slow = form.asked(COPY | {"book": "seeds"})
    assert labels(slow)[2:5] == ["Book", "Copy it", "Your Exposure in"]
    said = COPY | {"book": "seeds", "how": "quickly", "book_2": "seeds"}
    asked = form.asked(said | {"book_3": "flame"})
    assert labels(asked)[2:7] == ["Book", "Copy it", "…and", "…and", "Your Exposure in"]
    assert "On Creo (summa, Level 10)" not in choices(asked, "book_2")
    assert rows(asked, "the_work") == [
        ("Seeds", "10", "1"),
        ("Seeds", "10", "1"),
        ("On Flame", "9", "1"),
    ]
    done(writer, agreed(form, **said, book_3="flame"))
    (plan,) = plans(path, "leandro")
    assert plan.source_ids == ("seeds", "seeds", "flame")
    opened = request(path, EditSeasonForm(character_id="leandro", season=SPRING))
    assert rows(opened.asked({}), "the_work") == rows(asked, "the_work")
    done(writer, agreed(opened))
    assert plans(path, "leandro") == [plan]


def test_a_copy_is_gone_on_with(path: Path, writer: SingleWriter):
    form = form_of(path)
    asked = form.asked(COPY | {"book": "summa"})
    assert rows(asked, "the_work") == [("11", "0", "10", "2")]
    done(writer, agreed(form, **COPY, book="summa"))
    turn(writer, path)
    again = form_of(path)
    asked = again.asked(COPY)
    assert choices(asked, "book")[0] == "Go on with On Creo (summa, Level 10)"
    assert rows(asked, "the_work") == [("11", "6", "10", "1")]
    done(writer, agreed(again, **COPY))
    (_, plan) = plans(path, "leandro")
    assert plan.work and plan.work.goes_on and plan.source_ids == ("summa",)
    # Either is called something else, and then the original is gone.
    (copy,) = [each for each in _held(path) if each.is_copy]
    _edit(writer, path, copy, title="My Creo")
    edits = EditSeasonForm(character_id="leandro", season=SUMMER)
    opened = request(path, edits).asked({})
    assert not opened.problem and rows(opened, "the_work") == rows(asked, "the_work")
    read = _read(path, "summa")
    done(writer, DeleteBook(actor=SG, read=read, book_id="summa"))
    gone = request(path, edits, STORYGUIDE).asked({})
    assert gone.problem == "They don't have the book that this is a copy of."
    assert "The one they copy already" not in choices(gone, "book")


def _held(path: Path) -> list[Book]:
    with SagaReader.open(path) as saga:
        return [each.record for each in saga.books(character_id="leandro")]


def _assert_only_its_makers(path: Path, book: Book) -> None:
    with SagaReader.open(path) as saga:
        for other in (Viewer("ben", "player"), TABLE):
            assert book.id not in str(seat_view(saga, other))
            assert book not in readable(saga, Book, other)
        assert book in readable(saga, Book, Viewer("ana", "player"))


def _read(path: Path, id: str) -> RecordsRead:
    with SagaReader.open(path) as saga:
        return RecordsRead(dict(saga.versions([id])))


def _edit(writer: SingleWriter, path: Path, book: Book, **to: Any) -> None:
    now = replace(book, **to)
    asked = EditBook(
        actor=SG,
        read=_read(path, book.id),
        book_id=book.id,
        holder_id=now.holder_id,
        title=now.title,
        kind=now.kind,
        subject=now.subject,
        quality=now.quality,
        level=now.level,
        language=now.language,
        author=now.author,
    )
    done(writer, asked)


def test_a_copy_that_would_be_corrupted_is_warned_of(path: Path, writer: SingleWriter):
    poor = scores(dead_language=2, artes_liberales=1)
    change(writer, path, "leandro", abilities=poor)
    asked = form_of(path).asked(COPY | {"book": "summa"})
    assert asked.advice == (
        "☞ Their copy of On Creo will be corrupted, so nobody can learn from it. "
        "They need a score of 3 in Latin and 1 in Magic Theory."
    )
    assert not asked.problem


def test_who_writes_no_latin_is_told_what_they_write_in(tmp_path: Path):
    singer = person(
        "singer", "Aude", owner="ana", abilities=scores(artes_liberales=1, awareness=4)
    )
    form = request(a_saga(tmp_path, singer), planning_for("singer"))
    said = WRITE | {"about": "ab_awareness", "title": "Keeping Watch"}
    asked = form.asked(said)
    assert asked.advice == "☞ It will be written in Occitan."
    command = agreed(form, **said)
    assert command.work.begins.language == "Occitan"
    assert command.work.exposure == (OCCITAN,)


def test_academic_concentration_asks_whose_subject_it_is(tmp_path: Path):
    logic = TakenEntry(
        id="vf_academic_concentration",
        copy_id="a",
        choices=(Chosen(blank="subject", value="logic"),),
    )
    learned = scores(dead_language=5, artes_liberales=3)
    who = replace(LEANDRO, abilities=learned, virtues_and_flaws=(logic,))
    form = form_of(new_saga(tmp_path, HALL, HOME, who))
    said = WRITE | {"about": "ab_artes_liberales", "title": "On Logic", "level": 2}
    other = form.asked(said)
    (asked,) = [each for each in other.questions if each.kind == "yes_no"]
    assert asked.note == "Leandro writes best in that."
    assert "a score of 2 they" in other.problem
    poorer = replace(who, abilities=scores(dead_language=5, artes_liberales=2))
    (tmp_path / "poorer").mkdir()
    short = form_of(new_saga(tmp_path / "poorer", HALL, HOME, poorer))
    unread = short.asked({key: each for key, each in said.items() if key != "level"})
    assert "They need a score of 2 in" in unread.problem
    command = agreed(form, **said, **{asked.key: True})
    assert command.work.begins.in_their_subject is True


def test_a_copy_of_a_hidden_book_tells_its_player_nothing(tmp_path: Path):
    scribe = replace(LEANDRO, covenant_id="veiled")
    hermit = person("hermit", "Tytalus", storyguide_id="sg")
    path = new_saga(tmp_path, HALL, VEILED, scribe, hermit, SECRET)
    with writer_on(path) as writer:
        admit(writer)
        copies = BookWork(exposure=(LATIN,), until_done=True)
        plan = planning(
            path,
            SG,
            activity=Activity(name="copying"),
            who="leandro",
            work=copies,
            source_ids=("secret",),
        )
        done(writer, plan)
        before = plans(path, "leandro")
        fresh = request(path, planning_for("leandro", season=next_season(SUMMER)))
        none = fresh.asked(COPY)
        assert none.problem == "They have no book to copy."
        edits = EditSeasonForm(character_id="leandro", season=SPRING)
        form = request(path, request(path, edits).command({"which": "once"}))
        asked = form.asked({})
        assert choices(asked, "book") == ["The one they copy already"]
        assert all(each.key != "the_work" for each in asked.tables)
        assert "Hidden" not in repr(asked) and "Val-Negra" not in repr(asked)
        done(writer, agreed(form))
        assert plans(path, "leandro") == before
        shown = request(path, edits, STORYGUIDE)
        shown = request(path, shown.command({"which": "once"}), STORYGUIDE)
        assert "Hidden (summa, Level 10)" in choices(shown.asked({}), "book")
        # Theirs no longer, or gone, it is still the one their player isn't told of.
        _edit(writer, path, SECRET, covenant_id=None, character_id="hermit")
        for gone in (False, True):
            if gone:
                read = _read(path, "secret")
                done(writer, DeleteBook(actor=SG, read=read, book_id="secret"))
            form = request(path, request(path, edits).command({"which": "once"}))
            told = form.asked({})
            assert told.questions == asked.questions
            assert told.problem == "The book can't be copied as planned."
