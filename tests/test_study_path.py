"""Study Path: what it plans toward a Goal, that it tells whoever plans of nothing
they may not read, and that what it saves is allowed part by part
(DE pp. 376-381)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import MAY_CAST, assert_refused_unchanged, new_saga, writer_on
from lesson_kit import (
    ANA,
    BEN,
    CATALOG,
    HALL,
    HOME,
    JULIA,
    LATIN,
    MARCUS,
    OTHERS,
    PLAYER,
    STORYGUIDE,
    VEILED,
    admit,
    agreed,
    change,
    done,
    request,
    rows,
    scores,
    table,
    taught,
)
from season_kit import AUTUMN, SPRING, SUMMER, advance, planning, plans

from armarius.calendarium import SagaDate, SeasonYear
from armarius.commands import (
    AskForLesson,
    DaysAway,
    Desk,
    PlanSeason,
    RecordsRead,
    SingleWriter,
    Went,
)
from armarius.port.goals import with_goal_acts
from armarius.port.sheet import Entry, SectionView
from armarius.port.study_path import StudyPathForm
from armarius.port.subject import subject
from armarius.records import (
    Activity,
    ArtXp,
    Aura,
    Book,
    Character,
    Goal,
    PlanSubject,
    TeachingRequest,
    VisLot,
    VisPawns,
)
from armarius.seats import Viewer
from armarius.store import SagaReader

CREO = PlanSubject(art="creo")
AIM = Goal(id="aim", words="Master Creo", subject=CREO, target_score=15)
SUMMA = Book(
    id="summa",
    title="On Creo",
    kind="summa",
    subject=CREO,
    quality=11,
    level=14,
    language="Latin",
    covenant_id="home",
)
TRACT = replace(
    SUMMA, id="tract", title="Seeds of Making", kind="tractatus", quality=9, level=None
)
MADE = VisLot(id="made", art="creo", pawns=5)
MAGUS: dict[str, Any] = {
    "type": "magus",
    "virtues_and_flaws": MAY_CAST,
    "abilities": scores(dead_language=5, artes_liberales=1, teaching=1),
}
LEARNER = replace(
    MARCUS, **MAGUS, known=True, arts=(ArtXp(art="creo", xp=55),), goals=(AIM,)
)
ABLE: dict[str, Any] = {**MAGUS, "arts": (ArtXp(art="creo", xp=210),)}
#: Ben's, who can teach them Creo.
TEACHER = replace(JULIA, **ABLE)
FORM = StudyPathForm(character_id="marcus", goal_id="aim")
READING = Activity(name="reading", subjects=(CREO,))
ON_CREO = ("Reading: On Creo", "Summa, Level 14", "+11 xp")
SEEDS = ("Reading: Seeds of Making", "Tractatus", "+9 xp")
VIS = ("Vis study: 3 pawns of Creo", "Die 6", "+6 xp")
BY_JULIA = ("☞ Taught by Julia", "A request to send", "+4 xp")


def a_path(folder: Path, *others: Any, hall: Any = HALL, **learner: Any) -> Path:
    folder.mkdir(exist_ok=True)
    return new_saga(folder, hall, HOME, replace(LEARNER, **learner), *others)


def asked(path: Path, viewer: Viewer = PLAYER, spring: str = "") -> Any:
    """As it stands, or with something else picked for Spring 1220."""
    given = {"source 1220 Spring": spring} if spring else {}
    return request(path, FORM, viewer).asked(given)


def asks(path: Path) -> list[TeachingRequest]:
    with SagaReader.open(path) as saga:
        return [each.record for each in saga.teaching_requests()]


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return a_path(tmp_path, TEACHER, SUMMA, TRACT, raw_vis=(MADE,))


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def test_nothing_they_may_not_read_of_is_offered_or_changes_what_is(tmp_path: Path):
    hidden = (
        replace(VEILED, **ABLE),
        replace(SUMMA, id="secret", covenant_id=None, character_id="veiled"),
    )
    plain = a_path(tmp_path / "plain", SUMMA, TRACT, raw_vis=(MADE,))
    veiled = a_path(
        tmp_path / "veiled",
        *(SUMMA, TRACT, *hidden),
        hall=replace(HALL, auras=(Aura(realm="magic", rating=9, known=False),)),
        raw_vis=(replace(MADE, taint="taint_infernal"),),
    )
    assert asked(veiled) == asked(plain)
    told = str(asked(veiled, STORYGUIDE))
    assert "Taught by Tytalus" in told
    assert "aura 9" in told


def test_only_whoever_plans_for_them_is_given_a_path_to_their_goal(path: Path):
    with SagaReader.open(path) as saga:
        assert FORM.request(saga, OTHERS, CATALOG) is None
        assert FORM.request(saga, STORYGUIDE, CATALOG) is not None


def test_each_season_takes_the_best_there_is_by_then(path: Path):
    """The summa stops at its Level, and a tractatus teaches once."""
    found = asked(path)
    assert not found.problem
    assert rows(found, "seasons_to_plan") == [
        ("Spring 1220", *ON_CREO, "11 (66 xp)"),
        ("Summer 1220", *ON_CREO, "11 (77 xp)"),
        ("Autumn 1220", *ON_CREO, "12 (88 xp)"),
        ("Winter 1220", *ON_CREO, "13 (99 xp)"),
        ("Spring 1221", *SEEDS, "14 (108 xp)"),
        # The summa has 6 left to teach them.
        ("Summer 1221", *VIS, "14 (114 xp)"),
        ("Autumn 1221", *BY_JULIA, "14 (118 xp)"),
        ("Winter 1221", *BY_JULIA, "15 (122 xp)"),
    ]
    assert table(found, "seasons_to_plan").advice == (
        "Creo, from 10 (55 xp) to 15 (120 xp).",
    )


def test_another_players_teacher_is_asked_and_their_plans_are_left(
    path: Path, writer: SingleWriter
):
    done(writer, agreed(request(path, FORM)))
    assert [each.activity and each.activity.name for each in plans(path)] == [
        *["reading"] * 5,
        "vis_study",
    ]
    assert not plans(path, "julia")
    assert [
        (each.teacher_id, each.season, each.year, each.status) for each in asks(path)
    ] == [("julia", "Autumn", 1221, "waiting"), ("julia", "Winter", 1221, "waiting")]


def test_a_path_is_refused_whole_if_any_season_of_it_would_be(
    path: Path, writer: SingleWriter
):
    made = agreed(request(path, FORM))
    # Julia's player may not plan for Marcus, or ask for him.
    for part in (made.parts[0], made.parts[-1]):
        theirs = replace(made, actor=BEN, parts=(part,))
        assert_refused_unchanged(writer, path, theirs, reason="not permitted")
    fewer = replace(made.parts[-3].activity, vis=())
    short = replace(made.parts[-3], activity=fewer)
    assert_refused_unchanged(
        writer, path, replace(made, parts=(*made.parts[:-3], short))
    )
    first, second = made.parts[:2]
    for parts in (
        (replace(first, character_id="julia"),),
        (replace(first, times=2), second),
        (first, first),
    ):
        assert_refused_unchanged(writer, path, replace(made, parts=parts))
    # One of them was read before the other, and is no longer so.
    done(writer, planning(path, ANA, SUMMER, READING, book_id="tract"))
    change(writer, path, "marcus", concept="Of Creo")
    newer = RecordsRead({"marcus": first.read.versions["marcus"] + 1})
    parts = (first, replace(second, season=AUTUMN, read=newer))
    assert_refused_unchanged(writer, path, replace(made, parts=parts), reason="stale")


def test_a_later_study_may_take_the_pawns_it_will_need_by_then(
    path: Path, writer: SingleWriter
):
    """Creo 10 takes 2 pawns, and Creo 11, which Spring's book gives them, 3."""
    done(writer, planning(path, ANA, activity=READING, book_id="summa"))

    def study(season: SeasonYear, pawns: int) -> PlanSeason:
        vis = (VisPawns(lot_id="made", pawns=pawns),)
        activity = Activity(name="vis_study", subjects=(CREO,), vis=vis)
        return planning(path, ANA, season, activity)

    for season, pawns in ((SUMMER, 1), (SUMMER, 4), (SPRING, 3)):
        assert_refused_unchanged(writer, path, study(season, pawns))
    done(writer, study(SUMMER, 2))
    done(writer, study(SUMMER, 3))

    # Spring teaches them nothing after all, so 3 is more than Summer takes.
    done(writer, planning(path, ANA, activity=None))
    advance(writer, path)
    advance(writer, path)
    with SagaReader.open(path) as saga:
        who = saga.get(Character, "marcus").record
    assert who.raw_vis == (MADE,)
    assert who.arts == LEARNER.arts


