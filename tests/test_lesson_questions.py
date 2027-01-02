"""Lessons on Plan Season: the tables a student picks a lesson or a teacher from,
and both planned at once (DE pp. 377-378)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import writer_on
from lesson_kit import (
    AWARENESS,
    BEN,
    JULIA,
    MARCUS,
    OTTO,
    SG,
    STORYGUIDE,
    VEILED,
    a_saga,
    admit,
    agreed,
    change,
    done,
    give,
    join,
    person,
    planning_for,
    request,
    rows,
    scores,
    table,
    teaching,
    trained,
    training,
)
from season_kit import SPRING, planning, plans

from armarius.calendarium import SeasonYear
from armarius.commands import Reveal, SingleWriter
from armarius.port import Asked
from armarius.port.plan_season import EditSeasonForm
from armarius.port.reveals import Exposed, told_by_lessons
from armarius.records import PlanSubject
from armarius.store import SagaReader

SUMMER = SeasonYear("Summer", 1220)
#: Whom Ana plays too.
IDA = person("ida", "Ida", owner="ana")
JOIN_OTTO = "join taught otto ab_awareness"
BRAWL = PlanSubject(ability_id="ab_brawl")
PLAN_IDA = "plan taught ida ab_awareness"


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return a_saga(tmp_path, MARCUS, JULIA, OTTO, VEILED, IDA)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


@pytest.mark.parametrize("season", ["1220 Spring", "1220 Summer"])
def test_a_teacher_the_viewer_cant_read_is_in_neither_table(
    path: Path, writer: SingleWriter, season: str
):
    """Nor is a lesson somewhere they can't, and nothing says any is left out."""

    def told() -> list[Asked]:
        form = request(path, planning_for())
        given = {"season": season, "activity": "taught"}
        return [form.asked(given | {"about": x}) for x in ("any", "ab_awareness")]

    before = told()
    assert "Otto" in repr(before)
    give(writer, path, "veiled", place_id="crypt")
    assert told() == before
    give(writer, path, place_id="crypt")
    last = request(path, planning_for()).asked({"activity": "taught"})
    assert rows(last, "lessons") == rows(last, "could_teach") == []
    for secret in ("Tytalus", "veiled", "crypt", "Crypt"):
        assert secret not in repr(told())


def test_a_student_put_in_a_hidden_lesson_keeps_it_and_learns_only_a_name(
    path: Path, writer: SingleWriter
):
    give(writer, path, "veiled", place_id="crypt")
    join(writer, path, actor=SG, teacher_id="veiled")
    form = request(path, EditSeasonForm(character_id="marcus", season=SPRING))
    asked = form.asked({})
    assert rows(asked, "lessons") == [("Tytalus",)]
    assert table(asked, "lessons").chosen
    said = repr(asked)
    for secret in ("veiled", "crypt", "Crypt"):
        assert secret not in said
    # How long it lasts would tell how long a teacher they don't know of goes on.
    (length,) = [each for each in asked.questions if each.key == "for"]
    assert length.values == {"once", "several"}


def test_a_run_that_goes_somewhere_hidden_later_is_told_of_as_one_that_is(
    path: Path, writer: SingleWriter
):
    change(writer, path, "marcus", abilities=scores(awareness=1))
    give(writer, path, place_id="library")
    give(writer, path, season=SUMMER, place_id="crypt")
    join(writer, path, actor=SG, until=3)
    first, second = plans(path)
    assert (first.place_id, second.place_id) == ("library", "crypt")
    whole = request(
        path,
        planning_for(season=SPRING, changes=(first.id, second.id)),
    )
    asked = whole.asked({})
    assert rows(asked, "lessons")[0] == ("Otto",)
    assert "rypt" not in repr(asked)
    # It keeps its goal, which the asker may not set anew.
    (length,) = [each for each in asked.questions if each.key == "for"]
    assert length.values == {"rest"}
    done(writer, agreed(whole))
    assert [each.goal for each in plans(path)] == [3, 3]


def test_a_teacher_with_no_place_said_is_judged_where_they_would_be(
    path: Path, writer: SingleWriter
):
    """Their covenant's Place, where a student is left from a lesson they gave
    there before."""
    change(writer, path, "veiled", covenant_id="home")
    give(writer, path, "veiled", place_id="hall")
    join(writer, path, "julia", SG, teacher_id="veiled")
    done(writer, planning(path, SG, who="veiled", activity=None))
    with SagaReader.open(path) as saga:
        assert [x.player_id for x in saga.disclosures()] == ["ben"]
    form = request(path, planning_for("ida"), STORYGUIDE)
    said = {"activity": "taught", "lesson": "plan taught veiled ab_awareness"}
    asked = form.asked(said)
    assert "(unsaid)" in {each.now for each in asked.questions}
    assert "Ida's player will know Tytalus by name" in asked.advice
    assert rows(asked, "could_teach")


