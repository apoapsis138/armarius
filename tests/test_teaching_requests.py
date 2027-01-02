"""Asking to be taught at the Command seam: what an answer may plan for another
player's character, who reads a request, and how one ends (DE pp. 377-378)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    Falls,
    KeepAsIs,
    assert_refused_unchanged,
    made_up_pack,
    new_saga,
    saga_snapshot,
    writer_on,
)
from lesson_kit import (
    ANA,
    AWARENESS,
    BEN,
    CATALOG,
    JULIA,
    LATIN,
    MARCUS,
    OCCITAN,
    OTTO,
    SG,
    VEILED,
    a_saga,
    admit,
    change,
    join,
    magi,
    scores,
    taught,
    teaching,
    trained,
    training,
)
from rules_kit import wound
from season_kit import SPRING, STUDY, advance, planning, plans
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    send_json,
)

from armarius.calendarium import SeasonYear
from armarius.commands import (
    AcceptRequest,
    Actor,
    Advance,
    Applied,
    AskForLesson,
    Command,
    DeclineRequest,
    Delete,
    RecordsRead,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
    WithdrawRequest,
    asked_for,
    status_now,
)
from armarius.port import DeleteCharacterForm
from armarius.port.diary import DiaryAsk, diary_page
from armarius.records import (
    FIRST_YEAR,
    AbilityXp,
    Activity,
    Art,
    BookWork,
    Character,
    Chosen,
    PlanSubject,
    SagaDate,
    Season,
    SeasonPlan,
    TakenEntry,
    TeachingRequest,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.limits import RateLimiter
from armarius.remote.secure import SecureChannel
from armarius.seats import Viewer, seat_view, seen
from armarius.store import SagaReader, SagaStore
from armarius.store.schema import MIGRATIONS
from armarius.store.writer import create

CLEO = Seat("cleo")
SUMMER = SeasonYear("Summer", 1220)
ARTES = PlanSubject(ability_id="ab_artes_liberales")
#: Ben's, who can teach what Marcus asks for.
TUTOR = replace(JULIA, abilities=scores(awareness=5, teaching=1))


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    pupil = replace(MARCUS, id="pupil", name="Piers", owner="ben")
    return a_saga(tmp_path, MARCUS, TUTOR, OTTO, VEILED, pupil)


@pytest.fixture(name="saga_path")
def saga_path_fixture(path: Path) -> Path:
    return path


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        single.admit("cleo", "player")
        yield single


def deleting(path: Path, who: str) -> Delete:
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions([who]))
    return Delete(actor=SG, read=read, character_id=who)


def requests(path: Path) -> list[TeachingRequest]:
    with SagaReader.open(path) as saga:
        return [each.record for each in saga.teaching_requests()]


def done(writer: SingleWriter, asked: Command) -> None:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result


def asking(actor: Actor = ANA, **said: Any) -> AskForLesson:
    usual: dict[str, Any] = {
        "character_id": "marcus",
        "teacher_id": "julia",
        "season": SPRING,
        "activity": taught(),
    }
    return AskForLesson(actor=actor, **(usual | said))


def answer(
    path: Path, kind: Any = AcceptRequest, actor: Actor = BEN, of: str = ""
) -> Command:
    """What `actor` would send of the last request, or the last made of one teacher,
    as it now stands. One that waits comes first."""
    with SagaReader.open(path) as saga:
        found = max(
            saga.teaching_requests(teacher_id=of or None),
            key=lambda each: (each.record.status == "waiting", each.version),
        )
    read = RecordsRead({found.record.id: found.version})
    return kind(actor=actor, read=read, lesson_request_id=found.record.id)


def test_accepting_plans_the_lesson_asked_for_and_only_once(
    path: Path, writer: SingleWriter
):
    """The teacher's player has no say over the student but what was asked."""
    done(writer, asking())
    yes = answer(path)
    done(writer, yes)
    (student,), (teacher,) = plans(path), plans(path, "julia")
    assert (student.activity, student.teacher_id) == (taught(), "julia")
    assert (student.year, student.season) == (1220, "Spring")
    assert teacher.activity is not None
    assert teacher.activity.is_lesson_of(taught())
    assert teacher.activity.subjects == (AWARENESS,)
    assert [each.status for each in requests(path)] == ["accepted"]
    assert_refused_unchanged(writer, path, yes, reason="stale")
    assert_refused_unchanged(writer, path, answer(path), match="no longer waits")


