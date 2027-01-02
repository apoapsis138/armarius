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
    OTTO,
    PLAYER,
    SG,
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
    teaching,
)
from rules_kit import wound
from season_kit import AUTUMN, SPRING, STUDY, SUMMER, advance, planning, plans

from armarius.calendarium import SEASONS, SagaDate, SeasonYear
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
from armarius.port.season_plans import drawn_plans, read_plans
from armarius.port.sheet import Entry, SectionView
from armarius.port.study_path import StudyPathForm
from armarius.port.subject import character_read, subject
from armarius.records import (
    AbilityXp,
    Activity,
    ArtXp,
    Aura,
    Book,
    Character,
    Chosen,
    Goal,
    PlanSubject,
    SeasonPlan,
    TakenEntry,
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
#: What may be there for Spring already: a request, and a plan.
IN_SPRING: dict[str, Any] = {"year": 1220, "season": "Spring"}
ASKED = TeachingRequest(
    id="request-2",
    student_id="marcus",
    teacher_id="julia",
    activity=taught(CREO),
    **IN_SPRING,
)
READS = SeasonPlan(
    id="reads", character_id="marcus", activity=READING, book_id="summa", **IN_SPRING
)
GIVES = SeasonPlan(
    id="gives",
    character_id="julia",
    activity=teaching(CREO),
    place_id="hall",
    **IN_SPRING,
)


def a_path(folder: Path, *others: Any, hall: Any = HALL, **learner: Any) -> Path:
    folder.mkdir(exist_ok=True)
    return new_saga(folder, hall, HOME, replace(LEARNER, **learner), *others)


def asked(path: Path, viewer: Viewer = PLAYER, spring: str = "") -> Any:
    """As it stands, or with something else picked for Spring 1220."""
    given = {"source 1220 Spring": spring} if spring else {}
    return request(path, FORM, viewer).asked(given)


def vis_study(pawns: int) -> Activity:
    vis = (VisPawns(lot_id="made", pawns=pawns),)
    return Activity(name="vis_study", subjects=(CREO,), vis=vis)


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
        # The summa has 6 left to teach them.
        ("Spring 1221", *SEEDS, "14 (108 xp)"),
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
        return planning(path, ANA, season, vis_study(pawns))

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
    study = vis_study(3)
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


#: One with Greek and Latin, who can only teach by exposure to what they speak.
SPEAKS_TWO = replace(
    TEACHER,
    abilities=(
        AbilityXp(id="ab_dead_language", detail="Greek", xp=75),
        *scores(dead_language=5, artes_liberales=1),
    ),
    virtues_and_flaws=(
        *MAY_CAST,
        TakenEntry(
            id="vf_ability_block",
            choices=(
                Chosen(blank="abilities", value="named"),
                Chosen(blank="name of the group", value="Letters"),
                Chosen(blank="abilities in it", value="ab_teaching"),
            ),
        ),
    ),
)
ONCE: dict[str, Any] = {
    "virtues_and_flaws": (*MAY_CAST, TakenEntry(id="vf_master_of_none")),
    "arts": (ArtXp(art="creo", xp=55),),
}
BUSY = replace(GIVES, id="busy", activity=STUDY, place_id=None)
#: One who teaches well, and has no more than Creo 10 to teach.
SOON_PASSED = replace(
    replace(OTTO, **MAGUS),
    arts=(ArtXp(art="creo", xp=55),),
    abilities=scores(awareness=5, teaching=5),
)
IN_SUMMER = replace(ASKED, season="Summer")
BY_OTTO = replace(ASKED, id="request-1", teacher_id="otto", activity=taught())


@pytest.mark.parametrize(
    ("others", "learner", "season", "may"),
    [
        pytest.param((TEACHER, ASKED), {}, SUMMER, True, id="a lesson asked for"),
        pytest.param(
            (TEACHER, ASKED, BUSY),
            {},
            SUMMER,
            False,
            id="asked of a teacher with a plan of their own",
        ),
        pytest.param(
            (
                *(TEACHER, SOON_PASSED, replace(SUMMA, quality=14), READS, IN_SUMMER),
                replace(
                    IN_SUMMER, id="request-1", teacher_id="otto", activity=taught(CREO)
                ),
            ),
            {"arts": (ArtXp(art="creo", xp=48),)},
            AUTUMN,
            True,
            id="asked of one whom they pass by then, and of one they don't",
        ),
        pytest.param(
            (TEACHER, ASKED, GIVES), {}, SUMMER, True, id="asked of one who gives it"
        ),
        pytest.param(
            (TEACHER, OTTO, BY_OTTO, ASKED), {}, SUMMER, True, id="one of two asked for"
        ),
        pytest.param(
            (SPEAKS_TWO, ASKED), {}, SUMMER, True, id="in their teacher's other tongue"
        ),
        pytest.param((SUMMA, READS), {}, SUMMER, True, id="a book to read"),
        pytest.param(
            (SUMMA, READS),
            {"wounds": (wound("Incapacitating"),)},
            SUMMER,
            False,
            id="a book they are too hurt to read",
        ),
        pytest.param(
            (
                TEACHER,
                ASKED,
                replace(SUMMA, quality=7),
                replace(READS, season="Summer"),
            ),
            ONCE,
            SeasonYear("Spring", 1221),
            False,
            id="two in a year for one who improves each thing once",
        ),
        pytest.param(
            (TEACHER, ASKED, SUMMA, replace(READS, season="Summer")),
            ONCE,
            SeasonYear("Spring", 1221),
            True,
            id="what they planned, over a lesson it keeps them from",
        ),
    ],
)
def test_a_later_study_counts_only_what_they_are_to_learn_by_then(
    tmp_path: Path,
    others: tuple[Any, ...],
    learner: dict[str, Any],
    season: SeasonYear,
    may: bool,
):
    """Creo 11 takes 3 pawns to study, and they are a little short of it."""
    near: dict[str, Any] = {"raw_vis": (MADE,), "arts": (ArtXp(art="creo", xp=64),)}
    path = a_path(tmp_path, *others, **(near | learner))
    with writer_on(path) as writer:
        admit(writer)
        study = planning(path, ANA, season, vis_study(3))
        if may:
            done(writer, study)
        else:
            assert_refused_unchanged(writer, path, study)


def test_a_hidden_aura_says_nothing_of_how_many_pawns_a_later_study_takes(
    tmp_path: Path,
):
    """It would take them from Creo 10 to Creo 11."""
    hall = replace(HALL, auras=(Aura(realm="magic", rating=9, known=False),))
    near = (ArtXp(art="creo", xp=58),)
    path = a_path(tmp_path, hall=hall, raw_vis=(MADE,), arts=near)
    with writer_on(path) as writer:
        admit(writer)
        done(writer, planning(path, ANA, activity=vis_study(2), place_id="hall"))
        three = planning(path, ANA, SUMMER, vis_study(3))
        assert_refused_unchanged(writer, path, three)
        done(writer, replace(three, actor=SG))


def test_a_lesson_planned_with_a_hidden_teacher_counts_as_their_plan_shows_it(
    tmp_path: Path,
):
    given = replace(GIVES, character_id="veiled")
    taken = replace(
        READS, activity=taught(CREO), book_id=None, teacher_id="veiled", place_id="hall"
    )
    path = a_path(tmp_path, replace(VEILED, **ABLE), SUMMA, given, taken)
    with SagaReader.open(path) as saga:
        read = character_read(saga, PLAYER, "marcus", CATALOG)
        assert read is not None
        (planned,) = drawn_plans(read[0], read_plans(saga, PLAYER, read[0]))
    (gain,) = planned.gained
    found = asked(path)
    assert rows(found, "seasons_to_plan")[0] == (
        "Summer 1220",
        *ON_CREO,
        f"11 ({55 + gain.xp + 11} xp)",
    )
    assert "Tytalus" not in str(found)


def test_a_path_goes_round_what_is_planned_and_who_else_has_the_book(tmp_path: Path):
    """Julia teaches in Spring, and Otto has the only summa in Summer."""
    path = a_path(
        tmp_path,
        *(TEACHER, SUMMA, TRACT, GIVES),
        replace(OTTO, covenant_id="home", abilities=scores(dead_language=5)),
        replace(READS, id="reads-2", character_id="otto", season="Summer"),
        replace(READS, season="Autumn", book_id="tract"),
        goals=(replace(AIM, target_year=1220),),
    )
    joins = "join taught julia"
    assert rows(asked(path, spring=joins), "seasons_to_plan") == [
        (
            *("Spring 1220", "Taught by Julia", "A lesson to join at The Hall"),
            *("+4 xp", "10 (59 xp)"),
        ),
        ("Summer 1220", *BY_JULIA, "10 (63 xp)"),
        ("Winter 1220", *ON_CREO, "12 (83 xp)"),
    ]
    with writer_on(path) as writer:
        admit(writer)
        done(writer, agreed(request(path, FORM), **{"source 1220 Spring": joins}))
    assert [(each.season, each.teacher_id, each.book_id) for each in plans(path)] == [
        ("Spring", "julia", None),
        ("Autumn", None, "tract"),
        ("Winter", None, "summa"),
    ]
    assert [each.season for each in asks(path)] == ["Summer"]
    assert [each.season for each in plans(path, "julia")] == ["Spring"]


def test_a_teacher_of_ones_own_is_planned_too_and_who_learns_their_name_is_said(
    tmp_path: Path,
):
    goals = (replace(AIM, target_year=1220, target_score=11),)
    path = a_path(tmp_path, replace(VEILED, **ABLE), goals=goals)
    form = request(path, FORM, STORYGUIDE)
    assert form.asked({}).confirm == "Save and Reveal"
    assert "will know Tytalus by name" in form.asked({}).advice
    with writer_on(path) as writer:
        admit(writer)
        done(writer, agreed(form))
    theirs, gives = plans(path), plans(path, "veiled")
    assert {each.teacher_id for each in theirs} == {"veiled"}
    assert [each.season for each in gives] == [each.season for each in theirs]
    assert not asks(path)


def test_with_nothing_left_to_plan_it_says_whether_the_goal_is_reached(tmp_path: Path):
    near = replace(AIM, target_score=11)
    path = a_path(tmp_path / "near", SUMMA, READS, goals=(near,))
    assert asked(path).problem == "The seasons planned already reach this Goal."
    full = [
        replace(READS, id=f"in-{each}", season=each, activity=STUDY, book_id=None)
        for each in SEASONS
    ]
    far = replace(AIM, target_year=1220)
    found = asked(a_path(tmp_path / "far", SUMMA, *full, goals=(far,)))
    assert table(found, "seasons_to_plan").advice[1:] == (
        "✘ Not reachable by then: the seasons planned already reach 10 (55 xp).",
    )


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
        pytest.param(
            (
                replace(TEACHER, abilities=scores(awareness=5, teaching=4)),
                BUSY,
                replace(GIVES, id="latin", season="Summer", activity=teaching(LATIN)),
            ),
            {
                "arts": (ArtXp(art="creo", xp=64),),
                "raw_vis": (MADE,),
                "goals": (replace(AIM, target_score=12, target_year=1220),),
            },
            id="whose teacher has something else to do",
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
    study = vis_study(2)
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
    # So one picked for Summer first is no longer there to read then.
    both = dict.fromkeys(("source 1220 Summer", "source 1220 Spring"), "reading tract")
    form = request(path, FORM)
    again = form.asked(both)
    assert not again.problem
    assert rows(again, "seasons_to_plan") == changed
    made = form.command({each.key: each.now for each in again.questions})
    assert [each.book_id for each in made.parts[:2]] == ["tract", "summa"]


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