def test_a_lesson_waited_for_counts_only_if_its_teacher_will_be_there(tmp_path: Path):
    """It would take them to Creo 11, which takes 3 pawns to study."""
    vis = (VisPawns(lot_id="made", pawns=3),)
    study = Activity(name="vis_study", subjects=(CREO,), vis=vis)
    near = (ArtXp(art="creo", xp=64),)
    path = a_path(tmp_path, TEACHER, raw_vis=(MADE,), arts=near)
    lesson = AskForLesson(
        actor=ANA,
        character_id="marcus",
        teacher_id="julia",
        season=SPRING,
        activity=taught(CREO),
    )
    with writer_on(path) as writer:
        admit(writer)
        assert_refused_unchanged(writer, path, planning(path, ANA, SUMMER, study))
        done(writer, lesson)
        done(writer, planning(path, ANA, SUMMER, study))
        done(writer, planning(path, ANA, SUMMER, activity=None))
        gone = (Went("julia", 0),)
        done(writer, DaysAway(actor=Desk(), season=SPRING, days=90, who=gone))
        assert_refused_unchanged(writer, path, planning(path, ANA, SUMMER, study))


@pytest.mark.parametrize(
    ("others", "learner"),
    [
        pytest.param((SUMMA, TRACT), {}, id="whose home is a hidden Place"),
        pytest.param(
            (replace(TRACT, title="Grammar", subject=LATIN),),
            {
                "abilities": scores(dead_language=3, artes_liberales=1),
                "goals": (replace(AIM, subject=LATIN, target_score=5),),
            },
            id="who can't read the book yet",
        ),
    ],
)
def test_every_path_offered_is_one_that_may_be_saved(
    tmp_path: Path, others: tuple[Any, ...], learner: dict[str, Any]
):
    hall = replace(HALL, known=False)
    path = a_path(tmp_path, *others, hall=hall, **learner)
    with writer_on(path) as writer:
        admit(writer)
        done(writer, agreed(request(path, FORM)))
    assert plans(path)


