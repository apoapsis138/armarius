"""Season plans at the Command seam: who may make one, what a seat is told of
it, and what a season's end makes of them (DE p. 376)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import MAY_CAST, assert_refused_unchanged, new_saga, writer_on

from armarius.calendarium import SeasonYear
from armarius.commands import (
    Actor,
    AdvanceSeason,
    Applied,
    Desk,
    PlanSeason,
    Put,
    RecordsRead,
    Result,
    Seat,
    SetDefaultPlan,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.writer import Request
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
    SagaInfo,
    SeasonPlan,
)
from armarius.remote.protocol import (
    PlanSeasonMsg,
    SetDefaultPlanMsg,
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.seats import Viewer, seat_view
from armarius.store import KINDS, SagaReader

ANA, BEN, SG, OTHER = Seat("ana"), Seat("ben"), Seat("sg"), Seat("other")
SPRING, SUMMER = SeasonYear("Spring", 1220), SeasonYear("Summer", 1220)
THEORY = PlanSubject(ability_id="ab_magic_theory")
AWARENESS = PlanSubject(ability_id="ab_awareness")
STUDY = Activity(name="exposure", subjects=(THEORY,))
WATCH = Activity(name="exposure", subjects=(AWARENESS,))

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
    refused(
        planning(path, OTHER, who="hidden"), "A storyguide may not make that change."
    )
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
    refused("A plan was made for Spring 1220 since", read=RecordsRead({"marcus": 1}))


def test_a_season_gives_exposure_and_undoing_it_restores_the_saga(
    path: Path, writer: SingleWriter
):
    """Exposure is 2, or 1 in each of two, and who has no plan and no player has
    it in Magic Theory or their best Ability that is no language (DE p. 376)."""
    plan(writer, path, activity=Activity(name="exposure", subjects=(THEORY, AWARENESS)))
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
    others = (
        replace(drusilla, id="guard", name="Guard", type="grog"),
        replace(drusilla, id="unmade", name="Unmade", play_state="In Creation"),
        replace(drusilla, id="npc", name="Npc", owner=""),
    )
    path = new_saga(tmp_path, CRYPT, ORDER, MARCUS, drusilla, *others)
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