def test_a_student_joins_a_lesson_from_the_table(path: Path, writer: SingleWriter):
    give(writer, path, place_id="library")
    form = request(path, planning_for())
    asked = form.asked({"activity": "taught"})
    assert rows(asked, "lessons") == [
        ("Otto", "Awareness", "+10 xp", "5", "A Library"),
    ]
    assert asked.problem == "Lesson: choose one."
    done(writer, agreed(form, activity="taught", lesson=JOIN_OTTO))
    plan = plans(path)[0]
    assert (plan.teacher_id, plan.place_id) == ("otto", "library")

    # Changing it opens on it, and the same again joins them to the next one.
    changed = request(path, EditSeasonForm(character_id="marcus", season=SPRING))
    opened = changed.asked({})
    assert table(opened, "lessons").chosen == JOIN_OTTO
    assert not opened.problem and not opened.advice
    done(writer, agreed(changed))
    assert plans(path) == [plan]
    give(writer, path, season=SUMMER, place_id="library")
    again = request(path, planning_for(season=SUMMER, repeats=True))
    # Anything else in its place isn't where that teacher was.
    instead = again.asked({"activity": "exposure"})
    assert [e.now for e in instead.questions if e.key == "place"] == ["hall"]
    done(writer, agreed(again))
    assert plans(path)[1].teacher_id == "otto"


def test_a_subject_narrows_both_tables(path: Path, writer: SingleWriter):
    change(writer, path, "ida", abilities=scores(awareness=4, brawl=4))
    change(writer, path, "julia", abilities=scores(brawl=5, teaching=1))
    give(writer, path)
    give(writer, path, "julia", activity=teaching(BRAWL))
    form = request(path, planning_for())
    everything = form.asked({"activity": "taught"})
    narrowed = form.asked({"activity": "taught", "about": "ab_brawl"})
    for key in ("lessons", "could_teach"):
        listed = rows(everything, key)
        assert {each[1] for each in listed} == {"Awareness", "Brawl"}
        assert rows(narrowed, key) == [each for each in listed if each[1] == "Brawl"]


def test_the_tables_go_by_the_days_away_ruled_on_the_form(
    path: Path, writer: SingleWriter
):
    give(writer, path)
    form = request(path, planning_for(), STORYGUIDE)
    said = {"activity": "taught", "lesson": JOIN_OTTO, "days_away": 60}
    (row,) = rows(form.asked(said), "lessons")
    (gains,) = rows(form.asked(said), "would_give")
    assert row[2] == gains[1] != "+10 xp"
    # More than a season has is said to be wrong, and hides nothing.
    wrong = form.asked({**said, "days_away": 999})
    assert rows(wrong, "lessons") and "lesson" not in (wrong.problem or "lesson")


def test_a_lesson_a_student_is_left_over_from_is_full_only_where_it_was(
    path: Path, writer: SingleWriter
):
    """One whose teacher gave it up keeps its student, who takes the place."""
    change(writer, path, "ida", abilities=scores(awareness=5), covenant_id="home")
    give(writer, path, "ida", activity=training(AWARENESS))
    join(writer, path, "julia", SG, activity=trained(AWARENESS), teacher_id="ida")
    give(writer, path, "ida", activity=None)
    form = request(path, planning_for())
    said = {"activity": "trained", "lesson": PLAN_IDA.replace("taught", "trained")}
    assert form.asked(said).problem == "The lesson has no place left."
    done(writer, agreed(form, **said, place="library"))
    assert plans(path)[0].teacher_id == "ida"


def test_a_full_lesson_is_listed_and_cant_be_joined(path: Path, writer: SingleWriter):
    change(writer, path, "otto", abilities=scores(awareness=5))
    give(writer, path, activity=training(AWARENESS))
    join(writer, path, "ida", SG, activity=trained(AWARENESS))
    form = request(path, planning_for())
    asked = form.asked({"activity": "trained"})
    assert rows(asked, "lessons") == [("Otto", "Awareness", "", "0 ✘ full", "Not said")]
    (full,) = table(asked, "lessons").entries
    (lesson,) = [each for each in asked.questions if each.key == "lesson"]
    assert full.key not in lesson.values
    assert asked.problem


