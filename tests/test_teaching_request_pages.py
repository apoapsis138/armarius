"""Requests to be taught as the sheet and Needs You have them, and what their
buttons do, for whoever asked and whoever answers."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import KeepAsIs, assert_refused_unchanged, writer_on
from lesson_kit import (
    ANA,
    AWARENESS,
    BEN,
    CATALOG,
    JULIA,
    LATIN,
    MARCUS,
    OTHERS,
    OTTO,
    PLAYER,
    SG,
    STORYGUIDE,
    TEACHING_IT,
    VEILED,
    a_saga,
    admit,
    change,
    done,
    give,
    join,
    magi,
    person,
    planning_for,
    request,
    scores,
    table,
    taught,
    teaching,
    trained,
)
from season_kit import SPRING, advance, planning, plans
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
)
from test_remote_pages import Seat, act_named, everything_sent

from armarius.calendarium import SeasonYear
from armarius.commands import Applied, AskForLesson, Command, SingleWriter
from armarius.port import Entry, character_sheet, needs_you
from armarius.port.forms import Act, Asked
from armarius.records import (
    Activity,
    BookWork,
    PlanSubject,
    SagaDate,
    SeasonPlan,
    TakenEntry,
    TeachingRequest,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.page_asks import AskForm, Made, SubmitForm
from armarius.seats import TABLE, Viewer
from armarius.store import SagaReader, SagaStore

TUTOR = replace(JULIA, abilities=scores(awareness=5, teaching=1, dead_language=5))
SUMMER, FALL = SeasonYear("Summer", 1220), SeasonYear("Autumn", 1220)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return a_saga(tmp_path, MARCUS, TUTOR, OTTO, VEILED)


@pytest.fixture(name="saga_path")
def saga_path_fixture(path: Path) -> Path:
    return path


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def sent(writer: SingleWriter, command: Command) -> None:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result


def asked(
    writer: SingleWriter,
    of: str = "julia",
    activity: Activity | None = None,
    season: SeasonYear = SPRING,
) -> None:
    sent(
        writer,
        AskForLesson(
            actor=ANA,
            character_id="marcus",
            teacher_id=of,
            season=season,
            activity=activity or taught(),
        ),
    )


def section(path: Path, key: str, viewer: Viewer = PLAYER) -> tuple[Entry, ...]:
    """What that section of Marcus's sheet lists; nothing if it has none."""
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, "marcus", CATALOG)
    assert sheet is not None
    found = [each.entries for each in sheet.sections if each.key == key]
    return found[0] if found else ()


def made(path: Path, viewer: Viewer = PLAYER) -> tuple[Entry, ...]:
    return section(path, "teaching_requests", viewer)


def waiting(path: Path, viewer: Viewer = OTHERS) -> tuple[Entry, ...]:
    with SagaReader.open(path) as saga:
        groups = needs_you(saga, viewer, CATALOG)
    found = [each for each in groups if each.key == "teaching_requests"]
    return found[0].listed.entries if found else ()


def press(
    writer: SingleWriter, path: Path, act: Act, viewer: Viewer, says: str = ""
) -> None:
    """Agree to what that button asks, which is nothing but what it `says`."""
    form = request(path, act.form, viewer)
    assert (form.asked().questions, form.asked().advice) == ((), says)
    sent(writer, form.build({}))


def test_a_request_is_listed_for_its_asker_until_its_season_is_over(
    path: Path, writer: SingleWriter
):
    asked(writer, activity=trained(LATIN), season=SUMMER)
    asked(writer)
    asked(writer, of="otto")
    spring = {each.cells[1]: each for each in made(path)[:2]}
    assert made(path)[2].cells == (
        "Summer 1220",
        "Julia",
        "Dead Language: Latin (Training)",
        "Waiting",
    )
    first, waits = (each.cells for each in section(path, "this_season")[:2])
    assert first == ("Activity", "No plan yet")
    assert waits[0] == "Waiting on"
    assert set(waits[1].split("; ")) == {"Julia: Awareness", "Otto: Awareness"}
    for nobody in (OTHERS, TABLE):
        assert made(path, nobody) == ()
        shown = section(path, "this_season", nobody)
        assert "Waiting on" not in {each.cells[0] for each in shown}

    press(writer, path, spring["Julia"].acts[0], PLAYER)
    (of_otto,) = [each for each in waiting(path, STORYGUIDE) if "Otto" in each.cells]
    press(writer, path, of_otto.acts[1], STORYGUIDE)
    done(writer, planning(path, ANA, SUMMER))
    shown = [(*each.cells[1::2], len(each.acts)) for each in made(path)]
    blocked = ("Julia", "☞ Your own plan blocks it", 1)
    assert shown == [("Otto", "✘ Declined", 0), blocked]

    for season in (SPRING, SUMMER, FALL):
        done(writer, planning(path, BEN, season, who="julia"))
        if season != SUMMER:
            done(writer, planning(path, ANA, season))
    for answer in (["☞ Your own plan blocks it"], ["Lapsed"], []):
        assert isinstance(advance(writer, path, SG), Applied)
        assert [each.cells[3] for each in made(path)] == answer