def readers(path: Path) -> list[str]:
    viewers = {
        "ana": Viewer("ana", "player"),
        "ben": Viewer("ben", "player"),
        "cleo": Viewer("cleo", "player"),
        "sg": Viewer("sg", "storyguide"),
        "other": Viewer("other", "storyguide"),
    }
    with SagaReader.open(path) as saga:
        (found,) = saga.teaching_requests()
        return [
            name for name, each in viewers.items() if seen(each, saga, found.record.id)
        ]


def test_only_those_who_ask_and_those_who_answer_read_a_request(
    path: Path, writer: SingleWriter
):
    """Marcus and Julia are both assigned to one storyguide, so the other, who
    reads both of them, reads nothing of what one asked the other."""
    for who in ("marcus", "julia"):
        change(writer, path, who, storyguide_id="sg", known=True)
    done(writer, asking())
    assert readers(path) == ["ana", "ben", "sg"]
    with SagaReader.open(path) as saga:
        sent = {
            who: {each.kind for each in seat_view(saga, Viewer(who, "player")).records}
            for who in ("ana", "cleo")
        }
    assert "teaching_request" in sent["ana"] - sent["cleo"]


def test_a_teacher_hidden_since_is_shown_to_nobody_who_asked(
    path: Path, writer: SingleWriter
):
    """It looks as it would had they died, and opens again once they are known."""
    done(writer, asking(teacher_id="otto"))
    change(writer, path, "otto", known=False, storyguide_id="sg")
    with SagaReader.open(path) as saga:
        (stored,) = saga.teaching_requests()
        shown = [
            each.fields["teacher_id"]
            for each in seat_view(saga, Viewer("ana", "player")).records
            if each.kind == "teaching_request"
        ]
        assert shown == [None]
        assert status_now(saga, stored.record) == "closed"
    assert_refused_unchanged(
        writer, path, answer(path, actor=SG), match="no longer waits"
    )
    change(writer, path, "otto", known=True)
    done(writer, answer(path, actor=SG))


def test_only_the_teachers_side_answers_and_only_the_students_withdraws(
    path: Path, writer: SingleWriter
):
    done(writer, asking())
    for kind, actor in (
        (AcceptRequest, ANA),
        (DeclineRequest, ANA),
        (WithdrawRequest, BEN),
        (AcceptRequest, CLEO),
        (WithdrawRequest, CLEO),
    ):
        refused = assert_refused_unchanged(
            writer, path, answer(path, kind, actor), reason="not permitted"
        )
        absent = kind(actor=actor, read=RecordsRead({"no": 1}), lesson_request_id="no")
        nobody = assert_refused_unchanged(writer, path, absent)
        assert (nobody.reason, nobody.words) == (refused.reason, refused.words)
    withdrawn = answer(path, WithdrawRequest, ANA)
    declined = answer(path, DeclineRequest)
    done(writer, declined)
    assert_refused_unchanged(writer, path, withdrawn, reason="stale")
    done(writer, asking())
    assert [each.status for each in requests(path)] == ["waiting"]
    done(writer, answer(path, WithdrawRequest, ANA))
    assert [each.status for each in requests(path)] == ["withdrawn"]


def test_asking_is_refused_in_the_same_words_for_any_teacher_they_cant_know_of(
    path: Path, writer: SingleWriter
):
    for actor in (BEN, CLEO):
        assert_refused_unchanged(writer, path, asking(actor), reason="not permitted")
    words = {
        assert_refused_unchanged(writer, path, asking(actor, teacher_id=who)).words
        for actor in (ANA, SG)
        for who in ("veiled", "nobody", "marcus", "hall")
    }
    assert words == {"There is no such teacher for them to ask."}
    change(writer, path, "marcus", owner="", known=False, storyguide_id="sg")
    hidden = assert_refused_unchanged(writer, path, asking(SG))
    assert hidden.words == "The players don't know of Marcus, so nobody can be asked."


def test_what_couldnt_be_taught_isnt_asked_for(path: Path, writer: SingleWriter):
    wrong: tuple[tuple[dict[str, Any], str], ...] = (
        ({"activity": STUDY}, "Only a lesson"),
        ({"activity": taught(LATIN)}, "can't teach it"),
        ({"season": SeasonYear("Winter", 1219)}, "is over"),
        ({"season": SeasonYear("Spring", 1400)}, "years"),
    )
    for said, words in wrong:
        assert_refused_unchanged(writer, path, asking(**said), match=words)
    done(writer, planning(path, ANA))
    assert_refused_unchanged(writer, path, asking(), match="already has a plan")