def test_a_teacher_they_also_run_is_planned_with_them(path: Path, writer: SingleWriter):
    """Anyone else who could teach them is listed with nothing to pick."""
    change(writer, path, "julia", abilities=scores(awareness=5))
    change(writer, path, "ida", abilities=scores(awareness=4))
    form = request(path, planning_for())
    asked = form.asked({"activity": "taught"})
    assert rows(asked, "could_teach") == [
        ("Ida", "Awareness", "+9 xp", "Nothing planned"),
        ("Julia", "Awareness", "+9 xp", "Nothing planned"),
        ("Otto", "Awareness", "+10 xp", "Nothing planned"),
    ]
    (lesson,) = [each for each in asked.questions if each.key == "lesson"]
    assert lesson.values == {PLAN_IDA}
    asks = [[x.label for x in e.acts] for e in table(asked, "could_teach").entries]
    assert asks == [[], ["Ask"], ["Ask"]]
    said = {"activity": "taught", "lesson": PLAN_IDA, "for": "several"}
    shown = form.asked(said)
    assert (shown.advice, shown.confirm) == ("", "")
    done(writer, agreed(form, **said))
    for who, name in (("marcus", "taught"), ("ida", "teaching")):
        assert [each.activity and each.activity.name for each in plans(path, who)] == [
            name
        ] * 2


def test_a_hidden_student_is_warned_of_though_nobody_learns_their_name_yet(
    path: Path, writer: SingleWriter
):
    """A player who joins later, or while the form is open, is told of them."""
    change(writer, path, "veiled", abilities=scores())
    give(writer, path)
    form = request(path, planning_for("veiled"), STORYGUIDE)
    said = {"activity": "taught", "lesson": JOIN_OTTO}
    warned = form.asked(said)
    assert warned.advice == (
        "☞ The player of anyone who joins this lesson will know Tytalus by name. "
        "Nothing else of theirs is shown."
    )
    assert warned.confirm == ""
    join(writer, path, "julia", BEN)
    done(writer, agreed(form, **said))
    with SagaReader.open(path) as saga:
        assert [(x.record_id, x.player_id) for x in saga.disclosures()] == [
            ("veiled", "ben")
        ]
    kept = request(
        path, EditSeasonForm(character_id="veiled", season=SPRING), STORYGUIDE
    )
    assert kept.asked({}).advice == ""
    # Nobody else can come to a lesson with one place.
    change(writer, path, "ida", abilities=scores(awareness=5), covenant_id="home")
    give(writer, path, "ida", season=SUMMER, activity=training(AWARENESS))
    alone = request(path, planning_for("veiled", season=SUMMER), STORYGUIDE)
    picked = {"activity": "trained", "lesson": "join trained ida ab_awareness"}
    assert alone.asked(picked).advice == (
        "☞ Ida's player will know Tytalus by name. Nothing else of theirs is shown."
    )
    change(writer, path, "ida", owner="", known=True)
    alone = request(path, planning_for("veiled", season=SUMMER), STORYGUIDE)
    assert alone.asked(picked).advice == ""


def test_a_lesson_warns_of_every_name_it_makes_known(path: Path, writer: SingleWriter):
    """What it then saves is what it warned of, and nobody is warned of somebody
    they can't read."""
    change(writer, path, "veiled", abilities=scores())
    give(writer, path)
    join(writer, path, "julia", BEN)
    form = request(path, planning_for("veiled"), STORYGUIDE)
    said = {"activity": "taught", "lesson": JOIN_OTTO}
    warned = form.asked(said)
    assert warned.confirm == "Save and Reveal"
    assert warned.advice == (
        "☞ Julia's player will know Tytalus by name, and so will anyone who joins "
        "this lesson. Nothing else of theirs is shown."
    )
    done(writer, agreed(form, **said))
    with SagaReader.open(path) as saga:
        assert [(x.record_id, x.player_id) for x in saga.disclosures()] == [
            ("veiled", "ben")
        ]
    joining = request(path, planning_for()).asked(said)
    assert (joining.advice, joining.confirm) == ("", "")
    assert rows(joining, "lessons")[0][3] == "3"
    assert "Tytalus" not in repr(joining) and "veiled" not in repr(joining)


def test_a_run_full_in_one_season_and_open_in_the_next_warns_of_who_may_join():
    """Told of at once in the first, and by whoever joins in the second."""
    full = Exposed(now=(Reveal(VEILED, MARCUS),))
    still_open = Exposed(later=(VEILED,), is_open=True)
    assert told_by_lessons([full, still_open]) == (
        "☞ Marcus's player will know Tytalus by name, and so will anyone who joins "
        "this lesson. Nothing else of theirs is shown.",
    )
