"""Who was away, entered for many at once: who may say so, whose Diary tells of
it, and when somebody has settled what comes of it (DE p. 379)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    assert_refused_unchanged,
    diary_read,
    drop_requests,
    new_saga,
    without_diary_kinds,
    without_making,
    writer_on,
)
from season_kit import SPRING, STUDY, advance, planning, plans

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    DaysAway,
    Desk,
    Seat,
    SingleWriter,
    Went,
)
from armarius.commands.season_plans import SeasonRuling
from armarius.port import missing_plans, needs_you
from armarius.port.plan_season import PlanSeasonForm
from armarius.records import Character, SeasonPlan
from armarius.remote.protocol import (
    DaysAwayMsg,
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

ANA, SG, OTHER = Seat("ana"), Seat("sg"), Seat("other")
CATALOG = load_definitive_edition()
MARCUS = Character(
    id="marcus",
    name="Marcus",
    type="magus",
    owner="ana",
    virtues_and_flaws=MAY_CAST,
)
JOCOSA = Character(id="jocosa", name="Jocosa", type="companion", owner="ben")
#: Somebody only the storyguide `other` knows of, the host included.
BERTRAM = Character(id="bertram", name="Bertram", type="grog")
HIDDEN = Character(id="hidden", name="Tremere", type="grog", storyguide_id="other")


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, MARCUS, JOCOSA, BERTRAM, HIDDEN)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        for player in ("ana", "ben"):
            single.admit(player, "player")
        for storyguide in ("sg", "other"):
            single.admit(storyguide, "storyguide")
        yield single


def away(*who: str, days: int = 40, was: int = 0, **said: Any) -> DaysAway:
    asked: dict[str, Any] = {"actor": Desk(), "season": SPRING} | said
    return DaysAway(days=days, who=tuple(Went(each, was) for each in who), **asked)


def sent(writer: SingleWriter, command: Any) -> Applied:
    done = writer.submit(command).result(10)
    assert isinstance(done, Applied), done
    return done


def to_settle(path: Path, viewer: Viewer = DESKTOP) -> list[str]:
    with SagaReader.open(path) as saga:
        return [
            row.entry.cells[2]
            for group in needs_you(saga, viewer, CATALOG)
            if group.key == "days_away"
            for row in group.rows
        ]


def test_only_who_runs_every_one_of_them_may_say_so(path: Path, writer: SingleWriter):
    told: set[str] = set()
    for command in (
        away("marcus", actor=ANA),
        away("marcus", "hidden", actor=SG),
        # In the same words as for somebody who isn't there at all.
        away("marcus", "nobody", actor=SG),
        away("hidden", actor=SG),
        away("nobody", actor=SG),
    ):
        refused = assert_refused_unchanged(
            writer, path, command, reason="not permitted"
        )
        told |= {refused.words} if command.actor == SG else set()
    assert len(told) == 1
    sent(writer, away("marcus", "jocosa", actor=SG))


def test_the_diary_tells_each_storyguide_and_each_player_of_their_own(
    path: Path, writer: SingleWriter
):
    sent(writer, away("marcus", "hidden", "jocosa", actor=OTHER))
    marcus = "Marcus is away for 40 days of Spring 1220."
    tremere = "Tremere is away for 40 days of Spring 1220."
    with SagaReader.open(path) as saga:

        def told(viewer: Viewer) -> set[str]:
            return {each.words for each in diary_read(saga, viewer)}

        assert told(Viewer("other", "storyguide")) >= {marcus, tremere}
        for viewer in (Viewer("sg", "storyguide"), DESKTOP):
            assert marcus in told(viewer) and tremere not in told(viewer)
        assert told(Viewer("ana", "player")) == {marcus}
        seen = seat_view(saga, Viewer("ana", "player"))
        assert "hidden" not in repr(seen) and "Tremere" not in repr(seen)


@pytest.mark.parametrize(
    ("command", "reason", "match"),
    [
        (away("marcus", was=5), "stale", "changed since this was read"),
        (away("marcus", season=SeasonYear("Summer", 1220)), "stale", "any more"),
        (away("marcus", days=93), "invalid", "Spring 1220 has 92 days."),
        (away("marcus", days=-1), "invalid", "Spring 1220 has 92 days."),
        (away("marcus", days=True), "invalid", "Spring 1220 has 92 days."),
        # The last of several is refused, and with it all of them.
        (
            replace(
                away(), who=(Went("marcus", 0), Went("jocosa", 0), Went("bertram", 5))
            ),
            "stale",
            "changed since this was read",
        ),
        (away("marcus", "marcus"), "invalid", "each of them once"),
        (away(), "invalid", "each of them once"),
    ],
)
def test_what_cant_be_so_is_refused(
    path: Path, writer: SingleWriter, command: DaysAway, reason: Any, match: str
):
    assert_refused_unchanged(writer, path, command, reason=reason, match=match)


def test_somebody_away_with_no_plan_is_still_waited_for_and_keeps_the_days(
    path: Path, writer: SingleWriter
):
    sent(writer, planning(path, Desk(), who="jocosa"))
    sent(writer, away("marcus"))
    (kept,) = plans(path)
    assert (kept.activity, kept.days_away) == (None, 40)
    with SagaReader.open(path) as saga:
        (waits,) = missing_plans(saga, CATALOG)
        assert (waits.character_id, waits.problem) == ("marcus", "")
    assert_refused_unchanged(writer, path, lambda: advance(writer, path))
    # The days replace those before, and none leaves nothing behind.
    sent(writer, away("marcus", days=10, was=40))
    sent(writer, away("marcus", days=0, was=10))
    assert plans(path) == []
    sent(writer, away("marcus", days=35))
    sent(writer, planning(path, ANA))
    (planned,) = plans(path)
    assert (planned.activity, planned.days_away) == (STUDY, 35)
    sent(writer, away("marcus", days=0, was=35))
    assert plans(path)[0].activity == STUDY


def test_a_plan_settles_only_the_days_it_was_made_knowing_of(
    path: Path, writer: SingleWriter
):
    unaware = planning(path, ANA)
    sent(writer, away("marcus"))
    sent(writer, unaware)
    why = "40 days away: an Adventure, or a shortened season"
    # Said again along with somebody else's, they are as they were.
    both = (Went("marcus", 40), Went("jocosa", 0))
    sent(writer, replace(away(), who=both))
    assert [each.days_away for each in plans(path, "jocosa")] == [40]
    sent(writer, away("jocosa", days=0, was=40))
    assert to_settle(path) == to_settle(path, Viewer("ana", "player")) == [why]
    assert to_settle(path, Viewer("ben", "player")) == []
    sent(writer, planning(path, ANA))
    assert to_settle(path) == []
    # Other days ask it again, unless they take no month of the season.
    sent(writer, away("marcus", days=29, was=40))
    assert to_settle(path) == []
    # Put back to what was settled, they have nothing new to settle.
    sent(writer, away("marcus", days=40, was=29))
    assert to_settle(path) == []
    sent(writer, away("marcus", days=60, was=40))
    assert len(to_settle(path)) == 1
    ruled = planning(path, Desk(), ruling=SeasonRuling(days_away=60))
    sent(writer, ruled)
    assert to_settle(path) == []


def test_a_grog_away_with_no_plan_does_what_they_do_by_default_for_the_rest(
    tmp_path: Path,
):
    grog = replace(HIDDEN, default_plan=STUDY, storyguide_id="")
    path = new_saga(tmp_path, grog)
    with writer_on(path) as writer:
        sent(writer, away("hidden", days=60))
        assert isinstance(advance(writer, path), Applied)
    (spent,) = plans(path, "hidden")
    assert spent.applied and spent.activity == STUDY and spent.days_away == 60
    # Two months of three lost leave a third of Exposure's 2, rounded up.
    assert [each.xp for each in spent.gains] == [1]


@pytest.mark.parametrize("first", ["a", "z"])
def test_a_grog_away_with_nothing_to_do_has_a_diary_entry_of_their_own(
    tmp_path: Path, first: str
):
    """Whoever reads of another's season learns nothing of them, whichever of the
    two is worked out first."""
    grog = replace(JOCOSA, id="m", type="grog", default_plan=STUDY)
    idle = replace(HIDDEN, id=first)
    path = new_saga(tmp_path, grog, idle)
    with writer_on(path) as writer:
        writer.admit("other", "storyguide")
        sent(writer, away(first, actor=OTHER))
        assert isinstance(advance(writer, path), Applied)
    assert plans(path, first) == []
    with SagaReader.open(path) as saga:
        theirs, hosts = (
            {each.words: each.activity for each in diary_read(saga, viewer)}
            for viewer in (Viewer("other", "storyguide"), DESKTOP)
        )
    idled = "Tremere had no plan for Spring 1220, and did nothing."
    assert theirs[idled] == "Other" and "Tremere" not in repr(hosts)
    (jocosas,) = [words for words in hosts if words.startswith("Jocosa had no plan")]
    assert "in Exposure to" in jocosas and hosts[jocosas] == "Work"


def test_days_away_with_no_plan_are_no_plan_to_drop_or_to_be_in_the_way(
    tmp_path: Path,
):
    summer = SeasonYear("Summer", 1220)
    gone = replace(PLANNED, activity=None, days_away=35)
    path = new_saga(
        tmp_path, MARCUS, gone, replace(gone, id="q", season="Summer", days_away=5)
    )
    with SagaReader.open(path) as saga:
        form = PlanSeasonForm(character_id="marcus").request(saga, DESKTOP, CATALOG)
    assert form is not None
    offered = next(each for each in form.asked().questions if each.key == "season")
    assert offered.now == "1220 Spring"
    away_for = next(each for each in form.asked().questions if each.key == "days_away")
    assert away_for.now == 35
    with writer_on(path) as writer:
        for later in (False, True):
            assert_refused_unchanged(
                writer,
                path,
                planning(path, Desk(), activity=None, later=later),
                match="Nothing is planned for Spring 1220.",
            )
        sent(writer, planning(path, Desk(), times=2))
    spring, second = sorted(plans(path), key=lambda each: each.id)
    assert (spring.id, spring.activity, spring.days_away) == ("p", STUDY, 35)
    assert (second.id, second.activity, second.days_away) == ("q", STUDY, 5)
    assert SeasonYear(second.season, second.year) == summer


WENT: dict[str, Any] = {"character_id": "marcus", "instead_of": 0}
SAID: dict[str, Any] = {
    "type": "days_away",
    "request_id": "r",
    "as_role": "storyguide",
    "season": "Spring",
    "year": 1220,
    "days": 40,
    "who": [WENT],
}


def test_the_message_is_the_command():
    said = decode_client_message(json.dumps(SAID).encode())
    assert isinstance(said, DaysAwayMsg)
    assert build_command(said, "sg") == away("marcus", actor=SG)


@pytest.mark.parametrize(
    "wrong",
    [
        {"days": -1},
        {"days": 93},
        {"days": True},
        {"who": []},
        {"who": [WENT] * 201},
        {"who": [{**WENT, "instead_of": -1}]},
        {"who": [{**WENT, "name": "Marcus"}]},
        {"season": "Lent"},
        {"read": {}},
    ],
)
def test_a_message_that_says_no_such_thing_is_malformed(wrong: dict[str, Any]):
    with pytest.raises(WireProtocolError) as caught:
        decode_client_message(json.dumps({**SAID, **wrong}).encode())
    assert caught.value.code == "malformed"


#: A plan as an Armarius that kept nowhere whether its days were settled had it.
PLANNED = SeasonPlan(
    id="p",
    character_id="marcus",
    year=1220,
    season="Spring",
    activity=STUDY,
    days_away=40,
)


SETTLED = ("$.days_away_settled",)


def test_days_away_of_an_older_saga_open_as_settled(tmp_path: Path):
    home = replace(PLANNED, id="q", character_id="jocosa", days_away=0)
    path = new_saga(tmp_path, MARCUS, JOCOSA, PLANNED, home)
    with closing(sqlite3.connect(path)) as raw, raw:
        without_making(raw)
        # Their fields are as that version had them.
        raw.execute("UPDATE season_plan SET body = json_remove(body, ?)", SETTLED)
        raw.execute("UPDATE saga SET body = json_remove(body, '$.default_plans')")
        drop_requests(raw)
        without_diary_kinds(raw)
        raw.executescript("DROP TABLE disclosure; PRAGMA user_version = 36")
    with SagaStore.open(path) as saga:
        settled = replace(PLANNED, days_away_settled=40)
        assert saga.get(SeasonPlan, "p").record == settled
        assert saga.get(SeasonPlan, "q").record == home
        assert saga.info() == INFO


def test_days_already_told_apart_are_left_as_they_were(tmp_path: Path):
    path = new_saga(tmp_path, MARCUS, replace(PLANNED, days_away_settled=20))
    with closing(sqlite3.connect(path)) as raw:
        drop_requests(raw)
        without_diary_kinds(raw)
        without_making(raw)
        raw.executescript("DROP TABLE disclosure; PRAGMA user_version = 36")
    with SagaStore.open(path) as saga:
        assert saga.get(SeasonPlan, "p").record.days_away_settled == 20


@pytest.mark.parametrize(
    "said",
    [
        {"place_id": "hall"},
        {"book_id": "tome"},
        {"book_shared": True},
        {"work_excused": True},
    ],
)
def test_a_season_with_no_activity_says_only_that_they_are_away(said: dict[str, Any]):
    with pytest.raises(ValueError, match="has no activity"):
        replace(PLANNED, activity=None, **said)


def test_days_away_of_an_older_export_come_settled(tmp_path: Path):
    """An export that tells them apart is read as it says."""
    with SagaStore.open(new_saga(tmp_path, MARCUS, PLANNED)) as saga:
        now = export_saga(saga)
    document = json.loads(now)
    document["format_version"] = 7
    del document["records"]["season_plan"][0]["days_away_settled"]
    for name, text, days in (("old", json.dumps(document), 40), ("now", now, 0)):
        with import_saga(text, tmp_path / f"{name}.armarius") as copy:
            kept = copy.get(SeasonPlan, "p").record
            assert kept == replace(PLANNED, days_away_settled=days)
