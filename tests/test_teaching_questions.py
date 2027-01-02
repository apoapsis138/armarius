"""What a teacher is asked on Plan Season, and who is to come to their lesson
(DE pp. 377-378)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import writer_on
from lesson_kit import (
    ANA,
    AWARENESS,
    BEN,
    JULIA,
    MARCUS,
    OCCITAN,
    OTTO,
    SG,
    STORYGUIDE,
    TEACHING_IT,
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
    taught,
    trained,
    training,
)
from season_kit import SPRING, plans

from armarius.commands import SingleWriter
from armarius.port import Asked
from armarius.port.plan_season import EditSeasonForm
from armarius.port.season_questions import subject_key
from armarius.records import AbilityXp, Chosen, TakenEntry
from armarius.store import SagaReader

#: Whom Ana plays too, and who can teach.
IDA = person("ida", "Ida", owner="ana", abilities=scores(awareness=5, teaching=1))


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return a_saga(
        tmp_path, MARCUS, JULIA, OTTO, replace(VEILED, abilities=scores()), IDA
    )


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def labels(asked: Asked) -> list[str]:
    return [each.label for each in asked.questions]


def test_a_class_is_planned_with_a_student_they_also_run(
    path: Path, writer: SingleWriter
):
    form = request(path, planning_for("ida"))
    asked = form.asked({"activity": "teaching", "subject": "ab_awareness"})
    assert labels(asked)[:6] == [
        "Season",
        "Activity",
        "Teach",
        "Student you also run",
        "Your Exposure in",
        "…and in",
    ]
    assert rows(asked, "students") == []
    assert "Nobody has joined" in asked.says
    said = {"activity": "teaching", "subject": "ab_awareness", "student": "marcus"}
    with_him = form.asked(said)
    assert rows(with_him, "students") == [("Marcus", "0", "+10 xp", "1 of 5")]
    (given,) = rows(with_him, "would_give")
    assert given[:2] == ("Teaching (your Exposure)", "+2 xp")
    done(writer, agreed(form, **said))
    (hers,), (his,) = plans(path, "ida"), plans(path)
    assert hers.activity and hers.activity.exposure == (TEACHING_IT,)
    assert (his.activity, his.teacher_id, his.place_id) == (
        taught(),
        "ida",
        hers.place_id,
    )

    # Changing it opens on it as it is, with him in it already.
    changed = request(path, EditSeasonForm(character_id="ida", season=SPRING))
    opened = changed.asked({})
    assert rows(opened, "students") == rows(with_him, "students")
    assert "Student you also run" not in labels(opened)
    assert not opened.problem and not opened.advice
    done(writer, agreed(changed))
    assert plans(path, "ida") == [hers]


def test_training_asks_for_no_exposure(path: Path, writer: SingleWriter):
    form = request(path, planning_for("ida"))
    said = {"activity": "training", "subject": "ab_awareness", "student": "marcus"}
    asked = form.asked(said)
    assert "Your Exposure in" not in labels(asked)
    (subject,) = [each for each in asked.questions if each.key == "subject"]
    assert (subject.label, subject.note) == (
        "Train in",
        "Ida earns a living with it this season.",
    )
    assert rows(asked, "students") == [("Marcus", "0", "+8 xp", "1 of 1")]
    assert rows(asked, "would_give")[0][0] == "Awareness (your Exposure)"
    done(writer, agreed(form, **said))
    (hers,), (his,) = plans(path, "ida"), plans(path)
    assert hers.activity == training(AWARENESS)
    assert his.activity == trained(AWARENESS)


def test_a_student_the_teacher_cant_read_is_a_name_and_no_more(
    path: Path, writer: SingleWriter
):
    give(writer, path, "ida", ANA)
    join(writer, path, "veiled", SG, teacher_id="ida")
    join(writer, path, "julia", BEN, teacher_id="ida")
    form = request(path, EditSeasonForm(character_id="ida", season=SPRING))
    asked = form.asked({})
    assert rows(asked, "students") == [
        ("Julia", "", "", "1 of 5"),
        ("Tytalus", "", "", ""),
    ]
    assert "veiled" not in repr(asked)


def test_giving_a_lesson_anew_warns_of_the_names_it_tells(
    path: Path, writer: SingleWriter
):
    change(writer, path, "veiled", abilities=OTTO.abilities)
    form = request(path, planning_for("veiled"), STORYGUIDE)
    said = {"activity": "teaching", "subject": "ab_awareness"}
    empty = form.asked(said)
    assert empty.advice.startswith("☞ The player of anyone who joins this lesson")
    assert empty.confirm == ""
    said |= {"student": "marcus"}
    asked = form.asked(said)
    assert asked.confirm == "Save and Reveal"
    assert "Marcus's player will know Tytalus by name" in asked.advice
    done(writer, agreed(form, **said))
    with SagaReader.open(path) as saga:
        told = [(each.record_id, each.player_id) for each in saga.disclosures()]
    assert told == [("veiled", "ana")]
    edited = request(
        path, EditSeasonForm(character_id="veiled", season=SPRING), STORYGUIDE
    )
    assert edited.asked({}).confirm == ""


def test_one_kept_from_teaching_is_exposed_to_a_language_instead(
    path: Path, writer: SingleWriter
):
    """As could teach you has it, and whoever they also run may come."""
    barred = (
        Chosen(blank="abilities", value="named"),
        Chosen(blank="name of the group", value="Letters"),
        Chosen(blank="abilities in it", value="ab_teaching"),
    )
    block = TakenEntry(id="vf_ability_block", choices=barred)
    known = scores(awareness=5)
    change(
        writer,
        path,
        "ida",
        # They share no Latin with their student, and it comes first.
        abilities=(AbilityXp(id="ab_dead_language", detail="Latin", xp=75), *known),
        virtues_and_flaws=(block,),
    )
    form = request(path, planning_for("ida"))
    said = {"activity": "teaching", "subject": "ab_awareness", "student": "marcus"}
    assert "language" in (form.asked(said).problem or "")
    done(writer, agreed(form, **said, first=subject_key(OCCITAN)))
    (hers,) = plans(path, "ida")
    assert hers.activity and hers.activity.exposure == (OCCITAN,)
    assert [each.teacher_id for each in plans(path)] == ["ida"]
