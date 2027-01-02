"""A season's study of raw vis as it is planned and as it ends: the vis it uses up,
whose die falls first, the faces a host enters, and who is told what of it."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import Falls, assert_refused_unchanged, diary_read, new_saga, writer_on
from season_kit import SPRING, planning, plans
from test_vis_study import INFO, NOT_THEIRS, magus, studies

from armarius.commands import (
    Actor,
    AdvanceSeason,
    Applied,
    Desk,
    GiveRawVis,
    PlanSeason,
    RecordsRead,
    Result,
    Seat,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.records import (
    Aura,
    Character,
    Place,
    SagaDate,
    SeasonPlan,
    TaintedVisUsed,
    VisLot,
)
from armarius.remote.protocol import (
    AdvanceSeasonMsg,
    PlanSeasonMsg,
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

INFERNAL = "taint_infernal"
LAST_NIGHT = SagaDate(year=1220, month=5, day=31, night=True)
#: Hidden from Ana, as is what taints the feather.
GROVE = Place(id="grove", name="Grove", auras=(Aura(realm="magic", rating=4),))
FEATHER = VisLot(id="feather", art="ignem", pawns=1, taint=INFERNAL)
MARCUS = replace(magus(), raw_vis=(*magus().raw_vis, FEATHER), known=True)
#: Saved after Marcus, and first by id.
BRUNA = replace(MARCUS, id="bruna", name="Bruna", owner="ben")
CHOSEN = studies(acorns=2, feather=1)


def saga(folder: Path, *people: Character, who_rolls: Any = "app") -> Path:
    begun = [replace(each, play_state="In Play") for each in people or (MARCUS,)]
    day = SagaDate(year=1220, month=4, day=1)
    info = replace(INFO, date=day, who_rolls=who_rolls)
    studying = [
        SeasonPlan(
            id=f"plan-{each.id}",
            character_id=each.id,
            year=SPRING.year,
            season=SPRING.season,
            activity=CHOSEN,
            place_id="grove",
        )
        for each in begun
    ]
    return new_saga(folder, GROVE, *begun, *studying, info=info)


def whole(path: Path) -> WholeSaga:
    with SagaReader.open(path) as read:
        return WholeSaga(read.change_counter)


def ends(
    writer: SingleWriter, path: Path, actor: Actor | None = None, **said: Any
) -> Result:
    asked = AdvanceSeason(actor=actor or Desk(), read=whole(path), **said)
    return writer.submit(asked).result(10)


def now(path: Path, who: str = "marcus") -> tuple[SagaDate, Character]:
    with SagaReader.open(path) as read:
        return read.info().date, read.get(Character, who).record


def ignem(who: Character) -> int:
    return next(each.xp for each in who.arts if each.art == "ignem")


def told(path: Path, viewer: Viewer) -> list[str]:
    with SagaReader.open(path) as read:
        return [each.words for each in diary_read(read, viewer)]


def test_a_season_uses_up_the_vis_and_undo_gives_it_back(tmp_path: Path):
    path = saga(tmp_path)
    before = now(path)
    with writer_on(path, dice=Falls(7)) as writer:
        assert isinstance(ends(writer, path), Applied)
        _, after = now(path)
        assert [(each.id, each.pawns) for each in after.raw_vis] == [
            ("acorns", 1),
            ("coal", 20),
            ("dew", 5),
        ]
        assert ignem(after) - ignem(before[1]) == 11
        assert after.tainted_vis_used == (TaintedVisUsed(taint=INFERNAL, pawns=1),)
        undone = writer.submit(UndoAdvance(actor=Desk())).result(10)
        assert isinstance(undone, Applied)
    assert now(path) == before
    assert not plans(path)[0].applied


@pytest.mark.parametrize(
    ("dice", "gained", "twilight"),
    [
        # As many botch dice as pawns, whatever the aura.
        ((0, 0, 0, 5), 0, True),
        ((0, 0, 5, 5), 0, False),
        ((0, 5, 5, 5), 4, False),
        ((1, 3), 10, False),
    ],
)
def test_the_diary_keeps_taint_and_twilight_for_the_storyguide(
    tmp_path: Path, dice: tuple[int, ...], gained: int, twilight: bool
):
    path = saga(tmp_path)
    falls = Falls(*dice)
    with writer_on(path, dice=falls) as writer:
        assert isinstance(ends(writer, path), Applied)
    assert not falls.left
    line = (
        "Marcus spent Spring 1220 studying Ignem from 3 pawns of raw vis. "
        f"They gained {f'{gained} xp: {gained} in Ignem' if gained else 'nothing'}."
    )
    assert told(path, Viewer("ana", "player")) == [line]
    kept = told(path, DESKTOP)
    assert (
        "Of the vis that Marcus studied, 1 pawn was Infernal, which the players "
        "don't know." in kept
    )
    assert twilight == any("may enter Wizard's Twilight" in each for each in kept)
    assert ignem(now(path)[1]) - ignem(MARCUS) == gained


def test_dice_fall_by_character_whatever_order_they_were_saved_in(tmp_path: Path):
    for name, people in (("one", (MARCUS, BRUNA)), ("two", (BRUNA, MARCUS))):
        (tmp_path / name).mkdir()
        path = saga(tmp_path / name, *people)
        with writer_on(path, dice=Falls(2, 9)) as writer:
            assert isinstance(ends(writer, path), Applied)
        gained = [
            ignem(now(path, each)[1]) - ignem(MARCUS) for each in ("bruna", "marcus")
        ]
        assert gained == [6, 13]


@pytest.mark.parametrize("setting", ["allowed", "every"])
def test_a_host_who_throws_their_own_dice_enters_each_on_the_last_night(
    tmp_path: Path, setting: str
):
    """The move rests there with nothing spent, and goes on with the faces."""
    path = saga(tmp_path, MARCUS, BRUNA, who_rolls=setting)
    app = Falls()
    with writer_on(path, dice=app) as writer:
        rested = ends(writer, path, own_dice=True)
        assert isinstance(rested, Applied) and rested.move
        assert rested.move.stopped == "dice due"
        assert now(path)[0] == LAST_NIGHT
        assert now(path)[1].raw_vis == MARCUS.raw_vis
        for faces, words in (
            ((), "already waits for its dice"),
            ((2,), "needed more dice"),
            ((2, 9, 9), "More dice were entered"),
            ((2, 10), "0 to 9"),
        ):
            asked = AdvanceSeason(
                actor=Desk(), read=whole(path), own_dice=True, entered=faces
            )
            assert_refused_unchanged(writer, path, asked, match=words)
        assert isinstance(ends(writer, path, entered=(2, 1, 3)), Applied)
    gained = [ignem(now(path, each)[1]) - ignem(MARCUS) for each in ("bruna", "marcus")]
    assert gained == [6, 10]


def test_faces_are_taken_only_from_the_host_where_the_work_waits_for_them(
    tmp_path: Path,
):
    path = saga(tmp_path, who_rolls="allowed")
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        early = AdvanceSeason(actor=Desk(), read=whole(path), entered=(7,))
        assert_refused_unchanged(writer, path, early, match="last night")
        theirs = AdvanceSeason(actor=Seat("sg"), read=whole(path), entered=(7,))
        assert_refused_unchanged(writer, path, theirs, match="Only the host")


def test_vis_gone_before_the_season_ends_holds_it_up(tmp_path: Path):
    path = saga(tmp_path, MARCUS, BRUNA)
    with writer_on(path) as writer:
        with SagaReader.open(path) as read:
            versions = read.versions(["marcus", "bruna"])
        gift = GiveRawVis(
            actor=Desk(),
            read=RecordsRead(versions),
            character_id="marcus",
            lot_id="acorns",
            pawns=2,
            receiver_id="bruna",
        )
        assert isinstance(writer.submit(gift).result(10), Applied)
        asked = AdvanceSeason(actor=Desk(), read=whole(path))
        words = f"Marcus can't do what is planned for it: {NOT_THEIRS}"
        assert_refused_unchanged(writer, path, asked, match=words)


def test_vis_is_planned_by_their_player_for_one_season_at_a_time(tmp_path: Path):
    path = saga(tmp_path)
    summer = replace(SPRING, season="Summer")
    vis = studies(acorns=3)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        writer.admit("ben", "player")
        refusals: tuple[tuple[Actor, dict[str, Any], str], ...] = (
            (Seat("ana"), {"times": 2}, "one season at a time"),
            (Seat("ana"), {"until": 12}, "one season at a time"),
            (Seat("ben"), {}, ""),
        )
        for actor, said, words in refusals:
            asked = planning(path, actor, summer, vis, **said)
            assert_refused_unchanged(writer, path, asked, match=words)
        asked = planning(path, Seat("ana"), summer, vis)
        assert isinstance(writer.submit(asked).result(10), Applied)
    planned = next(each for each in plans(path) if each.season == "Summer")
    assert planned.activity == vis


def test_the_wire_carries_the_pawns_chosen_and_no_face_of_a_die():
    """Nobody but the host's own desktop can say how a die fell."""
    chosen = [{"lot_id": "acorns", "pawns": 2}, {"lot_id": "feather", "pawns": 1}]
    said: dict[str, Any] = {
        "type": "plan_season",
        "request_id": "r1",
        "as_role": "player",
        "character_id": "marcus",
        "read": {"marcus": 1},
        "year": 1220,
        "season": "Spring",
        "activity": {
            "name": "vis_study",
            "subjects": [{"art": "ignem"}],
            "vis": chosen,
        },
    }
    plan = decode_client_message(json.dumps(said).encode())
    assert isinstance(plan, PlanSeasonMsg)
    command = build_command(plan, "ana")
    assert isinstance(command, PlanSeason) and command.activity == CHOSEN
    ends_it = {
        "type": "advance_season",
        "request_id": "r1",
        "as_role": "storyguide",
        "change_counter": 1,
    }
    assert isinstance(
        decode_client_message(json.dumps(ends_it).encode()), AdvanceSeasonMsg
    )
    tainted = [{**chosen[1], "taint": INFERNAL}]
    for forged in (
        ends_it | {"entered": [7]},
        said | {"activity": {**said["activity"], "vis": tainted}},
        said | {"activity": {**said["activity"], "vis": [{**chosen[0], "pawns": 0}]}},
        said | {"activity": {**said["activity"], "vis": [chosen[0], chosen[0]]}},
    ):
        with pytest.raises(WireProtocolError):
            decode_client_message(json.dumps(forged).encode())