def test_only_whoever_plays_or_runs_the_teacher_has_a_request_to_answer(
    path: Path, writer: SingleWriter
):
    asked(writer)
    (row,) = waiting(path)
    assert row.cells == ("Marcus", "Awareness", "Spring 1220", "Julia")
    assert [each.label for each in row.acts] == ["Accept", "Decline"]
    assert row.acts[0].in_full == "Accept: Marcus, Awareness, Spring 1220, Julia"
    assert waiting(path, STORYGUIDE) == (row,)
    for nobody in (PLAYER, TABLE, Viewer("cai", "player")):
        assert waiting(path, nobody) == ()
        with SagaReader.open(path) as saga:
            form = row.acts[0].form.request(saga, nobody, CATALOG)
        assert (form is None) == (nobody != PLAYER)
    dead = replace(
        TUTOR, dead_on=SagaDate(year=1220, month=3, day=1), death_cause="injury"
    )
    sent(writer, KeepAsIs(record=dead))
    assert waiting(path) == ()
    assert made(path)[0].cells[3] == "Closed"
    sent(writer, KeepAsIs(record=TUTOR))
    press(writer, path, waiting(path)[0].acts[0], OTHERS)
    assert [each.teacher_id for each in plans(path)] == ["julia"]
    assert waiting(path) == made(path) == ()


def test_accepting_warns_of_a_hidden_name_only_whoever_knows_of_them(
    path: Path, writer: SingleWriter
):
    asked(writer, of="otto")
    give(writer, path, "otto", SG)
    change(writer, path, "veiled", abilities=scores())
    join(writer, path, "veiled", SG)
    (row,) = waiting(path, STORYGUIDE)
    with SagaReader.open(path) as saga:
        other = row.acts[0].form.request(saga, Viewer("other", "storyguide"), CATALOG)
    assert other is not None and not other.asked().advice
    assert request(path, row.acts[1].form, STORYGUIDE).confirm == "Decline"
    told = "☞ Marcus's player will know Tytalus by name. Nothing else of theirs is"
    press(writer, path, row.acts[0], STORYGUIDE, f"{told} shown.")


def test_accepting_is_refused_if_it_would_tell_more_than_was_agreed_to(
    path: Path, writer: SingleWriter
):
    """Somebody hidden joins the lesson while the question is open."""
    asked(writer, of="otto")
    give(writer, path, "otto", SG)
    change(writer, path, "veiled", abilities=scores())
    (row,) = waiting(path, STORYGUIDE)
    form = request(path, row.acts[0].form, STORYGUIDE)
    assert not form.asked().advice
    join(writer, path, "veiled", SG)
    assert_refused_unchanged(writer, path, form.build({}), match="warned of")
    again = request(path, row.acts[0].form, STORYGUIDE)
    assert "Tytalus" in again.asked().advice
    sent(writer, again.build({}))


def test_accepting_warns_of_one_who_waits_for_the_lesson_where_it_would_be(
    path: Path, writer: SingleWriter
):
    """Their own plan is left from when the lesson was given there before. Agreeing
    that one player is told isn't agreeing to whoever plays the student since."""
    change(writer, path, "otto", covenant_id="home")
    change(writer, path, "veiled", abilities=scores())
    give(writer, path, "otto", SG)
    join(writer, path, "veiled", SG)
    done(writer, planning(path, SG, who="otto", activity=None))
    asked(writer, of="otto")
    (row,) = waiting(path, STORYGUIDE)
    form = request(path, row.acts[0].form, STORYGUIDE)
    assert "Tytalus" in form.asked().advice
    change(writer, path, "marcus", owner="ben")
    assert_refused_unchanged(writer, path, form.build({}), match="warned of")
    sent(writer, request(path, row.acts[0].form, STORYGUIDE).build({}))


