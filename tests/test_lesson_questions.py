"""Lessons on Plan Season: the tables a student picks a lesson or a teacher from,
what a teacher is asked, and both planned at once (DE pp. 377-378)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import writer_on
from lesson_kit import (
    AWARENESS,
    BEN,
    JULIA,
    MARCUS,
    OTTO,
    PLAYER,
    SG,
    STORYGUIDE,
    VEILED,
    a_saga,
    admit,
    change,
    done,
    give,
    join,
    person,
    scores,
    trained,
    training,
)
from season_kit import SPRING, plans

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import SingleWriter
from armarius.port import Asked, SectionView
from armarius.port.forms import ActForm
from armarius.port.plan_season import EditSeasonForm, PlanSeasonForm
from armarius.seats import Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
SUMMER = SeasonYear("Summer", 1220)
#: Whom Ana plays too.
IDA = person("ida", "Ida", owner="ana")


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return a_saga(tmp_path, MARCUS, JULIA, OTTO, VEILED, IDA)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def request(path: Path, form: ActForm, viewer: Viewer = PLAYER) -> Any:
    with SagaReader.open(path) as saga:
        found = form.request(saga, viewer, CATALOG)
    assert found is not None
    return found


def planning_for(who: str = "marcus", **said: Any) -> PlanSeasonForm:
    return PlanSeasonForm(character_id=who, **said)


def table(asked: Asked, key: str) -> SectionView:
    return next(each for each in asked.tables if each.key == key)


def rows(asked: Asked, key: str) -> list[tuple[str, ...]]:
    return [each.cells for each in table(asked, key).entries]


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


def agreed(form: Any, **said: Any) -> Any:
    """The Command that the form's answers as they stand come to, but for `said`."""
    asked = form.asked(said)
    assert not asked.problem, asked.problem
    return form.command({each.key: each.now for each in asked.questions} | said)


def test_a_student_joins_a_lesson_from_the_table(path: Path, writer: SingleWriter):
    give(writer, path, place_id="library")
    form = request(path, planning_for())
    asked = form.asked({"activity": "taught"})
    assert rows(asked, "lessons") == [
        ("Otto", "Awareness", "+10 xp", "5", "A Library"),
    ]
    assert asked.problem == "Lesson: choose one."
    done(writer, agreed(form, activity="taught", lesson="join otto"))
    plan = plans(path)[0]
    assert (plan.teacher_id, plan.place_id) == ("otto", "library")

    # Changing it opens on it, and the same again joins them to the next one.
    changed = request(path, EditSeasonForm(character_id="marcus", season=SPRING))
    opened = changed.asked({})
    assert table(opened, "lessons").chosen == "join otto"
    assert not opened.problem and not opened.advice
    done(writer, agreed(changed))
    assert plans(path) == [plan]
    give(writer, path, season=SUMMER, place_id="library")
    again = request(path, planning_for(season=SUMMER, repeats=True))
    done(writer, agreed(again))
    assert plans(path)[1].teacher_id == "otto"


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
    assert lesson.values == {"plan ida ab_awareness"}
    said = {"activity": "taught", "lesson": "plan ida ab_awareness", "for": "several"}
    shown = form.asked(said)
    assert (shown.advice, shown.confirm) == ("", "")
    done(writer, agreed(form, **said))
    for who, name in (("marcus", "taught"), ("ida", "teaching")):
        assert [each.activity and each.activity.name for each in plans(path, who)] == [
            name
        ] * 2


def test_a_lesson_warns_of_every_name_it_makes_known(path: Path, writer: SingleWriter):
    """What it then saves is what it warned of, and nobody is warned of somebody
    they can't read."""
    change(writer, path, "veiled", abilities=scores())
    give(writer, path)
    join(writer, path, "julia", BEN)
    form = request(path, planning_for("veiled"), STORYGUIDE)
    said = {"activity": "taught", "lesson": "join otto"}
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