@pytest.mark.parametrize("season", ["Spring", "Autumn"])
def test_what_is_improved_that_year_isnt_asked_for_or_accepted(
    path: Path, season: Season
):
    """One who improves each thing once a year (DE pp. 136-137)."""
    exposure = Activity(name="exposure", subjects=(AWARENESS,))
    _asks_and_improves(path, season, exposure)
    again = asking(season=SUMMER, teacher_id="otto")
    with writer_on(path) as writer:
        admit(writer)
        for each in (answer(path), again):
            assert_refused_unchanged(writer, path, each, match="only once a year")


@pytest.mark.parametrize("season", ["Spring", "Autumn"])
def test_work_only_their_player_may_read_of_doesnt_stop_an_accept(
    path: Path, season: Season
):
    """What comes of a lesson that can't be applied is lost (DE pp. 136-137). Being
    refused would tell the teacher's player what the work is about."""
    work = BookWork(exposure=(AWARENESS,))
    _asks_and_improves(path, season, Activity(name="copying"), work)
    with writer_on(path) as writer:
        admit(writer)
        if season == "Spring":
            again = asking(season=SUMMER, teacher_id="otto")
            assert_refused_unchanged(writer, path, again, match="only once a year")
        done(writer, answer(path))


def _asks_and_improves(
    path: Path, season: Season, does: Activity, work: BookWork | None = None
) -> None:
    once = TakenEntry(id="vf_master_of_none")
    with writer_on(path) as writer:
        admit(writer)
        done(writer, asking(season=SUMMER))
        change(writer, path, "marcus", virtues_and_flaws=(once,))
    plan = SeasonPlan(
        id="",
        character_id="marcus",
        year=1220,
        season=season,
        activity=does,
        work=work,
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.create(plan)


def test_the_arts_picked_as_they_ask_are_those_planned(
    tmp_path: Path,
):
    """Secondary Insight (DE pp. 106-107)."""
    path, creo = magi(tmp_path / "magi", "creo"), taught(PlanSubject(art="creo"))
    forms: tuple[Art, ...] = ("animal", "corpus", "herbam", "vim")
    picked = replace(creo, secondary_insight_arts=forms)
    with writer_on(path) as writer:
        admit(writer)
        for few in ((), forms[:3]):
            refused = asking(activity=replace(creo, secondary_insight_arts=few))
            words = "Pick 4 different Forms"
            assert_refused_unchanged(writer, path, refused, match=words)
        done(writer, asking(activity=picked))
        done(writer, answer(path))
    assert {each.activity for each in plans(path) if each.teacher_id} == {picked}


def test_a_character_has_one_request_of_a_kind_and_only_so_many_waiting(
    path: Path, writer: SingleWriter, monkeypatch: pytest.MonkeyPatch
):
    done(writer, asking())
    assert_refused_unchanged(writer, path, asking(), match="already asked")
    monkeypatch.setattr("armarius.commands.teaching_requests.MOST_REQUESTS", 2)
    done(writer, asking(teacher_id="otto"))
    later = SeasonYear("Summer", 1220)
    assert_refused_unchanged(
        writer, path, asking(season=later), match="already has 2 requests"
    )
    for season in (later, SPRING, later, SPRING):
        done(writer, answer(path, DeclineRequest, SG, of="otto"))
        done(writer, asking(teacher_id="otto", season=season))
    held = sorted(each.status for each in requests(path))
    assert held == ["declined", "waiting", "waiting"]


def test_one_that_may_wait_again_outlasts_those_that_were_answered(
    path: Path, writer: SingleWriter, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr("armarius.commands.teaching_requests.MOST_REQUESTS", 1)
    done(writer, asking())
    done(writer, KeepAsIs(record=replace(TUTOR, known=False, owner="")))
    for year in (1221, 1222, 1223):
        season = SeasonYear("Spring", year)
        done(writer, asking(teacher_id="otto", season=season))
        done(writer, answer(path, DeclineRequest, SG, of="otto"))
    done(writer, KeepAsIs(record=TUTOR))
    with SagaReader.open(path) as saga:
        [kept] = saga.teaching_requests(teacher_id="julia")
        assert status_now(saga, kept.record) == "waiting"


def test_a_request_may_be_for_the_winter_the_calendar_opens_in(tmp_path: Path):
    opening = SeasonYear("Winter", FIRST_YEAR - 1)
    info = replace(INFO, date=SagaDate(year=FIRST_YEAR, month=1, day=1))
    path = new_saga(
        tmp_path,
        replace(MARCUS, covenant_id=None),
        replace(TUTOR, covenant_id=None),
        info=info,
    )
    with writer_on(path) as writer:
        admit(writer)
        done(writer, asking(season=opening))
    assert [asked_for(each) for each in requests(path)] == [opening]


def test_accepting_leaves_a_teacher_and_a_student_who_have_planned_since(
    path: Path, writer: SingleWriter
):
    """A teacher does nothing else in the season (DE p. 378), and nobody's plan is
    written over. Either way the request still waits."""
    done(writer, asking())
    done(writer, planning(path, BEN, who="julia"))
    assert_refused_unchanged(writer, path, answer(path), match="teacher already has")
    done(writer, planning(path, BEN, who="julia", activity=None))
    done(writer, planning(path, ANA))
    refused = assert_refused_unchanged(writer, path, answer(path))
    assert refused.words == "Marcus already has a plan for Spring 1220."
    done(writer, planning(path, ANA, activity=None))
    done(writer, answer(path))


def test_accepting_adds_the_student_to_that_lesson_if_it_has_a_place(
    path: Path, writer: SingleWriter
):
    done(writer, asking())
    # With no score in Teaching, there is a place for one (DE p. 378).
    change(writer, path, "julia", abilities=scores(awareness=5))
    done(writer, planning(path, BEN, who="julia", activity=teaching()))
    given = plans(path, "julia")
    join(writer, path, "pupil", BEN, teacher_id="julia")
    assert_refused_unchanged(writer, path, answer(path), match="no place left")
    done(writer, planning(path, BEN, who="pupil", activity=None))
    done(writer, answer(path))
    assert plans(path, "julia") == given
    assert [each.teacher_id for each in plans(path)] == ["julia"]


def test_a_teachers_player_adds_to_their_lesson_wherever_it_is(
    path: Path, writer: SingleWriter
):
    """Refusing it would tell them that it is somewhere they may not know of."""
    done(writer, asking())
    lesson = planning(path, SG, who="julia", activity=teaching(), place_id="crypt")
    done(writer, lesson)
    done(writer, answer(path))
    assert [(each.teacher_id, each.place_id) for each in plans(path)] == [
        ("julia", "crypt")
    ]


def test_a_request_lapses_or_closes_and_undo_advance_has_it_wait_again(
    path: Path, writer: SingleWriter
):
    def now() -> list[str]:
        with SagaReader.open(path) as saga:
            found = saga.teaching_requests()
            return [status_now(saga, each.record) for each in found]

    done(writer, asking())
    for who in ("marcus", "julia", "pupil"):
        done(writer, planning(path, SG, who=who))
    assert isinstance(advance(writer, path, SG), Applied)
    assert now() == ["lapsed"]
    assert_refused_unchanged(writer, path, answer(path), match="no longer waits")
    assert isinstance(writer.submit(UndoAdvance(actor=SG)).result(10), Applied)
    assert now() == ["waiting"]
    dead = replace(
        TUTOR, dead_on=SagaDate(year=1220, month=3, day=1), death_cause="injury"
    )
    done(writer, KeepAsIs(record=dead))
    assert now() == ["closed"]
    assert isinstance(advance(writer, path, SG), Applied)
    assert now() == ["closed"]
    assert isinstance(writer.submit(UndoAdvance(actor=SG)).result(10), Applied)
    done(writer, KeepAsIs(record=TUTOR))
    assert now() == ["waiting"]
    # The storyguide who runs both now would tell Ben of Marcus by accepting.
    done(writer, KeepAsIs(record=replace(MARCUS, owner="", storyguide_id="sg")))
    assert now() == ["closed"]


def test_deleting_either_of_them_ends_a_request(path: Path, writer: SingleWriter):
    done(writer, asking())
    done(writer, asking(teacher_id="otto"))
    with SagaReader.open(path) as saga:
        before = saga.teaching_requests(teacher_id="otto")[0]
    done(writer, deleting(path, "otto"))
    with SagaReader.open(path) as saga:
        after = saga.get(TeachingRequest, before.record.id)
        assert after == replace(before, record=replace(before.record, teacher_id=None))
        assert status_now(saga, after.record) == "closed"
        says = [
            form.asked({}).says
            for who in ("marcus", "julia")
            if (
                form := DeleteCharacterForm(character_id=who).request(
                    saga, Viewer("sg", "storyguide"), CATALOG
                )
            )
        ]
    assert "Their teaching requests go too." in says[0]
    assert "A request that waits for their answer closes." in says[1]
    done(writer, deleting(path, "marcus"))
    assert requests(path) == []


async def test_two_seats_ask_and_answer_over_the_wire_each_as_themselves(
    host: RemoteHost,
    identity: ident.HostIdentity,
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A message can't say who sent it, nor anything of the lesson but to ask."""
    monkeypatch.setattr(host, "_create_limiter", RateLimiter(1, 60))
    ana, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    ben, ben_pipe, _ = await join_and_sign_in(host, identity.pin, "ben")
    usual = {"request_id": "r", "as_role": "player"}
    ask = usual | {
        "type": "ask_for_lesson",
        "character_id": "marcus",
        "teacher_id": "julia",
        "year": 1220,
        "season": "Spring",
        "activity": {"name": "taught", "subjects": [{"ability_id": "ab_awareness"}]},
    }

    async def said(channel: SecureChannel, message: dict[str, Any]) -> Any:
        await send_json(channel, message)
        answered = await recv_answer(channel)
        return answered.get("status") or answered["code"]

    assert await said(ana, ask | {"actor": "ben"}) == "malformed"
    assert await said(ana, ask | {"year": 10**9}) == "malformed"
    assert requests(path) == []
    assert await said(ana, ask) == "applied"
    assert await said(ana, ask | {"season": "Summer"}) == "rate_limited"

    (waiting,) = requests(path)
    with SagaReader.open(path) as saga:
        read = dict(saga.versions([waiting.id]))
    about = usual | {"lesson_request_id": waiting.id, "read": read}
    accept = about | {"type": "accept_request"}
    assert await said(ben, accept | {"character_id": "otto"}) == "malformed"
    assert await said(ana, accept) == "refused"
    assert await said(ben, about | {"type": "withdraw_request"}) == "refused"
    assert requests(path) == [waiting]
    assert await said(ben, accept) == "applied"
    before = saga_snapshot(path)
    assert await said(ana, about | {"type": "withdraw_request"}) == "refused"
    assert saga_snapshot(path) == before
    assert [each.teacher_id for each in plans(path)] == ["julia"]
    for pipe in (ana_pipe, ben_pipe):
        pipe.close_peer()


def test_a_death_as_the_date_moves_closes_a_request_until_it_is_undone(
    tmp_path: Path,
):
    dying = replace(TUTOR, wounds=(wound("Incapacitating"),), stamina=-3)
    path = a_saga(tmp_path, MARCUS, TUTOR)
    with writer_on(path, dice=Falls(2)) as writer:
        admit(writer)
        done(writer, asking(season=SeasonYear("Summer", 1220)))
        done(writer, KeepAsIs(record=dying))
        with SagaReader.open(path) as saga:
            read = WholeSaga(saga.change_counter)
        summer = SagaDate(year=1220, month=6, day=1)
        done(writer, Advance(actor=SG, read=read, target=summer))
        with SagaReader.open(path) as saga:
            assert saga.get(Character, "julia").record.dead_on
            assert status_now(saga, requests(path)[0]) == "closed"
        assert isinstance(writer.submit(UndoAdvance(actor=SG)).result(10), Applied)
        with SagaReader.open(path) as saga:
            assert status_now(saga, requests(path)[0]) == "waiting"


def test_one_kept_from_teaching_is_asked_in_whichever_language_they_share(
    tmp_path: Path,
):
    """Their first is one the student has no word of."""
    shut: dict[str, Any] = {"id": "vf_shut", "kind": "flaw", "name": "Shut"}
    shut |= {"size": "minor", "category": "general"}
    shut["facts"] = [{"name": "closes", "target": "ab_teaching"}]
    catalog = made_up_pack(tmp_path / "pack", shut, base=CATALOG)
    greek = AbilityXp(id="ab_dead_language", detail="Greek", xp=75)
    abilities = (greek, *scores(awareness=5))
    held = (TakenEntry(id="vf_shut", copy_id="shut"),)
    tutor = replace(TUTOR, abilities=abilities, virtues_and_flaws=held)
    path = a_saga(tmp_path, MARCUS, tutor)
    with writer_on(path, catalog=catalog) as writer:
        admit(writer)
        done(writer, asking())
        done(writer, answer(path))
    assert [each.activity for each in plans(path, "julia")] == [
        teaching(AWARENESS, OCCITAN)
    ]


@pytest.mark.parametrize(
    ("subject", "said"), [(AWARENESS, None), (ARTES, False)], ids=["other", "theirs"]
)
def test_training_accepted_says_whose_subject_only_for_what_they_concentrate_on(
    tmp_path: Path, subject: PlanSubject, said: bool | None
):
    logic = TakenEntry(
        id="vf_academic_concentration",
        copy_id="logic",
        choices=(Chosen(blank="subject", value="logic"),),
    )
    tutor = replace(
        TUTOR,
        abilities=scores(awareness=5, artes_liberales=5),
        virtues_and_flaws=(logic,),
    )
    path = a_saga(tmp_path, MARCUS, tutor)
    with writer_on(path) as writer:
        admit(writer)
        done(writer, asking(activity=trained(subject)))
        done(writer, answer(path))
    assert [each.activity for each in plans(path, "julia")] == [
        training(subject, in_their_subject=said)
    ]


def test_what_is_done_to_a_request_is_in_the_diary_without_its_teacher(
    path: Path, writer: SingleWriter
):
    """Those who read the student's Diary may not know of them."""
    with SagaReader.open(path) as saga:
        before = len(saga.diary())
    done(writer, asking())
    done(writer, answer(path, DeclineRequest))
    done(writer, asking())
    done(writer, answer(path, WithdrawRequest, ANA))
    done(writer, asking())
    done(writer, answer(path))
    done(writer, asking(BEN, character_id="pupil"))
    done(writer, answer(path))
    lesson = "Lessons in Awareness in Spring 1220"
    with SagaReader.open(path) as saga:
        wrote = saga.diary()[before:]
        read = {
            (viewer.id, who): diary_page(
                saga, viewer, DiaryAsk(character_id=who, show_all=True)
            ).count
            for viewer in (Viewer(ANA.id, "player"), Viewer(BEN.id, "player"))
            for who in ("marcus", "julia", "pupil")
        }
    assert {each: lines for each, lines in read.items() if lines} == {
        (ANA.id, "marcus"): 6,
        (BEN.id, "julia"): 1,
        (BEN.id, "pupil"): 2,
    }
    spends = "is to spend Spring 1220 in"
    assert [(each.words, each.about) for each in wrote] == [
        (f"Marcus asked for {lesson}.", {"marcus"}),
        (f"Marcus was declined {lesson}.", {"marcus"}),
        (f"Marcus asked for {lesson}.", {"marcus"}),
        (f"Marcus no longer asks for {lesson}.", {"marcus"}),
        (f"Marcus asked for {lesson}.", {"marcus"}),
        (f"Julia {spends} Teaching Awareness.", {"julia"}),
        (f"Marcus {spends} Lessons in Awareness.", {"marcus"}),
        (f"Piers asked for {lesson}.", {"pupil"}),
        (f"Piers {spends} Lessons in Awareness.", {"pupil"}),
    ]


def test_accepting_writes_nothing_of_the_teachers_if_the_student_is_refused(
    path: Path, writer: SingleWriter
):
    """The one place is kept by a student who waits for the lesson to be given."""
    change(writer, path, "julia", abilities=scores(awareness=5))
    done(writer, planning(path, BEN, who="julia", activity=teaching()))
    join(writer, path, "pupil", BEN, teacher_id="julia")
    done(writer, asking())
    done(writer, planning(path, BEN, who="julia", activity=None))
    assert_refused_unchanged(writer, path, answer(path), match="no place left")


def test_a_saga_from_before_requests_opens_with_none_and_can_keep_one(tmp_path: Path):
    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, month, day, night, change_counter, body, "
            "saga_id) VALUES (1, 1220, 3, 1, 0, 4, '{\"name\": \"Durenmar\"}', 'v41')"
        )
        for record_id in ("marcus", "julia"):
            connection.execute(
                "INSERT INTO record (id, kind, version, changed_at) "
                "VALUES (?, 'character', 2, 2)",
                (record_id,),
            )
            connection.execute(
                "INSERT INTO character (id, owner, body) VALUES (?, '', ?)",
                (record_id, json.dumps({"name": record_id})),
            )

    path = tmp_path / "Durenmar.armarius"
    create(path, seed, MIGRATIONS[:41]).close()
    kept = TeachingRequest(
        id="",
        student_id="marcus",
        teacher_id="julia",
        year=1220,
        season="Spring",
        activity=taught(),
    )
    with SagaStore.open(path) as saga:
        assert saga.teaching_requests() == []
        with saga.write() as tx:
            new = tx.create(kept)
        assert saga.get(Character, "julia").record.name == "julia"
    assert requests(path) == [replace(kept, id=new)]