@pytest.mark.parametrize("who", ["marcus", "otto"])
def test_nobody_is_warned_if_either_improves_it_once_a_year_and_has(
    path: Path, writer: SingleWriter, who: str
):
    """DE pp. 136-137."""
    change(writer, path, "otto", covenant_id="home")
    change(writer, path, "veiled", abilities=scores())
    give(writer, path, "otto", SG)
    join(writer, path, "veiled", SG)
    done(writer, planning(path, SG, who="otto", activity=None))
    asked(writer, of="otto")
    subject = AWARENESS if who == "marcus" else TEACHING_IT
    learns = Activity(name="exposure", subjects=(subject,))
    done(writer, planning(path, SG, SUMMER, learns, who))
    (row,) = waiting(path, STORYGUIDE)
    assert "Tytalus" in request(path, row.acts[0].form, STORYGUIDE).asked().advice
    once = TakenEntry(id="vf_master_of_none")
    change(writer, path, who, virtues_and_flaws=(once,))
    form = request(path, row.acts[0].form, STORYGUIDE)
    assert not form.asked().advice
    assert_refused_unchanged(writer, path, form.build({}), match="once a year")


@pytest.mark.parametrize("is_given", [True, False])
def test_nothing_tells_a_teachers_player_what_their_students_work_is_about(
    tmp_path: Path, is_given: bool
):
    """Marcus improves each thing once a year (DE pp. 136-137), and is to copy a book
    the season before. Ana alone is told that the lesson will give nothing."""
    once = TakenEntry(id="vf_master_of_none")
    marcus = replace(MARCUS, virtues_and_flaws=(once,))
    nell = person("nell", "Nell", owner="ben", known=True)
    lesson: dict[str, Any] = {"year": 1220, "season": "Summer", "place_id": "hall"}
    gives = SeasonPlan(id="g", character_id="julia", activity=teaching(), **lesson)
    joins = replace(
        gives, id="j", character_id="nell", activity=taught(), teacher_id="julia"
    )

    def told(folder: str, *exposure: PlanSubject) -> dict[str, list[str]]:
        path = a_saga(tmp_path / folder, marcus, TUTOR, nell)
        copies = SeasonPlan(
            id="c",
            character_id="marcus",
            year=1220,
            season="Spring",
            activity=Activity(name="copying"),
        )
        found: dict[str, list[str]] = {"ana": [], "ben": []}
        with writer_on(path) as writer:
            admit(writer)
            asked(writer, season=SUMMER)
        with SagaStore.open(path) as saga, saga.write() as tx:
            tx.put(replace(copies, work=BookWork(exposure=exposure)))
            for each in (gives, joins) if is_given else ():
                tx.put(each)
        with writer_on(path) as writer:
            admit(writer)
            for stage in ("waiting", "accepted"):
                if stage == "accepted":
                    (row,) = waiting(path)
                    form = request(path, row.acts[0].form, OTHERS)
                    answered = writer.submit(form.build({})).result(10)
                    assert isinstance(answered, Applied) and answered.event
                    found["ben"] += sorted(answered.event.records)
                    found["ben"].append(repr(replace(answered, event=None)))
                with SagaReader.open(path) as saga:
                    for viewer in (PLAYER, OTHERS):
                        found[viewer.id].append(everything_sent(saga, writer, viewer))
        return {
            who: [re.sub("[0-9a-f]{8,}", "#", each) for each in sent]
            for who, sent in found.items()
        }

    same, other = told("same", AWARENESS), told("other", LATIN)
    assert same["ben"] == other["ben"]
    why = "Master of None lets them improve Awareness by study only once a year."
    assert why in same["ana"][-1]
    assert why not in other["ana"][-1]


def test_nobody_is_warned_of_a_name_that_accepting_would_not_tell(
    path: Path, writer: SingleWriter
):
    change(writer, path, "otto", abilities=scores(awareness=5))
    asked(writer, of="otto")
    give(writer, path, "otto", SG)
    change(writer, path, "veiled", abilities=scores())
    (row,) = waiting(path, STORYGUIDE)

    def warned() -> str:
        return request(path, row.acts[0].form, STORYGUIDE).asked().advice

    # It has the one place.
    join(writer, path, "veiled", SG)
    assert not warned()
    change(writer, path, "otto", abilities=scores(awareness=5, teaching=1))
    assert warned()
    done(writer, planning(path, ANA))
    assert not warned()


