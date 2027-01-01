"""Season plans at the Command seam: who may make one, what a seat is told of
it, and what a season's end makes of them (DE p. 376)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import MAY_CAST, assert_refused_unchanged, new_saga, writer_on

from armarius.calendarium import SeasonYear, first_morning, last_night
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Advance,
    AdvanceSeason,
    Applied,
    Create,
    Delete,
    DeletePlace,
    Desk,
    LacksPlan,
    PlanSeason,
    Put,
    RecordsRead,
    Result,
    Seat,
    SetDate,
    SetDefaultPlan,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.writer import Request
from armarius.port import (
    SeasonEstimate,
    missing_plans,
    planned_seasons,
    season_estimate,
)
from armarius.records import (
    TROUPE,
    AbilityXp,
    Activity,
    Character,
    Covenant,
    Place,
    PlanGain,
    PlanSubject,
    Record,
    SagaDate,
    SagaInfo,
    SeasonPlan,
    Wound,
)
from armarius.remote.protocol import (
    PlanSeasonMsg,
    SetDefaultPlanMsg,
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.seats import Viewer, seat_view
from armarius.seats.fields import FIELDS
from armarius.store import KINDS, InvalidRecord, SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

ANA, BEN, SG, OTHER = Seat("ana"), Seat("ben"), Seat("sg"), Seat("other")
SPRING, SUMMER = SeasonYear("Spring", 1220), SeasonYear("Summer", 1220)
THEORY = PlanSubject(ability_id="ab_magic_theory")
AWARENESS = PlanSubject(ability_id="ab_awareness")
STUDY = Activity(name="exposure", subjects=(THEORY,))
WATCH = Activity(name="exposure", subjects=(AWARENESS,))
BOTH = Activity(name="exposure", subjects=(THEORY, AWARENESS))
LOST = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_nothing"),))
FELLED = Wound(
    id="w1",
    level="Incapacitating",
    cause="injury",
    day_taken=last_night(SPRING),
    interval_from=last_night(SPRING),
)
#: The last night of Spring, before an Incapacitating wound taken on it is rolled
#: for again.
AT_ITS_END = SagaInfo(name="Durenmar", date=last_night(SPRING))

CRYPT = Place(id="crypt", name="The Crypt", storyguide_id="other")
HALL = Place(id="hall", name="The Hall", known=True)
ORDER = Covenant(id="order", name="Durenmar", known=True, place_id="crypt")
MARCUS = Character(
    id="marcus",
    name="Marcus",
    type="magus",
    owner="ana",
    covenant_id="order",
    virtues_and_flaws=MAY_CAST,
)
#: Somebody no player knows of, who no season waits for.
HIDDEN = Character(id="hidden", name="Tremere", type="magus", storyguide_id="sg")
GROG = Character(
    id="grog",
    name="Hugo",
    type="grog",
    known=True,
    abilities=(AbilityXp(id="ab_awareness", xp=15),),
)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, CRYPT, HALL, ORDER, MARCUS, HIDDEN, GROG)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        for player in ("ana", "ben"):
            single.admit(player, "player")
        for storyguide in ("sg", "other"):
            single.admit(storyguide, "storyguide")
        yield single


def plans(path: Path, who: str = "marcus") -> list[SeasonPlan]:
    with SagaReader.open(path) as saga:
        return [stored.record for stored in saga.season_plans(character_id=who)]


def planning(
    path: Path,
    actor: Actor,
    season: SeasonYear = SPRING,
    activity: Activity | None = STUDY,
    who: str = "marcus",
    **said: Any,
) -> PlanSeason:
    """The Command of somebody who has read the character and their plans."""
    with SagaReader.open(path) as saga:
        read = saga.versions([who]) | {
            stored.record.id: stored.version
            for stored in saga.season_plans(character_id=who)
        }
    asked: dict[str, Any] = {"read": RecordsRead({who: 0} | read)} | said
    return PlanSeason(
        actor=actor, character_id=who, season=season, activity=activity, **asked
    )


def plan(writer: SingleWriter, path: Path, actor: Actor = ANA, **said: Any) -> Applied:
    done = writer.submit(planning(path, actor, **said)).result(10)
    assert isinstance(done, Applied), done
    return done


def advance(writer: SingleWriter, path: Path, actor: Actor | None = None) -> Result:
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    return writer.submit(AdvanceSeason(actor=actor or Desk(), read=read)).result(10)


def character(path: Path, who: str = "marcus") -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, who).record


def kept(path: Path) -> tuple[SagaInfo, list[Record]]:
    """All that Undo Advance restores, whatever version each record is at."""
    with SagaReader.open(path) as saga:
        return saga.info(), [
            stored.record for kind in KINDS for stored in saga.find(kind.record)
        ]


def diary(path: Path, viewer: Viewer) -> list[str]:
    with SagaReader.open(path) as saga:
        return [entry.words for entry in seat_view(saga, viewer).diary]


def test_only_whoever_plays_or_runs_a_character_plans_for_them(
    path: Path, writer: SingleWriter
):
    def refused(asked: PlanSeason | SetDefaultPlan, words: str) -> None:
        assert_refused_unchanged(
            writer, path, asked, reason="not permitted", match=words
        )

    player = "A player may not make that change."
    refused(planning(path, BEN), player)
    # One Ana can't read, one that isn't there and a Place are all alike to her.
    for who in ("hidden", "nobody", "hall"):
        refused(planning(path, ANA, who=who), player)
    storyguide = "A storyguide may not make that change."
    for who in ("hidden", "nobody", "hall"):
        refused(planning(path, OTHER, who=who), storyguide)
    for actor in (ANA, BEN):
        refused(
            SetDefaultPlan(
                actor=actor,
                read=RecordsRead({"marcus": 1}),
                character_id="marcus",
                activity=STUDY,
            ),
            player,
        )
    plan(writer, path, ANA)
    plan(writer, path, SG, season=SUMMER)
    assert [(each.season, each.activity) for each in plans(path)] == [
        ("Spring", STUDY),
        ("Summer", STUDY),
    ]


def test_a_place_the_asker_cant_read_is_refused_as_one_that_isnt_there(
    path: Path, writer: SingleWriter
):
    for place_id in ("crypt", "nowhere", "hidden", "marcus"):
        assert_refused_unchanged(
            writer,
            path,
            planning(path, ANA, place_id=place_id),
            reason="invalid",
            match="There is no such Place to spend a season at.",
        )


def test_a_plan_is_read_by_whoever_reads_its_character_less_the_links_they_cant(
    path: Path, writer: SingleWriter
):
    plan(writer, path, ANA)
    plan(writer, path, SG, who="hidden")

    def read_by(viewer: Viewer) -> dict[object, object]:
        with SagaReader.open(path) as saga:
            return {
                each.fields["character_id"]: each.fields["place_id"]
                for each in seat_view(saga, viewer).records
                if each.kind == "season_plan"
            }

    # Marcus's covenant stands on a Place only `other` knows of.
    assert read_by(Viewer("ana", "player")) == {"marcus": None}
    assert read_by(Viewer("ben", "player")) == {"marcus": None}
    assert read_by(Viewer("other", "storyguide")) == {"marcus": "crypt"}
    assert read_by(Viewer("sg", "storyguide")) == {"marcus": None, "hidden": None}

    # A change by somebody who was shown no Place keeps the one it has.
    plan(writer, path, ANA, activity=WATCH)
    (kept,) = plans(path)
    assert (kept.activity, kept.place_id) == (WATCH, "crypt")

    marcus = "Marcus is to spend Spring 1220 in Exposure to Magic Theory."
    changed = "Marcus is to spend Spring 1220 in Exposure to Awareness."
    hers = "Tremere is to spend Spring 1220 in Exposure to Magic Theory."
    assert diary(path, Viewer("ana", "player")) == [marcus, changed]
    assert diary(path, Viewer("ben", "player")) == []
    assert diary(path, Viewer("other", "storyguide")) == [marcus, changed]
    assert diary(path, Viewer("sg", "storyguide")) == [marcus, hers, changed]


def test_no_edit_of_a_record_makes_or_changes_a_plan(path: Path, writer: SingleWriter):
    plan(writer, path)
    (made,) = plans(path)
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions([made.id]))
    for actor in (ANA, SG, Desk()):
        assert_refused_unchanged(
            writer,
            path,
            Put(
                actor=actor,
                read=read,
                record=replace(made, activity=WATCH),
                words="Changed.",
            ),
            reason="not permitted",
            match="may not make that change",
        )
        new = replace(made, id="", season="Summer")
        assert_refused_unchanged(
            writer,
            path,
            Create(actor=actor, record=new, words="Made."),
            reason="not permitted",
            match="may not make that change",
        )


def test_a_seat_plans_over_the_wire_within_its_limits(path: Path, writer: SingleWriter):
    asked: dict[str, Any] = {
        "type": "plan_season",
        "request_id": "r1",
        "character_id": "marcus",
        "read": {"marcus": 1},
        "as_role": "player",
        "year": 1220,
        "season": "Spring",
        "activity": {"name": "exposure", "subjects": [{"art": "ignem"}]},
    }

    def sent(**said: Any) -> Request:
        raw = json.dumps(asked | said).encode()
        message = decode_client_message(raw)
        assert isinstance(message, PlanSeasonMsg | SetDefaultPlanMsg)
        return build_command(message, "ana")

    subject = {"ability_id": "ab_awareness"}
    malformed: tuple[dict[str, Any], ...] = (
        {"year": 10**6},
        {"season": "Lent"},
        {"times": 41},
        {"until": 101},
        {"place_id": "../crypt"},
        {"applied": True},
        {"activity": {"name": "haste", "subjects": [subject]}},
        {"activity": {"name": "exposure", "subjects": []}},
        {"activity": {"name": "exposure", "subjects": [subject] * 2}},
        {"activity": {"name": "exposure", "subjects": [subject | {"art": "ignem"}]}},
        {"activity": {"name": "exposure", "subjects": [subject | {"xp": 9}]}},
    )
    for bad in malformed:
        with pytest.raises(WireProtocolError) as caught:
            sent(**bad)
        assert caught.value.code == "malformed"
    assert isinstance(writer.submit(sent()).result(10), Applied)
    assert [each.activity.subjects for each in plans(path)] == [
        (PlanSubject(art="ignem"),)
    ]
    only_a_storyguides = {"type": "set_default_plan"}
    for known in ("year", "season"):
        asked.pop(known)
    assert_refused_unchanged(
        writer, path, sent(**only_a_storyguides), reason="not permitted"
    )


def test_what_isnt_to_come_or_is_past_the_most_is_refused(
    path: Path, writer: SingleWriter
):
    """Or a plan for 9999, or a run of a million, would fill the saga."""

    def refused(words: str, **said: Any) -> None:
        actor = ANA if said.get("who") is None else SG
        asked = planning(path, actor, **said)
        assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)

    winter = SeasonYear("Winter", 1219)
    refused("Winter 1219 is over, so nothing can be planned for it.", season=winter)
    for season in (SeasonYear("Spring", 1246), SeasonYear("Winter", 9999)):
        refused("at most 25 years ahead", season=season)
    for times in (0, -1, 41, 10**6):
        refused("A run is of 1 to 40 seasons.", times=times)
    refused("at most 25 years ahead", season=SeasonYear("Autumn", 1245), times=3)
    untaught = Activity(
        name="exposure", subjects=(PlanSubject(ability_id="ab_nothing"),)
    )
    refused("The catalog has no such Ability.", activity=untaught)
    unmade = PlanSubject(ability_id="ab_awareness", detail="of cats")
    refused(
        "Awareness is a single Ability, with no kinds.",
        activity=Activity(name="exposure", subjects=(unmade,)),
    )
    art = Activity(name="exposure", subjects=(PlanSubject(art="ignem"),))
    refused("Without The Gift, Hugo can't learn an Art.", activity=art, who="grog")
    plan(writer, path, activity=art)
    nameless = Create(actor=Desk(), record=Character(id="", name=""), words="Made.")
    made = writer.submit(nameless).result(10)
    assert isinstance(made, Applied) and made.created_id
    nobody = "Without The Gift, (unnamed) can't learn an Art."
    refused(nobody, activity=art, who=made.created_id)


def test_a_plan_made_or_changed_since_it_was_read_is_not_written_over(
    path: Path, writer: SingleWriter
):
    unread = planning(path, ANA, activity=WATCH)
    plan(writer, path, SG)
    made = "A plan was made for Spring 1220 since"
    assert_refused_unchanged(writer, path, unread, reason="stale", match=made)
    older = planning(path, ANA, activity=WATCH)
    plan(writer, path, SG, until=1)
    assert_refused_unchanged(writer, path, older, reason="stale", match="Changed since")


def test_a_season_gives_exposure_and_undoing_it_restores_the_saga(
    path: Path, writer: SingleWriter
):
    """Exposure is 2, or 1 in each of two, and who has no plan and no player has
    it in Magic Theory or their best Ability that is no language (DE p. 376)."""
    plan(writer, path, activity=BOTH)
    before = kept(path)

    moved = advance(writer, path)

    assert isinstance(moved, Applied), moved
    assert character(path).abilities == (
        AbilityXp(id="ab_magic_theory", xp=1),
        AbilityXp(id="ab_awareness", xp=1),
    )
    assert character(path, "hidden").abilities == (
        AbilityXp(id="ab_magic_theory", xp=2),
    )
    assert character(path, "grog").abilities == (AbilityXp(id="ab_awareness", xp=17),)
    (spent,) = plans(path)
    assert spent.applied
    assert spent.gains == (
        PlanGain(subject=THEORY, xp=1),
        PlanGain(subject=AWARENESS, xp=1),
    )
    marcus = (
        "Marcus spent Spring 1220 in Exposure to Magic Theory and Awareness. "
        "They gained 1 experience in Magic Theory and 1 in Awareness."
    )
    hugo = (
        "Hugo had no plan for Spring 1220, and spent it in Exposure to Awareness. "
        "They gained 2 experience in Awareness."
    )
    moved_on = "The saga moved on to Summer 1220."
    told = diary(path, Viewer("other", "storyguide"))
    assert sorted(told[1:]) == sorted((hugo, marcus, moved_on))
    assert not any("Tremere" in words for words in told)
    assert diary(path, Viewer("ben", "player")) == []

    undone = writer.submit(UndoAdvance(actor=Desk())).result(10)

    assert isinstance(undone, Applied)
    assert kept(path) == before


def test_a_season_waits_for_a_players_magus_or_companion_and_for_nobody_else(
    tmp_path: Path,
):
    drusilla = Character(id="drusilla", name="Drusilla", owner=TROUPE)
    died = {"dead_on": SagaDate(year=1219, month=5, day=1), "death_cause": "injury"}
    others = (
        replace(drusilla, id="guard", name="Guard", type="grog"),
        replace(drusilla, id="unmade", name="Unmade", play_state="In Creation"),
        replace(drusilla, id="npc", name="Npc", owner=""),
        replace(drusilla, id="dead", name="Dead", **died),
        replace(drusilla, id="hurt", name="Hurt", wounds=(FELLED,)),
    )
    people = (MARCUS, drusilla, *others)
    path = new_saga(tmp_path, CRYPT, ORDER, *people, info=AT_ITS_END)
    with writer_on(path) as writer:
        with SagaReader.open(path) as saga:
            asked = AdvanceSeason(actor=Desk(), read=WholeSaga(saga.change_counter))
        assert_refused_unchanged(
            writer,
            path,
            asked,
            reason="invalid",
            match="Spring 1220 can't end yet. Drusilla has no plan for it. "
            "Marcus has no plan for it.",
        )
        plan(writer, path, Desk())
        plan(writer, path, Desk(), who="drusilla", activity=WATCH)
        assert isinstance(advance(writer, path), Applied)
        assert character(path, "hurt").abilities == ()


def test_a_season_waits_for_a_plan_that_cant_be_carried_out(tmp_path: Path):
    planned = SeasonPlan(
        id="p1", character_id="marcus", year=1220, season="Spring", activity=LOST
    )
    path = new_saga(tmp_path, CRYPT, ORDER, MARCUS, planned)
    why = "The catalog has no such Ability."
    with SagaReader.open(path) as saga:
        assert missing_plans(saga, load_definitive_edition()) == (
            LacksPlan("marcus", "Marcus", why),
        )
        asked = AdvanceSeason(actor=Desk(), read=WholeSaga(saga.change_counter))
    with writer_on(path) as writer:
        assert_refused_unchanged(
            writer,
            path,
            asked,
            reason="invalid",
            match=f"Marcus can't do what is planned for it: {why}",
        )


def seasons(path: Path, *, applied: bool = False) -> list[str]:
    return [
        f"{each.season} {each.year}" for each in plans(path) if each.applied == applied
    ]


def test_a_run_is_made_at_once_and_changed_or_dropped_alone_or_with_the_rest(
    path: Path, writer: SingleWriter
):
    plan(writer, path, times=4)
    assert seasons(path) == ["Spring 1220", "Summer 1220", "Autumn 1220", "Winter 1220"]
    assert len({each.run_id for each in plans(path)}) == 1
    assert_refused_unchanged(
        writer,
        path,
        planning(path, ANA, season=SeasonYear("Autumn", 1220), times=3),
        reason="invalid",
        match="Marcus already has a plan for Winter 1220.",
    )

    autumn = SeasonYear("Autumn", 1220)
    plan(writer, path, season=SUMMER, activity=WATCH)
    plan(writer, path, season=autumn, activity=WATCH, later=True)

    did = [(each.season, each.activity, bool(each.run_id)) for each in plans(path)]
    assert did == [
        ("Spring", STUDY, True),
        ("Summer", WATCH, False),
        ("Autumn", WATCH, True),
        ("Winter", WATCH, True),
    ]

    # The run parted in Autumn, so this is all that is left of the first.
    plan(writer, path, season=SPRING, activity=None, later=True)
    assert seasons(path) == ["Summer 1220", "Autumn 1220", "Winter 1220"]
    plan(writer, path, season=autumn, activity=None, later=True)
    assert seasons(path) == ["Summer 1220"]
    plan(writer, path, season=SUMMER, activity=None)
    assert plans(path) == []
    assert diary(path, Viewer("ana", "player"))[-2:] == [
        "Marcus has no plan for 2 seasons from Autumn 1220 to Winter 1220 now.",
        "Marcus has no plan for Summer 1220 now.",
    ]
    assert_refused_unchanged(
        writer,
        path,
        planning(path, ANA, season=SUMMER, activity=None),
        reason="invalid",
        match="Nothing is planned for Summer 1220.",
    )


def test_a_run_until_done_goes_on_until_it_is(path: Path, writer: SingleWriter):
    """A score of 1 takes 5 experience (DE p. 49), so 3 seasons of Exposure."""
    plan(writer, path, activity=BOTH, until=1)
    turned = replace(BOTH, subjects=BOTH.subjects[::-1])
    plan(writer, path, activity=turned, later=True)
    assert {each.goal for each in plans(path)} == {1}
    plan(writer, path, activity=None, later=True)
    plan(writer, path, until=1)
    assert len(plans(path)) == 3
    for _ in range(2):
        assert isinstance(advance(writer, path), Applied)
    # Somewhere else, it still goes on to the same score.
    plan(writer, path, season=SeasonYear("Autumn", 1220), later=True, place_id="hall")
    assert (plans(path)[2].goal, plans(path)[2].place_id) == (1, "hall")
    # Aiming further in the last season planned leaves the run not done.
    autumn = SeasonYear("Autumn", 1220)
    plan(writer, path, season=autumn, activity=STUDY, later=True, until=2)
    assert isinstance(advance(writer, path), Applied)
    assert seasons(path) == ["Winter 1220"]
    storyguide = Viewer("other", "storyguide")
    on = "They are to go on with it in Winter 1220."
    assert len([words for words in diary(path, storyguide) if on in words]) == 1

    # A score of 2 takes 15, and a run that gets there early drops the rest.
    plan(writer, path, SG, season=SeasonYear("Spring", 1221), until=2)
    with SagaReader.open(path) as saga:
        stored = saga.find(Character)
        marcus = next(each for each in stored if each.record.id == "marcus")
    taught = replace(marcus.record, abilities=(AbilityXp(id="ab_magic_theory", xp=13),))
    edit = Put(
        actor=Desk(),
        read=RecordsRead({"marcus": marcus.version}),
        record=taught,
        words="Taught.",
    )
    assert isinstance(writer.submit(edit).result(10), Applied)
    for _ in range(2):
        assert isinstance(advance(writer, path), Applied)
    assert seasons(path) == []
    assert character(path).abilities == (AbilityXp(id="ab_magic_theory", xp=17),)
    told = [words for words in diary(path, storyguide) if "as far" in words]
    assert len(told) == 2

    spring = SeasonYear("Spring", 1223)
    plan(writer, path, season=spring, times=2)
    for said in ({}, {"later": True}):
        assert_refused_unchanged(
            writer,
            path,
            planning(path, ANA, season=spring, until=2, **said),
            reason="invalid",
            match="They have already come that far.",
        )


def test_the_season_as_it_ends_uses_the_plan_as_it_then_is(
    path: Path, writer: SingleWriter
):
    plan(writer, path)
    with SagaReader.open(path) as saga:
        rest = Advance(
            actor=Desk(),
            read=WholeSaga(saga.change_counter),
            target=last_night(SPRING),
        )
    assert isinstance(writer.submit(rest).result(10), Applied)
    plan(writer, path, activity=None)
    with SagaReader.open(path) as saga:
        ends = AdvanceSeason(actor=Desk(), read=WholeSaga(saga.change_counter))
    assert_refused_unchanged(
        writer, path, ends, reason="invalid", match="Marcus has no plan for it."
    )
    plan(writer, path, activity=WATCH)
    assert isinstance(advance(writer, path), Applied)
    assert character(path).abilities == (AbilityXp(id="ab_awareness", xp=2),)

    to(writer, path, first_morning(SPRING))
    assert_refused_unchanged(
        writer,
        path,
        planning(path, ANA),
        reason="invalid",
        match="What they did with Spring 1220 is already worked out.",
    )
    assert isinstance(advance(writer, path), Applied)
    assert character(path).abilities == (AbilityXp(id="ab_awareness", xp=2),)


def test_who_has_no_plan_does_what_they_do_by_default(path: Path, writer: SingleWriter):
    tongue = Character(
        id="reader",
        name="Aldo",
        abilities=(AbilityXp(id="ab_dead_language", detail="Latin", xp=50),),
    )
    made = Create(actor=Desk(), record=replace(tongue, id=""), words="Made.")
    created = writer.submit(made).result(10)
    assert isinstance(created, Applied) and created.created_id
    # Of two Abilities as high as each other, the first by name is used, and a
    # lower one never is, whatever its experience.
    skilled = replace(
        GROG,
        id="",
        name="Odo",
        covenant_id="order",
        abilities=(
            AbilityXp(id="ab_swim", xp=18),
            AbilityXp(id="ab_awareness", xp=15),
            AbilityXp(id="ab_athletics", xp=5),
        ),
    )
    other = Create(actor=Desk(), record=skilled, words="Made.")
    odo = writer.submit(other).result(10)
    assert isinstance(odo, Applied) and odo.created_id
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions(["grog"]))
    swim = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_swim"),))
    chosen = SetDefaultPlan(actor=Desk(), read=read, character_id="grog", activity=swim)
    assert isinstance(writer.submit(chosen).result(10), Applied)
    plan(writer, path)

    assert isinstance(advance(writer, path), Applied)

    assert character(path, "grog").abilities == (
        AbilityXp(id="ab_awareness", xp=15),
        AbilityXp(id="ab_swim", xp=2),
    )
    # A language is nothing to fall back on, so they gain nothing.
    assert character(path, created.created_id).abilities == tongue.abilities
    assert plans(path, created.created_id) == []
    (spent,) = plans(path, odo.created_id)
    assert spent.gains == (PlanGain(subject=AWARENESS, xp=2),)
    assert spent.place_id == ORDER.place_id

    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions(["grog"]))
    cleared = SetDefaultPlan(
        actor=Desk(), read=read, character_id="grog", activity=None
    )
    assert isinstance(writer.submit(cleared).result(10), Applied)
    assert character(path, "grog").default_plan is None


def test_deleting_what_a_plan_names_leaves_no_trace_of_it(tmp_path: Path):
    planned = SeasonPlan(
        id="p1",
        character_id="grog",
        year=1220,
        season="Spring",
        activity=WATCH,
        place_id="hall",
        teacher_id="marcus",
    )
    path = new_saga(tmp_path, CRYPT, HALL, ORDER, MARCUS, HIDDEN, GROG, planned)
    with writer_on(path) as writer:
        for deleting in (
            DeletePlace(actor=Desk(), read=RecordsRead({"hall": 1}), place_id="hall"),
            Delete(
                actor=Desk(), read=RecordsRead({"marcus": 1}), character_id="marcus"
            ),
        ):
            assert isinstance(writer.submit(deleting).result(10), Applied)
        assert plans(path, "grog") == [replace(planned, place_id=None, teacher_id=None)]
        with SagaReader.open(path) as saga:
            read = RecordsRead(saga.versions(["grog"]))
        gone = Delete(actor=Desk(), read=read, character_id="grog")
        assert isinstance(writer.submit(gone).result(10), Applied)
    with SagaReader.open(path) as saga:
        assert saga.find(SeasonPlan) == []


def test_a_viewer_reads_plans_estimates_and_who_has_none_as_they_may(
    path: Path, writer: SingleWriter
):
    catalog = load_definitive_edition()
    ana, ben = Viewer("ana", "player"), Viewer("ben", "player")
    other = Viewer("other", "storyguide")
    with SagaReader.open(path) as saga:
        assert missing_plans(saga, catalog) == (LacksPlan("marcus", "Marcus", ""),)
    plan(writer, path)
    assert isinstance(advance(writer, path), Applied)
    plan(writer, path, season=SUMMER, activity=WATCH, until=2)
    with SagaReader.open(path) as saga:
        assert missing_plans(saga, catalog) == ()
        seen_by_other = planned_seasons(saga, other, "marcus", catalog)
        seen_by_ana = planned_seasons(saga, ana, "marcus", catalog)
        assert seen_by_other and seen_by_ana
        assert {each.place for each in seen_by_other} == {"The Crypt"}
        assert {each.place for each in seen_by_ana} == {""}
        spent, first, *rest = seen_by_ana
        assert (spent.applied, spent.doing, spent.gains) == (
            True,
            "Exposure to Magic Theory",
            "2 experience in Magic Theory",
        )
        assert (first.applied, str(first.season), first.gains, first.goal) == (
            False,
            "Summer 1220",
            "2 experience in Awareness",
            2,
        )
        # A score of 2 takes 15 experience (DE p. 49).
        assert len(rest) == 7
        for who in ("hidden", "nobody"):
            assert planned_seasons(saga, ana, who, catalog) is None

        def estimate(activity: Activity, goal: int | None = None) -> SeasonEstimate:
            found = season_estimate(saga, ana, "marcus", catalog, activity, goal)
            assert found
            return found

        gains = "2 experience in Awareness"
        assert estimate(WATCH) == SeasonEstimate(gains=gains)
        assert estimate(WATCH, 2) == SeasonEstimate(
            gains=gains, seasons=8, words="8 seasons to a score of 2."
        )
        assert estimate(WATCH, 100) == SeasonEstimate(
            gains=gains, words="They won't come to a score of 100 within 100 years."
        )
        unknown = PlanSubject(ability_id="ab_nothing")
        assert estimate(Activity(name="exposure", subjects=(unknown,))) == (
            SeasonEstimate(problem="The catalog has no such Ability.")
        )
        for who, viewer in (("hidden", ana), ("marcus", ben), ("grog", ben)):
            assert season_estimate(saga, viewer, who, catalog, WATCH) is None


def test_no_saga_holds_two_plans_for_one_season_of_a_character(path: Path):
    first = SeasonPlan(
        id="p1", character_id="grog", year=1220, season="Spring", activity=WATCH
    )
    with (
        SagaStore.open(path) as saga,
        pytest.raises(InvalidRecord, match="the saga has another for the same"),
        saga.write() as tx,
    ):
        tx.put(first)
        tx.put(replace(first, id="p2"))
    assert plans(path, "grog") == []


def to(writer: SingleWriter, path: Path, date: SagaDate) -> None:
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    dated = SetDate(actor=Desk(), read=read, target=date)
    assert isinstance(writer.submit(dated).result(10), Applied)


def test_a_run_goes_round_a_season_worked_out_ahead_of_it(
    path: Path, writer: SingleWriter
):
    """The date was set on past Spring, and back again once Summer had ended."""
    plan(writer, path, until=1)
    to(writer, path, first_morning(SUMMER))
    assert isinstance(advance(writer, path), Applied)
    worked_out = plans(path)[1]
    assert worked_out.applied
    to(writer, path, first_morning(SPRING))

    plan(writer, path, activity=WATCH, later=True)
    assert plans(path)[1] == worked_out
    plan(writer, path, activity=None, later=True)
    assert plans(path) == [worked_out]


def test_a_run_goes_on_past_a_season_that_was_passed_over(
    path: Path, writer: SingleWriter
):
    plan(writer, path, until=1)
    to(writer, path, first_morning(SeasonYear("Autumn", 1220)))
    assert isinstance(advance(writer, path), Applied)
    assert seasons(path) == ["Spring 1220", "Summer 1220", "Winter 1220"]


def test_changing_the_rest_of_a_run_parts_it_from_what_came_before(
    path: Path, writer: SingleWriter
):
    """Or the first part, once done, would drop the second as left over."""
    plan(writer, path, SG, who="hidden", until=1)
    plan(writer, path, SG, who="hidden", season=SUMMER, activity=WATCH, later=True)
    plan(writer, path)
    first, *rest = plans(path, "hidden")
    assert first.run_id not in {each.run_id for each in rest}
    assert [each.goal for each in rest] == [None, None]
    plan(writer, path, later=True)
    assert plans(path)[0].run_id == ""

    assert isinstance(advance(writer, path), Applied)

    after = [(each.season, each.activity) for each in plans(path, "hidden")]
    assert after == [
        ("Spring", STUDY),
        ("Summer", WATCH),
        ("Autumn", WATCH),
        ("Winter", STUDY),
    ]


def test_undoing_a_season_is_told_to_whoever_runs_all_of_it(tmp_path: Path):
    path = new_saga(tmp_path, GROG)
    with writer_on(path) as writer:
        plan(writer, path, Desk(), who="grog", times=2)
        assert isinstance(advance(writer, path), Applied)
        assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
        assert diary(path, Viewer("sg", "storyguide"))[-1].startswith("Undid the last")


def test_a_plan_says_nothing_of_a_covenant_its_maker_isnt_shown(tmp_path: Path):
    secret = replace(ORDER, known=False, storyguide_id="sg", place_id="hall")
    path = new_saga(tmp_path, HALL, secret, MARCUS)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        plan(writer, path, ANA)
        assert [each.place_id for each in plans(path)] == [None]
        plan(writer, path, ANA, season=SUMMER, place_id="hall")
        plan(writer, path, ANA, season=SUMMER, activity=WATCH)
        assert [each.place_id for each in plans(path)] == [None, "hall"]
        assert isinstance(advance(writer, path), Applied)

    # Nor does a season nobody planned, as everyone may read of the Hall.
    grog = replace(GROG, covenant_id="order")
    hers = replace(secret, id="", name="Crintera")
    (tmp_path / "other").mkdir()
    other = new_saga(tmp_path / "other", HALL, replace(hers, id="order"), grog)
    with writer_on(other) as writer:
        assert isinstance(advance(writer, other), Applied)
    assert [each.place_id for each in plans(other, "grog")] == [None]


def test_a_plan_at_no_place_stays_at_none_when_it_changes(tmp_path: Path):
    nowhere = SeasonPlan(
        id="p1", character_id="marcus", year=1220, season="Spring", activity=STUDY
    )
    path = new_saga(tmp_path, CRYPT, ORDER, MARCUS, nowhere)
    with writer_on(path) as writer:
        plan(writer, path, Desk(), activity=WATCH)
    assert plans(path) == [replace(nowhere, activity=WATCH)]


def test_who_cant_do_as_planned_is_recorded_as_doing_what_they_did(tmp_path: Path):
    planned = SeasonPlan(
        id="p1",
        character_id="grog",
        year=1220,
        season="Spring",
        activity=LOST,
        place_id="hall",
        run_id="run",
        goal=5,
    )
    path = new_saga(tmp_path, HALL, GROG, planned)
    with writer_on(path) as writer:
        assert isinstance(advance(writer, path), Applied)
    (spent,) = plans(path, "grog")
    assert spent == SeasonPlan(
        id="p1",
        character_id="grog",
        year=1220,
        season="Spring",
        activity=WATCH,
        applied=True,
        gains=(PlanGain(subject=AWARENESS, xp=2),),
    )


@pytest.mark.parametrize(
    ("changed", "activity"),
    [
        (
            {"abilities": (AbilityXp(id="ab_dead_language", detail="Latin", xp=50),)},
            LOST,
        ),
        ({"wounds": (FELLED,)}, WATCH),
    ],
    ids=["nothing to learn", "Incapacitated"],
)
def test_who_can_do_nothing_gains_nothing_and_their_plan_is_over(
    tmp_path: Path, changed: dict[str, Any], activity: Activity
):
    """Someone Incapacitated can do nothing (DE p. 404)."""
    who = replace(GROG, **changed)
    planned = SeasonPlan(
        id="p1",
        character_id="grog",
        year=1220,
        season="Spring",
        activity=activity,
        place_id="hall",
        run_id="run",
        goal=5,
    )
    path = new_saga(tmp_path, HALL, who, planned, info=AT_ITS_END)
    with writer_on(path) as writer:
        assert isinstance(advance(writer, path), Applied)
        over = replace(
            planned, place_id=None, run_id="", goal=None, applied=True, missed=True
        )
        assert plans(path, "grog") == [over]
        sg = Viewer("sg", "storyguide")
        with SagaReader.open(path) as saga:
            shown = planned_seasons(saga, sg, "grog", load_definitive_edition())
        assert shown and shown[0].problem == "They couldn't do it."
        assert character(path, "grog").abilities == who.abilities
        said = "Hugo couldn't do what was planned for Spring 1220, and gained nothing."
        assert said in diary(path, sg)

        to(writer, path, last_night(SPRING))
        assert isinstance(advance(writer, path), Applied)
        assert plans(path, "grog") == [over]


def test_an_older_saga_has_no_plans_and_an_export_carries_those_it_gains(
    tmp_path: Path,
):
    path = new_saga(tmp_path, CRYPT, HALL, ORDER, MARCUS, GROG)
    raw = sqlite3.connect(path)
    raw.executescript("DROP TABLE season_plan; PRAGMA user_version = 29;")
    raw.close()
    with writer_on(path) as writer:
        assert plans(path) == []
        assert character(path).default_plan is None
        chosen = SetDefaultPlan(
            actor=Desk(),
            read=RecordsRead({"marcus": 1}),
            character_id="marcus",
            activity=WATCH,
        )
        assert isinstance(writer.submit(chosen).result(10), Applied)
        plan(writer, path, Desk(), until=1)
        assert isinstance(advance(writer, path), Applied)

    with SagaReader.open(path) as saga:
        text = export_saga(saga)
    copy = tmp_path / "Copy.armarius"
    import_saga(text, copy).close()
    assert kept(copy) == kept(path)
    assert [each.applied for each in plans(copy)] == [True, False, False]


def test_a_viewer_told_of_no_teacher_is_shown_none(tmp_path: Path):
    taught = SeasonPlan(
        id="p1",
        character_id="grog",
        year=1220,
        season="Spring",
        activity=WATCH,
        teacher_id="hidden",
    )
    hers = replace(HIDDEN, default_plan=STUDY)
    path = new_saga(tmp_path, hers, GROG, taught)
    with SagaReader.open(path) as saga:
        for viewer, teacher in (
            (Viewer("ana", "player"), None),
            (Viewer("sg", "storyguide"), "hidden"),
        ):
            shown = seat_view(saga, viewer).records
            (fields,) = [each.fields for each in shown if each.kind == "season_plan"]
            assert fields["teacher_id"] == teacher
            people = {e.fields["id"] for e in shown if e.kind == "character"}
            assert ("hidden" in people) == (teacher is not None)
        undeclared = {k: v for k, v in FIELDS.items() if k is not SeasonPlan}
        seen = seat_view(saga, Viewer("sg", "storyguide"), undeclared)
        assert "season_plan" not in {each.kind for each in seen.records}