def test_seasons_planned_are_left_with_the_vis_they_are_to_use(tmp_path: Path):
    """Two pawns in each of two seasons leave one of five, and a study takes two."""
    path = a_path(tmp_path, raw_vis=(MADE,), goals=(replace(AIM, target_year=1220),))
    vis = (VisPawns(lot_id="made", pawns=2),)
    study = Activity(name="vis_study", subjects=(CREO,), vis=vis)
    with writer_on(path) as writer:
        admit(writer)
        for season in (SUMMER, AUTUMN):
            done(writer, planning(path, ANA, season, study))
    found = asked(path)
    assert not found.questions
    assert found.problem == (
        "There is nothing to learn Creo from in a season that is free."
    )


def test_a_changed_season_reworks_those_after_it(path: Path):
    changed = rows(asked(path, spring="reading tract"), "seasons_to_plan")
    assert changed[0] == ("Spring 1220", *SEEDS, "10 (64 xp)")
    # A tractatus teaches once.
    assert [each[1] for each in changed].count(SEEDS[0]) == 1
    assert changed[1] == ("Summer 1220", *ON_CREO, "11 (75 xp)")
    # One that is gone by then says so, and isn't saved.
    assert asked(path, spring="reading gone").problem


def test_a_path_that_falls_short_says_how_far_it_goes(tmp_path: Path):
    path = a_path(tmp_path, SUMMA, goals=(replace(AIM, target_year=1220),))
    assert table(asked(path), "seasons_to_plan").advice == (
        "Creo, from 10 (55 xp) to 15 (120 xp) by the end of 1220.",
        "✘ Not reachable by then: these 4 seasons reach 13 (99 xp).",
    )


def goal_acts(path: Path) -> dict[str, str]:
    """What their player may do with the Goal, and why not if they can't."""
    with SagaReader.open(path) as saga:
        found = subject(saga, PLAYER, "marcus", CATALOG, play_state=None)
    assert found is not None
    aim = Entry(key="aim", cells=("",))
    listed = SectionView(key="goals", title="Goals", columns=("",), entries=(aim,))
    (entry,) = with_goal_acts(found, listed).entries
    return {each.label: each.why_not for each in entry.acts}


@pytest.mark.parametrize(
    ("goal", "why"),
    [
        (
            {"subject": None, "target_score": None},
            "Plan needs a Goal with an Art or Ability and a score.",
        ),
        ({"target_score": 10}, "This Goal is met already."),
        ({"target_year": 1219}, "The year this Goal is for, 1219, is over."),
        (
            {"subject": PlanSubject(ability_id="ab_nothing")},
            "No book in this saga has the Ability this Goal is for.",
        ),
    ],
)
def test_a_goal_with_nothing_to_plan_toward_says_why(
    tmp_path: Path, goal: dict[str, Any], why: str
):
    path = a_path(tmp_path, SUMMA, goals=(replace(AIM, **goal),))
    assert goal_acts(path)["Plan"] == why
    with SagaReader.open(path) as saga:
        assert FORM.request(saga, PLAYER, CATALOG) is None


@pytest.mark.parametrize(
    "state",
    [
        {"play_state": "In Creation"},
        {"dead_on": SagaDate(year=1219, month=1, day=1), "death_cause": "injury"},
    ],
)
def test_one_with_no_seasons_to_spend_has_no_plan_on_a_goal(
    tmp_path: Path, state: dict[str, Any]
):
    assert set(goal_acts(a_path(tmp_path, **state))) == {"Edit", "Remove"}
