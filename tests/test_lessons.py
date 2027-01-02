"""Lessons at the Command seam: who can join one, what a seat may learn of it, and
what a season's end makes of it (DE pp. 377-378)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, diary_read, new_saga, writer_on
from lesson_kit import (
    ANA,
    AWARENESS,
    BEN,
    CRYPT,
    HOME,
    JULIA,
    MARCUS,
    OTHERS,
    OTTO,
    PLAYER,
    SG,
    STORYGUIDE,
    TEACHING_IT,
    VEILED,
    XP,
    a_saga,
    admit,
    change,
    done,
    give,
    join,
    request,
    scores,
    taught,
    teaching,
    trained,
    training,
)
from season_kit import SPRING, advance, planning, plans

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    Delete,
    Desk,
    PlanSeason,
    Put,
    RecordsRead,
    SeasonRuling,
    SetDefaultPlan,
    SingleWriter,
    UndoAdvance,
)
from armarius.port import (
    PlannedSeason,
    character_sheet,
    could_teach,
    joinable_lessons,
    missing_plans,
    planned_seasons,
)
from armarius.port.plan_season import EditSeasonForm
from armarius.records import (
    AbilityXp,
    Activity,
    Character,
    Chosen,
    PlanGain,
    PlanSubject,
    SeasonPlan,
    TakenEntry,
)
from armarius.remote.protocol import (
    PlanSeasonMsg,
    build_command,
    decode_client_message,
)
from armarius.rules import NO_AURA, RuleContext
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader

SUMMER = SeasonYear("Summer", 1220)
NO_SUCH = "There is no such lesson for them to join."
#: What a seat is told of a lesson whose teacher it may not know of.
UNTOLD = "The lesson can't be given as planned."
NO_MORE = " No more of these lessons are planned for them."
CATALOG = load_definitive_edition()
#: Everyone in the lessons these tests plan.
MET = ("marcus", "julia", "otto")
WATCH = Activity(name="exposure", subjects=(AWARENESS,))


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return a_saga(tmp_path, MARCUS, JULIA, OTTO, VEILED)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def planned(
    path: Path, who: str = "marcus", viewer: Viewer = PLAYER
) -> tuple[PlannedSeason, ...]:
    with SagaReader.open(path) as saga:
        found = planned_seasons(saga, viewer, who, CATALOG)
    assert found is not None
    return found


def plan_of(path: Path, who: str) -> SeasonPlan:
    (one,) = plans(path, who)
    return one


def known(path: Path, who: str) -> tuple[AbilityXp, ...]:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).record.abilities


def waited_for(path: Path) -> dict[str, str]:
    with SagaReader.open(path) as saga:
        return {each.name: each.problem for each in missing_plans(saga, CATALOG)}


def everything_told(path: Path, viewer: Viewer) -> str:
    """All that a seat is sent, and every list made for it, but for who teaches a
    lesson planned."""
    with SagaReader.open(path) as saga:
        lists = [
            ask(saga, viewer, "marcus", CATALOG, season)
            for ask in (joinable_lessons, could_teach)
            for season in (SPRING, SUMMER)
        ]
        mine = planned_seasons(saga, viewer, "marcus", CATALOG) or ()
        mine = [replace(each, teacher="") for each in mine]
        return repr(
            (seat_view(saga, viewer), lists, mine, missing_plans(saga, CATALOG))
        )


def test_a_seat_is_told_only_the_name_of_a_teacher_it_cant_read(
    path: Path, writer: SingleWriter
):
    give(writer, path, "veiled", place_id="crypt")
    told = everything_told(path, PLAYER)
    with SagaReader.open(path) as saga:
        assert joinable_lessons(saga, PLAYER, "marcus", CATALOG, SPRING) == ()
        able = could_teach(saga, PLAYER, "marcus", CATALOG, SUMMER)
    assert able is not None
    assert [each.teacher for each in able] == ["Otto"]

    # Their storyguide puts Marcus in it, so his player has a plan with their
    # teacher's name and a blank where its Place is, and may save it again.
    join(writer, path, actor=SG, teacher_id="veiled")
    join(writer, path, teacher_id=None)
    told += everything_told(path, PLAYER)
    (mine,) = planned(path)
    assert (mine.teacher, mine.place, mine.problem) == ("Tytalus", "", "")
    assert [each.teacher for each in planned(path, viewer=OTHERS)] == [""]
    # How long a run it made would tell her how long they teach.
    asked = planning(path, ANA, activity=taught(), until=3)
    assert_refused_unchanged(writer, path, asked, match="Only their storyguide")

    # The teacher can't teach it any more. Everybody the season waits for is
    # known to every seat, and none hears why.
    change(writer, path, "veiled", abilities=scores(awareness=1))
    (mine,) = planned(path)
    assert mine.problem == waited_for(path)["Marcus"] == UNTOLD
    told += everything_told(path, PLAYER)
    refused = assert_refused_unchanged(
        writer, path, planning(path, ANA, activity=taught()), reason="invalid"
    )
    assert refused.words == UNTOLD
    (theirs,) = planned(path, viewer=STORYGUIDE)
    assert theirs.teacher == "Tytalus"
    assert theirs.problem.startswith("Tytalus can't teach it: ")

    # Nor is any seat told that the teacher is gone, whose name goes with them.
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions(["veiled"]))
    done(writer, Delete(actor=SG, read=read, character_id="veiled"))
    (mine,) = planned(path)
    assert mine.teacher == ""
    assert mine.problem == waited_for(path)["Marcus"] == UNTOLD
    told += everything_told(path, PLAYER)
    for secret in ("Tytalus", "veiled", "crypt", "Crypt"):
        assert secret not in told


def test_every_lesson_that_cant_be_joined_is_refused_in_the_same_words(
    path: Path, writer: SingleWriter
):
    give(writer, path, "veiled")
    give(writer, path, "otto", place_id="crypt")
    for teacher_id in (
        "veiled",  # One Ana can't read, who gives it.
        "otto",  # One she can, somewhere she can't.
        "julia",  # One who gives no lesson.
        "marcus",
        "nobody",
        "hall",
        None,
    ):
        for until in (None, 3):
            asked = planning(
                path, ANA, activity=taught(), teacher_id=teacher_id, until=until
            )
            refused = assert_refused_unchanged(writer, path, asked, reason="invalid")
            assert refused.words == NO_SUCH, (teacher_id, until)


def test_a_student_isnt_told_where_a_lesson_moved_to_if_they_cant_read_it(
    path: Path, writer: SingleWriter
):
    give(writer, path, place_id="library")
    join(writer, path)
    give(writer, path, place_id="crypt")
    asked = planning(path, ANA, activity=taught())
    refused = assert_refused_unchanged(writer, path, asked, reason="invalid")
    assert refused.words == NO_SUCH
    assert plan_of(path, "marcus").place_id == "library"
    # She reads that Otto teaches, and is neither told where nor offered it.
    (his,) = planned(path, "otto")
    assert (his.doing, his.place) == ("Teaching Awareness", "")
    with SagaReader.open(path) as saga:
        assert joinable_lessons(saga, PLAYER, "marcus", CATALOG, SPRING) == ()
    assert "crypt" not in everything_told(path, PLAYER)


def test_the_last_place_goes_to_whoever_asks_first(tmp_path: Path):
    # With no score in Teaching, there is a place for one (DE p. 378).
    alone = replace(OTTO, abilities=scores(awareness=5))
    strange = replace(MARCUS, id="strange", abilities=scores(living_language=0))
    path = a_saga(tmp_path, MARCUS, JULIA, alone, strange)
    with writer_on(path) as writer:
        admit(writer)
        give(writer, path)
        # Both read the saga before either asks.
        first, second = (
            planning(path, actor, who=who, activity=taught(), teacher_id="otto")
            for actor, who in ((ANA, "marcus"), (BEN, "julia"))
        )
        done(writer, first)
        assert_refused_unchanged(
            writer, path, second, match="The lesson has no place left."
        )
    with SagaReader.open(path) as saga:
        [row] = list(joinable_lessons(saga, OTHERS, "julia", CATALOG, SPRING) or ())
        # One who couldn't have joined it anyway isn't shown it.
        assert joinable_lessons(saga, PLAYER, "strange", CATALOG, SPRING) == ()
    assert (row.places_left, row.gains) == (0, "")


def test_a_class_learns_less_each_the_more_come_and_their_teacher_is_exposed(
    path: Path, writer: SingleWriter
):
    give(writer, path, place_id="library")
    with SagaReader.open(path) as saga:
        [row] = list(joinable_lessons(saga, PLAYER, "marcus", CATALOG, SPRING) or ())
    # Communication 0 + Teaching 1 + 3, and 6 for an only student.
    assert (row.teacher, row.place, row.places_left, row.gains) == (
        "Otto",
        "A Library",
        5,
        "10 experience in Awareness",
    )
    join(writer, path)
    assert plan_of(path, "marcus").place_id == "library"
    join(writer, path, "julia", BEN)
    (mine,) = planned(path)
    assert (mine.teacher, mine.gains) == ("Otto", "7 experience in Awareness")
    before = [(plans(path, who), known(path, who)) for who in MET]
    assert isinstance(advance(writer, path), Applied)
    assert [known(path, who) for who in MET] != [each for _, each in before]
    for who in ("marcus", "julia"):
        ended = plan_of(path, who)
        assert ended.gains == (PlanGain(subject=AWARENESS, xp=7),)
        assert ended.teacher_id == "otto"
    assert plan_of(path, "otto").gains == (PlanGain(subject=TEACHING_IT, xp=2),)
    assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    assert [(plans(path, who), known(path, who)) for who in MET] == before


def test_a_hidden_teachers_lost_months_are_told_to_no_student(
    path: Path, writer: SingleWriter
):
    """What is gained falls by a third for each (DE p. 379), and nothing says why."""
    away = SeasonRuling(days_away=60)
    give(writer, path, "veiled", place_id="crypt", ruling=away)
    join(writer, path, actor=SG, teacher_id="veiled")
    (mine,) = planned(path)
    assert (mine.gains, mine.lost) == ("4 experience in Awareness", "")
    form = request(path, EditSeasonForm(character_id="marcus", season=SPRING))
    told = [repr(form.asked({})), everything_told(path, PLAYER)]
    done(writer, planning(path, BEN, activity=WATCH, who="julia"))
    assert isinstance(advance(writer, path), Applied)
    assert plan_of(path, "marcus").gains == (PlanGain(subject=AWARENESS, xp=4),)
    with SagaReader.open(path) as saga:
        told.append(repr([each.words for each in diary_read(saga, PLAYER)]))
        kept = " ".join(each.words for each in saga.diary())
    assert "They gained 4 xp" in told[-1]
    for secret in ("crypt", "Crypt", "They lost", "Months lost"):
        assert secret not in " ".join(told)
    assert not re.search(r"days_away\W+60", " ".join(told))
    assert "They lost 2 months of it." in kept


@pytest.mark.parametrize(
    ("lowered", "why"),
    [
        ({"awareness": 1}, "Otto can't teach it: They need a score of 2"),
        ({"awareness": 5, "living_language": 0}, "need one language"),
    ],
)
def test_a_lesson_its_teacher_can_no_longer_give_holds_the_season(
    path: Path, writer: SingleWriter, lowered: dict[str, int], why: str
):
    give(writer, path)
    join(writer, path)
    change(writer, path, "otto", abilities=scores(**lowered))
    (mine,) = planned(path)
    assert why in mine.problem
    assert mine.gains == ""
    untold = f"Marcus can't do what is planned for it: {UNTOLD}"
    assert_refused_unchanged(writer, path, lambda: advance(writer, path), match=untold)


@pytest.mark.parametrize(
    "said",
    [
        {"activity": None},
        {"activity": WATCH},
        {"activity": training(AWARENESS)},
        {"activity": teaching(PlanSubject(ability_id="ab_brawl"))},
        {"place_id": "library"},
    ],
)
def test_a_teacher_may_change_their_plan_and_leaves_the_students_without(
    path: Path, writer: SingleWriter, said: dict[str, Any]
):
    change(writer, path, "otto", abilities=scores(awareness=5, teaching=1, brawl=2))
    give(writer, path)
    join(writer, path)
    give(writer, path, **said)
    (mine,) = planned(path)
    assert mine.problem == "Their teacher doesn't give this lesson now."
    # Saved again, it goes wherever the lesson does now.
    if "place_id" in said:
        join(writer, path, teacher_id=None)
        assert plan_of(path, "marcus").place_id == "library"
    else:
        again = planning(path, ANA, activity=taught())
        assert_refused_unchanged(writer, path, again, match=NO_SUCH)


def test_a_lesson_whose_specialty_is_gone_is_left_out_of_the_list(
    path: Path, writer: SingleWriter
):
    able = scores(awareness=5, teaching=1)
    told = tuple(
        replace(each, specialty="Children") if each.id == "ab_teaching" else each
        for each in able
    )
    change(writer, path, "otto", abilities=told)
    give(writer, path, activity=teaching(with_specialty=True))
    change(writer, path, "otto", abilities=able)
    with SagaReader.open(path) as saga:
        assert joinable_lessons(saga, PLAYER, "marcus", CATALOG, SPRING) == ()


def test_parma_covers_students_until_their_teacher_says_otherwise(
    path: Path, writer: SingleWriter
):
    give(writer, path, parma_covers_students=False)
    give(writer, path)
    assert not plan_of(path, "otto").parma_covers_students
    # A plan for anything else says nothing of it, and nor does a student's.
    give(writer, path, activity=WATCH)
    give(writer, path)
    assert plan_of(path, "otto").parma_covers_students
    give(writer, path, activity=None)
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions(["marcus", "otto"]))
    both = planning(path, SG, activity=taught(), teacher_id="otto", read=read)
    away = SeasonRuling(days_away=5)
    both = replace(both, teaches=teaching(), teacher_ruling=away)
    done(writer, replace(both, parma_covers_students=False))
    assert [plan_of(path, who).days_away for who in ("otto", "marcus")] == [5, 0]
    assert not plan_of(path, "otto").parma_covers_students
    assert plan_of(path, "marcus").parma_covers_students


def test_nobody_teaches_by_default(path: Path, writer: SingleWriter):
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions(["otto"]))
    asked = SetDefaultPlan(
        actor=SG, read=read, character_id="otto", activity=teaching()
    )
    assert_refused_unchanged(writer, path, lambda: writer.submit(asked).result(10))


def test_a_lesson_nobody_joined_holds_only_a_players_own(tmp_path: Path):
    hers = replace(OTTO, id="paula", name="Paula", owner="ana")
    path = a_saga(tmp_path, hers, OTTO)
    with writer_on(path) as writer:
        admit(writer)
        for who, actor in (("paula", ANA), ("otto", SG)):
            give(writer, path, who, actor)
        nobody = "Nobody has joined this lesson."
        assert waited_for(path) == {"Paula": nobody}
        assert planned(path, "paula")[0].problem == nobody
        give(writer, path, "paula", ANA, activity=WATCH)
        assert isinstance(advance(writer, path), Applied)
    # Whom no season waits for does as they do by default.
    assert plan_of(path, "otto").activity == WATCH


def test_one_who_plans_for_both_plans_both_at_once_or_neither(
    path: Path, writer: SingleWriter
):
    def both(actor: Actor, **said: Any) -> PlanSeason:
        with SagaReader.open(path) as saga:
            read = saga.versions(["marcus", "otto"])
        asked: dict[str, Any] = {
            "read": RecordsRead(read),
            "activity": taught(),
            "teacher_id": "otto",
            "teaches": teaching(),
            "place_id": "library",
        }
        return planning(path, actor, **asked | said)

    # Ana plays Marcus alone, and is told no more of Otto than of a stranger.
    for teacher_id in ("otto", "veiled", "nobody"):
        assert_refused_unchanged(
            writer, path, both(ANA, teacher_id=teacher_id), reason="not permitted"
        )
    change(writer, path, "otto", owner="ana")
    # Whose they are is judged as they are when its turn comes.
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, "otto")
    given_up = Put(
        actor=SG,
        read=RecordsRead({"otto": stored.version}),
        record=replace(stored.record, owner="ben"),
        words="Changed.",
    )
    late = both(ANA)
    first, second = writer.submit(given_up), writer.submit(late)
    assert isinstance(first.result(10), Applied)
    assert_refused_unchanged(
        writer, path, lambda: second.result(10), reason="not permitted"
    )
    assert plans(path) == plans(path, "otto") == []
    change(writer, path, "otto", owner="ana")
    # Only the teacher's own storyguide says what of the season they are away.
    away = SeasonRuling(days_away=5)
    assert_refused_unchanged(
        writer, path, both(ANA, teacher_ruling=away), reason="not permitted"
    )
    # Nor do they learn by trying it what else is wrong.
    alone = replace(both(ANA, teacher_ruling=away), teaches=None)
    assert_refused_unchanged(writer, path, alone, reason="not permitted")
    # What stops the student leaves the teacher with no plan either.
    change(writer, path, "marcus", abilities=scores(awareness=5))
    assert_refused_unchanged(writer, path, both(ANA), match="a higher score")
    change(writer, path, "marcus", abilities=scores())
    assert_refused_unchanged(
        writer, path, both(ANA, teaches=training(AWARENESS)), match="isn't the lesson"
    )
    done(writer, both(ANA, times=2))
    theirs, hers = plans(path, "otto"), plans(path)
    assert [each.activity for each in theirs] == [teaching()] * 2
    assert {each.place_id for each in theirs + hers} == {"library"}
    assert {each.teacher_id for each in hers} == {"otto"}
    with SagaReader.open(path) as saga:
        told = [entry.words for entry in diary_read(saga, PLAYER)][-2:]
    assert told == [
        "Otto is to spend 2 seasons from Spring 1220 to Summer 1220 in Teaching"
        " Awareness.",
        "Marcus is to spend 2 seasons from Spring 1220 to Summer 1220 in Lessons in"
        " Awareness.",
    ]
    with SagaReader.open(path) as saga:
        # A line about both would be in the other's Diary too, and hidden with them.
        about = [entry.about for entry in saga.diary()][-2:]
    assert about == [frozenset({"otto"}), frozenset({"marcus"})]
    change(writer, path, "julia", owner="ana")
    more = replace(both(ANA), character_id="julia")
    with SagaReader.open(path) as saga:
        more = replace(more, read=RecordsRead(saga.versions(["julia", "otto"])))
    assert_refused_unchanged(
        writer, path, more, match="Their teacher already has a plan for Spring 1220."
    )


def test_a_new_lesson_may_be_at_a_covenant_whose_place_is_hidden(tmp_path: Path):
    hers = replace(OTTO, owner="ana", covenant_id="home")
    stands = replace(HOME, place_id="crypt")
    path = new_saga(tmp_path, CRYPT, stands, MARCUS, hers)
    with writer_on(path) as writer:
        admit(writer)
        with SagaReader.open(path) as saga:
            read = RecordsRead(saga.versions(["marcus", "otto"]))
        asked = planning(path, ANA, activity=taught(), teacher_id="otto", read=read)
        done(writer, replace(asked, teaches=teaching()))
    assert plan_of(path, "marcus").place_id == "crypt"
    (mine,) = planned(path)
    assert (mine.teacher, mine.place, mine.problem) == ("Otto", "", "")


def test_a_run_of_lessons_lasts_as_long_as_its_teacher_gives_them(
    path: Path, writer: SingleWriter
):
    done(writer, planning(path, BEN, who="julia", activity=WATCH, times=2))
    give(writer, path, times=2)
    refused = planning(path, ANA, activity=taught(), teacher_id="otto", times=3)
    assert_refused_unchanged(writer, path, refused, match=NO_SUCH)
    join(writer, path, until=3)
    assert [each.season for each in plans(path)] == ["Spring", "Summer"]
    assert isinstance(advance(writer, path), Applied)
    give(writer, path, season=SeasonYear("Spring", 1221))
    assert isinstance(advance(writer, path), Applied)
    # Their goal is still to come, and no season before then has the lesson.
    assert [(each.season, each.year) for each in plans(path)] == [
        ("Spring", 1220),
        ("Summer", 1220),
        ("Spring", 1221),
    ]
    assert plans(path)[-1].teacher_id == "otto"


def test_a_run_of_lessons_that_ends_says_only_that_no_more_are_planned(
    path: Path, writer: SingleWriter
):
    done(writer, planning(path, BEN, who="julia", activity=WATCH))
    give(writer, path)
    join(writer, path, until=3)
    assert isinstance(advance(writer, path), Applied)
    with SagaReader.open(path) as saga:
        told = [each.words for each in saga.diary() if "Marcus spent" in each.words]
    assert [each.endswith(NO_MORE) for each in told] == [True]


@pytest.mark.parametrize("stops", ["planned", "full"])
def test_a_run_until_done_stops_at_a_season_it_cant_be_learned_in(
    tmp_path: Path, stops: str
):
    alone = replace(OTTO, abilities=scores(awareness=5))
    path = a_saga(tmp_path, MARCUS, JULIA, alone)
    with writer_on(path) as writer:
        admit(writer)
        if stops == "planned":
            give(writer, path)
            done(writer, planning(path, ANA, SUMMER, WATCH))
        else:
            give(writer, path, times=2)
            join(writer, path, "julia", BEN, season=SUMMER)
        join(writer, path, until=3)
        mine = [each for each in plans(path) if each.activity == taught()]
        assert [each.season for each in mine] == ["Spring"]


@pytest.mark.parametrize(
    ("first", "then"), [("library", "hall"), ("library", None), ("crypt", "hall")]
)
def test_a_run_goes_on_wherever_its_teacher_teaches_next(
    path: Path, writer: SingleWriter, first: str, then: str | None
):
    done(writer, planning(path, BEN, who="julia", activity=WATCH))
    give(writer, path, place_id=first)
    give(writer, path, season=SUMMER, place_id="crypt")
    give(writer, path, season=SeasonYear("Spring", 1221), place_id=then)
    if first == "crypt":
        join(writer, path, actor=SG)
        asked = planning(path, ANA, activity=taught(), until=3)
        assert_refused_unchanged(writer, path, asked, match="Only their storyguide")
        join(writer, path, actor=SG, until=3)
        done(writer, planning(path, SG, SUMMER, None))
    else:
        join(writer, path, until=3)
    assert [each.season for each in plans(path)] == ["Spring"]
    assert isinstance(advance(writer, path), Applied)
    # Nobody tells Ana of the crypt.
    assert [(each.year, each.place_id) for each in plans(path)] == [
        (1220, first),
        (1221, then),
    ]


def test_a_run_doesnt_follow_a_teacher_its_player_cant_read(
    path: Path, writer: SingleWriter
):
    done(writer, planning(path, BEN, who="julia", activity=WATCH))
    give(writer, path, place_id="library")
    give(writer, path, season=SUMMER, place_id="library")
    join(writer, path, until=5)
    (_, later) = plans(path)
    done(writer, planning(path, SG, SUMMER, None))
    change(writer, path, "otto", known=False)
    # She keeps the goal she gave it while she knew of him.
    join(writer, path, teacher_id=None, later=True)
    assert plans(path)[0].goal == later.goal == 5
    assert isinstance(advance(writer, path), Applied)
    assert [each.season for each in plans(path)] == ["Spring"]
    with SagaReader.open(path) as saga:
        told = [each.words for each in saga.diary() if "Marcus spent" in each.words]
    # The same words as for a teacher who planned no more.
    assert [each.endswith(NO_MORE) for each in told] == [True]


def test_lessons_with_a_teacher_their_player_cant_read_are_of_a_number_of_seasons(
    path: Path, writer: SingleWriter
):
    """Where a run until done stopped would tell her how long he goes on."""
    give(writer, path, "veiled", times=2)
    asked = planning(path, SG, activity=taught(), teacher_id="veiled")
    refused = assert_refused_unchanged(
        writer, path, replace(asked, until=5), reason="invalid"
    )
    assert refused.words == (
        "Their player doesn't know of this teacher, so plan these lessons for a "
        "number of seasons."
    )
    done(writer, replace(asked, times=2))
    assert [(each.season, each.goal) for each in plans(path)] == [
        ("Spring", None),
        ("Summer", None),
    ]

    # Nor does a run made with a teacher she knows go on with this one.
    done(writer, planning(path, SG, SUMMER, None))
    done(writer, planning(path, SG, SPRING, None))
    give(writer, path, times=2)
    join(writer, path, until=5)
    asked = planning(path, SG, activity=taught(), teacher_id="veiled", later=True)
    again = assert_refused_unchanged(writer, path, asked, reason="invalid")
    assert again.words == refused.words


@pytest.mark.parametrize(
    ("teacher", "student", "goes_on"),
    [
        # Every seat reads a character who has a player, known or not.
        (replace(OTTO, owner="ben"), MARCUS, True),
        # No player reads the student, so none learns of the teacher from them.
        (OTTO, replace(MARCUS, owner=""), True),
        # Everyone reads this one, whom nobody plays either.
        (OTTO, replace(MARCUS, owner="", known=True), False),
    ],
    ids=["a player's teacher", "a hidden student", "a known student"],
)
def test_a_run_goes_on_with_a_teacher_if_that_tells_no_player_of_them(
    tmp_path: Path, teacher: Character, student: Character, goes_on: bool
):
    path = a_saga(tmp_path, student, teacher)
    with writer_on(path) as writer:
        admit(writer)
        give(writer, path)
        join(writer, path, actor=SG, until=3)
        change(writer, path, "otto", known=False)
        give(writer, path, season=SUMMER)
        assert [each.season for each in plans(path)] == ["Spring"]
        assert isinstance(advance(writer, path), Applied)
        seasons = ["Spring", "Summer"] if goes_on else ["Spring"]
        assert [each.season for each in plans(path)] == seasons


def test_the_lists_put_their_own_place_first_and_can_be_narrowed(
    tmp_path: Path,
):
    near = replace(OTTO, id="zoe", name="Zoe", covenant_id="home")
    brawler = replace(OTTO, id="bruno", name="Bruno", abilities=scores(brawl=2))
    smith = PlanSubject(ability_id="ab_craft", detail="Smith")
    barred = (
        Chosen(blank="abilities", value="named"),
        Chosen(blank="name of the group", value="Letters"),
        Chosen(blank="abilities in it", value="ab_teaching"),
    )
    fabia = replace(
        OTTO,
        id="fabia",
        name="Fabia",
        abilities=(*scores(), AbilityXp(id="ab_craft", detail="Smith", xp=XP[3])),
        virtues_and_flaws=(TakenEntry(id="vf_ability_block", choices=barred),),
    )
    path = a_saga(tmp_path, MARCUS, JULIA, OTTO, VEILED, near, brawler, fabia)
    with writer_on(path) as writer:
        admit(writer)
        brawl = PlanSubject(ability_id="ab_brawl")
        give(writer, path, "otto", place_id="library")
        give(writer, path, "zoe")
        give(writer, path, "bruno", activity=training(brawl), season=SUMMER)
        give(writer, path, "zoe", activity=WATCH, season=SUMMER)
        give(writer, path, "fabia", activity=training(smith), season=SUMMER)
    with SagaReader.open(path) as saga:
        rows = joinable_lessons(saga, PLAYER, "marcus", CATALOG, SPRING) or ()
        assert [(each.teacher, each.place) for each in rows] == [
            ("Zoe", "The Hall"),
            ("Otto", "A Library"),
        ]
        assert joinable_lessons(saga, PLAYER, "marcus", CATALOG, SPRING, brawl) == ()
        able = could_teach(saga, PLAYER, "marcus", CATALOG, SUMMER) or ()
        assert [(each.teacher, each.their_season) for each in able] == [
            ("Zoe", "Exposure to Awareness"),
            ("Otto", ""),
        ]
        in_spring = could_teach(saga, PLAYER, "marcus", CATALOG, SPRING, brawl) or ()
        assert [(each.teacher, each.activities) for each in in_spring] == [
            ("Bruno", (taught(brawl), trained(brawl)))
        ]
        loud = PlanSubject(ability_id="ab_craft", detail="SMITH")
        craft = joinable_lessons(saga, PLAYER, "marcus", CATALOG, SUMMER, loud) or ()
        assert [each.teacher for each in craft] == ["Fabia"]
        # Kept from Teaching, she may still be exposed to what she speaks.
        by_fabia = could_teach(saga, PLAYER, "marcus", CATALOG, SPRING, loud) or ()
        assert [(each.teacher, each.activities) for each in by_fabia] == [
            ("Fabia", (taught(loud), trained(loud)))
        ]
        # Ana reads Julia, and plans nothing for her.
        for ask in (joinable_lessons, could_teach):
            assert ask(saga, PLAYER, "julia", CATALOG, SPRING) is None


def chapter(path: Path, who: str, viewer: Viewer) -> dict[str, Any]:
    """The Planning chapter of their sheet, by section."""
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, who, CATALOG)
    assert sheet is not None
    return {each.key: each for each in sheet.sections}


def test_the_planning_chapter_shows_lessons(path: Path, writer: SingleWriter):
    give(writer, path, place_id="library")
    join(writer, path)
    change(writer, path, "julia", abilities=scores(awareness=5))
    give(writer, path, "julia", actor=BEN, activity=training(AWARENESS), season=SUMMER)
    join(writer, path, activity=trained(AWARENESS), season=SUMMER, teacher_id="julia")

    student = chapter(path, "marcus", PLAYER)
    this = dict(each.cells for each in student["this_season"].entries)
    assert this["Activity"] == "Taught"
    assert this["Subject"] == "Awareness"
    assert this["Would give"].startswith("Awareness +")
    assert this["Place"] == "A Library"
    (taught_row,) = [e for e in student["seasons"].entries if e.key == str(SPRING)]
    assert taught_row.season.kind == "study"
    assert taught_row.details.note == "DE p. 378: Taught."
    (ahead, *_) = student["seasons_ahead"].entries
    assert ahead.cells[1] == "Trained"

    teacher = chapter(path, "otto", STORYGUIDE)
    this = dict(each.cells for each in teacher["this_season"].entries)
    assert (this["Activity"], this["Subject"]) == ("Teaching", "Awareness")
    assert this["Would give"] == "Teaching +2 xp"
    assert teacher["seasons"].entries[0].season.kind == "writing"
    (ahead, *_) = chapter(path, "julia", OTHERS)["seasons_ahead"].entries
    assert (ahead.cells[1], ahead.cells[3]) == ("Training", "+2 xp")
    give(writer, path, season=SUMMER, place_id="library")
    done(writer, planning(path, SG, SUMMER, None))
    join(writer, path, season=SUMMER)
    (ahead, *_) = chapter(path, "otto", STORYGUIDE)["seasons_ahead"].entries
    assert (ahead.cells[1], ahead.cells[3]) == ("Teaching", "Teaching +2 xp")

    same = student["seasons_ahead"].entries[1].acts[-1]
    assert (same.label, same.why_not) == ("Same as Last Season", "")


def test_what_a_form_asks_first_is_what_planning_refuses(
    path: Path, writer: SingleWriter
):
    done(writer, planning(path, ANA, activity=WATCH))
    with SagaReader.open(path) as saga:
        who = saga.get(Character, "marcus").record
        context = RuleContext(
            saga=saga.info(), character=who, aura=NO_AURA, catalog=CATALOG
        )
    for asked in (
        planning(path, SG, activity=WATCH, teacher_id="otto"),
        planning(path, SG, activity=None, ruling=SeasonRuling(days_away=5)),
    ):
        refused = assert_refused_unchanged(writer, path, asked, reason="invalid")
        said = asked.why_not(context, plans(path))
        assert said is not None
        assert str(said) == refused.words


def test_a_sheet_names_a_teacher_its_reader_cant_read_and_says_no_more(
    path: Path, writer: SingleWriter
):
    give(writer, path, "veiled", place_id="crypt")
    join(writer, path, actor=SG, teacher_id="veiled")
    change(writer, path, "veiled", abilities=())
    sections = chapter(path, "marcus", PLAYER)
    facts = [each.cells for each in sections["this_season"].entries]
    assert [label for label, _ in facts[:5]] == [
        "Activity",
        "Subject",
        "Teacher",
        "Would give",
        "Place",
    ]
    assert facts[2] == ("Teacher", "Tytalus")
    said = repr(sections)
    assert UNTOLD in said
    # Once under This Season and once in the Inspector's details of the plan.
    assert said.count("Tytalus") == 2 and "The Crypt" not in said
    assert "veiled" not in said and "crypt" not in said


def test_a_lesson_changed_on_the_form_moves_to_where_the_form_says(
    path: Path, writer: SingleWriter
):
    give(writer, path, place_id="library")
    join(writer, path)
    with SagaReader.open(path) as saga:
        form = EditSeasonForm(character_id="marcus", season=SPRING)
        request: Any = form.request(saga, PLAYER, CATALOG)
    first = {each.key: each.now for each in request.asked({}).questions}
    assert first["activity"] == "taught" and "place" not in first
    instead = {"activity": "exposure"}
    asked = {each.key: each.now for each in request.asked(instead).questions} | instead
    assert asked["place"] == "hall"
    answers = asked | {"place": "library", "first": "ab_living_language occitan"}
    done(writer, request.command(answers))
    assert plan_of(path, "marcus").place_id == "library"


def test_a_seat_joins_and_gives_a_lesson_over_the_wire():
    asked: dict[str, Any] = {
        "type": "plan_season",
        "request_id": "r1",
        "character_id": "marcus",
        "read": {"marcus": 1, "otto": 1},
        "as_role": "player",
        "year": 1220,
        "season": "Spring",
        "activity": {"name": "taught", "subjects": [{"ability_id": "ab_awareness"}]},
        "teacher_id": "otto",
        "parma_covers_students": False,
        "teaches": {
            "name": "teaching",
            "subjects": [{"ability_id": "ab_awareness"}],
            "exposure": [{"ability_id": "ab_teaching"}],
            "with_specialty": True,
        },
        "teacher_ruling": {"days_away": 5, "work_excused": True},
    }
    message = decode_client_message(json.dumps(asked).encode())
    assert isinstance(message, PlanSeasonMsg)
    assert build_command(message, "ana") == PlanSeason(
        actor=ANA,
        read=RecordsRead({"marcus": 1, "otto": 1}),
        character_id="marcus",
        season=SPRING,
        activity=taught(),
        teacher_id="otto",
        parma_covers_students=False,
        teaches=teaching(with_specialty=True),
        teacher_ruling=SeasonRuling(days_away=5, work_excused=True),
    )