def test_a_teacher_somebody_else_runs_is_asked_from_plan_season(
    path: Path, writer: SingleWriter
):
    """The same subject waits however it would be taught, and another season or
    subject can still be asked for. Nobody is asked for a season already planned, or
    for somebody the players don't know of."""

    def last(who: str = "marcus", viewer: Viewer = PLAYER, **said: str) -> list[object]:
        form = request(path, planning_for(who), viewer)
        listed = table(form.asked({"activity": "taught"} | said), "could_teach")
        return [
            (*each.cells[:2], *each.cells[4:], *(x.label for x in each.acts))
            for each in listed.entries
        ]

    about, otto = "Awareness", ("Otto", "Awareness", "Ask")
    latin = ("Julia", "Dead Language: Latin", "Ask")
    assert last() == [("Julia", about, "Ask"), latin, otto]
    asked = request(path, planning_for()).asked({"activity": "taught"})
    act = table(asked, "could_teach").entries[0].acts[0]
    press(writer, path, act, PLAYER)
    assert (made(path)[0].cells, plans(path)) == (
        ("Spring 1220", "Julia", about, "Waiting"),
        [],
    )
    assert last() == [("Julia", about, "Waiting"), latin, otto]
    assert ("Julia", about, "Waiting") in last(activity="trained")
    assert last(season="1220 Summer")[0] == ("Julia", about, "Ask")
    with SagaReader.open(path) as saga:
        for other in (OTHERS, TABLE):
            assert act.form.request(saga, other, CATALOG) is None
    change(writer, path, "veiled", abilities=scores())
    assert {each[2:] for each in last("veiled", STORYGUIDE)} <= {(), ("Plan",)}


def test_one_with_secondary_insight_picks_its_arts_as_they_ask(tmp_path: Path):
    """DE pp. 106-107. They are asked about no Ability."""
    path = magi(tmp_path / "magi", "rego")
    asked = request(path, planning_for()).asked({"activity": "taught"})
    acts = {each.cells[1]: each.acts[0] for each in table(asked, "could_teach").entries}
    form = request(path, acts["Rego"].form)
    keys = [f"insight_{nth}" for nth in range(4)]
    assert [each.key for each in form.asked().questions] == keys
    same = form.asked(dict.fromkeys(keys, "vim"))
    assert same.problem == "Pick 4 different Forms for Secondary Insight."
    forms = ("animal", "corpus", "herbam", "vim")
    with writer_on(path) as writer:
        admit(writer)
        sent(writer, form.build(dict(zip(keys, forms, strict=True))))
        with SagaReader.open(path) as saga:
            (waits,) = (each.record for each in saga.teaching_requests())
        assert waits.activity.secondary_insight_arts == forms
        press(writer, path, acts["Awareness"], PLAYER)


def test_a_player_is_asked_by_a_character_only_a_storyguide_runs(
    path: Path, writer: SingleWriter
):
    sent(
        writer,
        AskForLesson(
            actor=SG,
            character_id="otto",
            teacher_id="julia",
            season=SPRING,
            activity=taught(LATIN),
        ),
    )
    assert [each.cells[0] for each in waiting(path)] == ["Otto"]


def test_a_teacher_hidden_since_is_not_named_on_the_sheet_of_who_asked(
    path: Path, writer: SingleWriter
):
    asked(writer, of="otto")
    change(writer, path, "otto", known=False, storyguide_id="sg")
    (row,) = made(path)
    assert (row.cells, row.acts) == (("Spring 1220", "—", "Awareness", "Closed"), ())
    for who, actor in (("marcus", ANA), ("julia", BEN)):
        done(writer, planning(path, actor, who=who))
    assert isinstance(advance(writer, path, SG), Applied)
    assert made(path) == (row,)
    with SagaReader.open(path) as saga:
        (kept,) = saga.find(TeachingRequest)
    assert kept.record.status == "waiting"


async def test_plan_season_says_it_waits_once_a_seat_has_asked_from_it(
    host: RemoteHost, identity: ident.HostIdentity, path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    seat = Seat(channel)
    opened = await seat.open(act_named(await seat.sheet("marcus"), "Plan Spring 1220"))

    async def first() -> Entry:
        choosing = AskForm(form_id=opened.form_id, given={"activity": "taught"})
        answered = await seat(choosing)
        assert isinstance(answered, Asked)
        return table(answered, "could_teach").entries[0]

    ask = await seat.open((await first()).acts[0])
    assert isinstance(await seat(SubmitForm(form_id=ask.form_id, given={})), Made)
    assert (await first()).cells[-1] == "Waiting"
    pipe.close_peer()
