"""Time lost to wounds at the Command seam: which days of a season are counted
as the date moves, and what puts them back (DE p. 405)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, get_args

import pytest
from conftest import (
    assert_refused_unchanged,
    diary_read,
    drop_books,
    new_saga,
    without_diary_kinds,
    without_parens,
    writer_on,
)
from season_kit import SPRING, planning, plans

from armarius.calendarium import SeasonYear, first_morning, last_night
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Advance,
    AdvanceSeason,
    Applied,
    Command,
    Desk,
    SeasonRuling,
    Seat,
    SetDate,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.due import Due, DueSource, Outcome, Working
from armarius.diary_lines import DiaryLine
from armarius.port import planned_seasons, seasons_owed
from armarius.records import (
    AbilityXp,
    Activity,
    Character,
    DaysHurt,
    PlanSubject,
    SagaDate,
    SagaInfo,
    SeasonPlan,
    Wound,
    WoundLevel,
)
from armarius.remote.protocol import (
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.rules import NO_TIME_LOST, TimeLost, seasons, time_lost
from armarius.rules.breakdown import Breakdown, Line
from armarius.rules.time_lost import WOUNDS_CITATION, Effort, kept_from
from armarius.seats import Viewer
from armarius.store import SagaReader, SagaReads, SagaStore

SUMMER = SeasonYear("Summer", 1220)
AWARENESS = PlanSubject(ability_id="ab_awareness")
WATCH = Activity(name="exposure", subjects=(AWARENESS,))
WATCH_AND_READ = replace(
    WATCH, subjects=(AWARENESS, PlanSubject(ability_id="ab_charm"))
)
BEGINS = first_morning(SPRING)
ENDS = last_night(SPRING)
JUNE = SagaDate(year=1220, month=6, day=10)


def hurt(*levels: WoundLevel) -> Character:
    wounds = tuple(
        Wound(
            id=f"w{at}",
            level=level,
            cause="injury",
            day_taken=BEGINS,
            interval_from=BEGINS,
        )
        for at, level in enumerate(levels)
    )
    return Character(id="ann", name="Ann", storyguide_id="sg", wounds=wounds)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(
        tmp_path,
        hurt("Medium"),
        Character(id="bob", name="Bob"),
        info=SagaInfo(name="Durenmar", date=BEGINS),
    )


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        yield single


def ann(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "ann").record


def whole(path: Path) -> WholeSaga:
    with SagaReader.open(path) as saga:
        return WholeSaga(saga.change_counter)


def done(writer: SingleWriter, asked: Command | UndoAdvance) -> None:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result


def advance(
    writer: SingleWriter, path: Path, to: SagaDate, *sources: DueSource
) -> None:
    done(writer, Advance(actor=Desk(), read=whole(path), target=to, sources=sources))


def spring(moderate: int = 0, severe: int = 0, until: SagaDate = ENDS) -> DaysHurt:
    return DaysHurt(until=until, moderate=moderate, severe=severe)


@pytest.mark.parametrize(
    ("levels", "counted"),
    [
        (("Light", "Light"), None),
        (("Medium",), spring(moderate=92)),
        (("Heavy",), spring(moderate=92)),
        (("Heavy", "Light"), spring(severe=92)),
        (("Incapacitating",), spring(severe=92)),
    ],
)
def test_every_day_of_a_season_at_a_penalty_is_counted(
    tmp_path: Path, levels: tuple[WoundLevel, ...], counted: DaysHurt | None
):
    path = new_saga(
        tmp_path, hurt(*levels), info=SagaInfo(name="Durenmar", date=BEGINS)
    )
    with writer_on(path) as writer:
        advance(writer, path, last_night(SPRING))
    assert ann(path).days_hurt == counted


def test_a_day_is_counted_once_at_its_night_however_the_date_gets_there(
    writer: SingleWriter, path: Path
):
    first = replace(BEGINS, night=True)
    advance(writer, path, first)
    assert ann(path).days_hurt == spring(moderate=1, until=first)
    advance(writer, path, replace(BEGINS, day=2))
    assert ann(path).days_hurt == spring(moderate=1, until=first)
    thirtieth = replace(BEGINS, day=30)
    advance(writer, path, thirtieth)
    assert ann(path).days_hurt == spring(moderate=29, until=thirtieth)


def test_days_are_counted_by_the_wounds_of_each(writer: SingleWriter, path: Path):
    """A wound that worsens on the way counts as it was until then."""
    worsens = replace(BEGINS, day=11)

    def source(saga: SagaReads, last: SagaDate, _: object) -> Due | None:
        who = saga.get(Character, "ann").record

        def work(working: Working) -> Outcome:
            working.put(replace(who, wounds=hurt("Heavy", "Medium").wounds))
            return Outcome(DiaryLine("Ann is worse.", "wound"))

        return (
            None
            if len(who.wounds) > 1
            else Due(when=worsens, record_id="ann", work=work)
        )

    rests = replace(BEGINS, day=15, night=True)
    advance(writer, path, rests, source)
    assert ann(path).days_hurt == spring(moderate=10, severe=5, until=rests)


def test_a_date_set_by_hand_counts_nothing_and_a_new_season_starts_at_none(
    writer: SingleWriter, path: Path
):
    advance(writer, path, replace(BEGINS, day=21))
    done(writer, SetDate(actor=Desk(), read=whole(path), target=BEGINS))
    counted = spring(moderate=20, until=replace(BEGINS, day=21))
    assert ann(path).days_hurt == counted
    # The same days again were counted already.
    advance(writer, path, replace(BEGINS, day=11))
    assert ann(path).days_hurt == counted
    advance(writer, path, last_night(SPRING))
    assert ann(path).days_hurt == spring(moderate=92)
    done(writer, AdvanceSeason(actor=Desk(), read=whole(path), sources=()))
    advance(writer, path, JUNE)
    assert ann(path).days_hurt == DaysHurt(until=JUNE, moderate=9)
    done(writer, UndoAdvance(actor=Desk()))
    assert ann(path).days_hurt == spring(moderate=92)


def test_days_hurt_are_told_only_to_whoever_reads_of_them(
    writer: SingleWriter, path: Path
):
    writer.admit("sg", "storyguide")
    writer.admit("ana", "player")
    advance(writer, path, last_night(SPRING))
    with SagaReader.open(path) as saga:
        told = [entry.words for entry in saga.diary()]
        mine, theirs = (
            diary_read(saga, viewer)
            for viewer in (Viewer("sg", "storyguide"), Viewer("ana", "player"))
        )
    line = "Ann has been badly hurt in Spring 1220: 92 days at -3 to -5."
    assert line in told
    assert line in [entry.words for entry in mine]
    assert "Ann" not in " ".join(entry.words for entry in theirs)


@pytest.mark.parametrize(
    ("total", "halved", "left"),
    [
        (15, False, [15, 10, 5, 0]),  # The table of p. 379.
        (2, False, [2, 2, 1, 0]),  # Exposure, "Round any fractions up".
        (15, True, [7, 5, 3, 0]),  # p. 405, a half rounded down as p. 6 has it.
        (2, True, [1, 1, 1, 0]),
    ],
)
def test_each_month_lost_takes_a_third(total: int, halved: bool, left: list[int]):
    line = Line(source_id="base", label="Base", amount=total, citation=WOUNDS_CITATION)
    whole_total = Breakdown(total_kind="advancement_total", lines=(line,))
    lost = [TimeLost(months=months, halved=halved) for months in range(4)]
    made = [replace(whole_total, ratios=each.ratios).total for each in lost]
    assert made == left


@pytest.mark.parametrize(
    ("moderate", "severe", "away", "lost"),
    [
        (29, 0, 0, NO_TIME_LOST),
        (30, 0, 0, TimeLost(halved=True, no_labor=True, hurt_halves=True)),
        (0, 29, 0, NO_TIME_LOST),
        (0, 30, 0, TimeLost(months=1, no_labor=True, months_hurt=1)),
        (1, 29, 0, TimeLost(no_labor=True)),
        (0, 59, 0, TimeLost(months=1, no_labor=True, months_hurt=1)),
        (0, 90, 0, TimeLost(months=3, no_labor=True, months_hurt=3)),
        (
            30,
            60,
            0,
            TimeLost(
                months=2, halved=True, no_labor=True, months_hurt=2, hurt_halves=True
            ),
        ),
        (0, 0, 29, NO_TIME_LOST),
        (0, 0, 90, TimeLost(months=3)),
        (0, 15, 15, TimeLost(months=1)),
        # A day both away and hurt is one day lost, and Spring has 92.
        (0, 92, 92, TimeLost(months=3, no_labor=True, months_hurt=3)),
        (
            92,
            0,
            62,
            TimeLost(months=2, halved=True, no_labor=True, hurt_halves=True),
        ),
        (92, 0, 63, TimeLost(months=2, no_labor=True, hurt_halves=True)),
    ],
)
def test_what_days_hurt_and_away_take_from_a_season(
    moderate: int, severe: int, away: int, lost: TimeLost
):
    days = spring(moderate, severe) if moderate or severe else None
    who = Character(id="ann", name="Ann", days_hurt=days)
    assert time_lost(who, SPRING, away) == lost
    assert time_lost(who, SeasonYear("Spring", 1221)) == NO_TIME_LOST


def test_a_month_hurt_bars_labor_and_only_a_whole_season_lost_bars_study():
    """DE p. 405. Nothing bars what asks nothing of them."""
    hurt_month, away_month = TimeLost(no_labor=True), TimeLost(months=1)
    gone = TimeLost(months=3)
    barred = [
        [effort for effort in get_args(Effort) if kept_from(effort, lost)]
        for lost in (NO_TIME_LOST, hurt_month, away_month, gone)
    ]
    assert barred == [[], ["labor"], [], ["study", "labor"]]


@pytest.mark.parametrize(
    ("levels", "doing", "gained", "told"),
    [
        (
            ("Medium",),
            WATCH,
            {"ab_awareness": 1},
            "They gained 1 xp: 1 in Awareness. Their wounds halved what they could "
            "learn.",
        ),
        # Half of each one's own total of 1 (DE p. 376) is nothing.
        (
            ("Medium",),
            WATCH_AND_READ,
            {},
            "They gained nothing. Their wounds halved what they could learn.",
        ),
        (
            ("Heavy", "Light"),
            WATCH_AND_READ,
            {},
            "They gained nothing. They lost 3 months of it.",
        ),
    ],
)
def test_a_season_hurt_gives_less_and_one_lost_to_wounds_waits_for_nobody(
    tmp_path: Path,
    levels: tuple[WoundLevel, ...],
    doing: Activity,
    gained: dict[str, int],
    told: str,
):
    """The player of somebody hurt all season need plan nothing for them, as
    there is nothing left of it to plan."""
    who = replace(hurt(*levels), owner="ana", type="companion", storyguide_id="")
    who = replace(who, default_plan=doing)
    path = new_saga(tmp_path, who, info=SagaInfo(name="Durenmar", date=BEGINS))
    with writer_on(path) as writer:
        if levels == ("Medium",):
            planned = planning(path, Desk(), activity=doing, who="ann")
            done(writer, planned)
        done(writer, AdvanceSeason(actor=Desk(), read=whole(path), sources=()))
    assert {each.id: each.xp for each in ann(path).abilities} == gained
    with SagaReader.open(path) as saga:
        words = [entry.words for entry in saga.diary()]
    assert [each for each in words if each.endswith(told)]


@pytest.fixture(name="ruled")
def ruled_fixture(tmp_path: Path) -> Iterator[tuple[SingleWriter, Path]]:
    """A saga with somebody Ana plays and only the storyguide `sg` runs, and with
    Exposure as something they please to do."""
    who = Character(id="ann", name="Ann", type="companion", known=True)
    who = replace(who, owner="ana", storyguide_id="sg")
    path = new_saga(tmp_path, who)
    with pytest.MonkeyPatch.context() as patch, writer_on(path) as writer:
        free = replace(seasons.ACTIVITIES["exposure"], use=lambda _: "free")
        patch.setattr(seasons, "ACTIVITIES", {"exposure": free})
        writer.admit("ana", "player")
        for storyguide in ("sg", "other"):
            writer.admit(storyguide, "storyguide")
        yield writer, path


def rulings(path: Path) -> list[tuple[str, int, bool]]:
    return [
        (each.season, each.days_away, each.work_excused) for each in plans(path, "ann")
    ]


def test_only_their_storyguide_says_they_are_away_or_need_not_work(
    ruled: tuple[SingleWriter, Path],
):
    writer, path = ruled
    with SagaReader.open(path) as saga:
        read = dict(saga.versions(["ann"]))
    asked: dict[str, Any] = {"request_id": "r", "character_id": "ann", "read": read}
    asked |= {"year": 1220, "season": "Spring"}
    asked["activity"] = {
        "name": "exposure",
        "subjects": [{"ability_id": "ab_awareness"}],
    }
    ruling = {"days_away": 30, "work_excused": True}

    def sent(seat: str, role: str, **said: Any) -> Any:
        message: Any = decode_client_message(
            json.dumps(asked | {"as_role": role} | said).encode()
        )
        return build_command(message, seat)

    as_ruled = {"type": "plan_season_ruled"} | ruling
    malformed: tuple[dict[str, Any], ...] = (
        {"type": "plan_season"} | ruling,
        {"type": "plan_season", "days_away": 0},
        as_ruled | {"days_away": 93},
        as_ruled | {"days_away": -1},
        as_ruled | {"activity": None},
        {"type": "plan_season_ruled", "days_away": 3},
    )
    for bad in malformed:
        with pytest.raises(WireProtocolError) as caught:
            sent("ana", "player", **bad)
        assert caught.value.code == "malformed"
    for seat, role in (("ana", "player"), ("other", "storyguide")):
        for said in ({}, {"days_away": 0, "work_excused": False}):
            ruling_of = sent(seat, role, **(as_ruled | said))
            assert_refused_unchanged(writer, path, ruling_of, reason="not permitted")
    done(writer, sent("sg", "storyguide", **as_ruled))
    assert rulings(path) == [("Spring", 30, True)]


def test_a_change_to_a_plan_keeps_what_its_storyguide_ruled(
    ruled: tuple[SingleWriter, Path],
):
    """All but an excuse for something else. No player is rid of days away."""
    writer, path = ruled

    def plan(seat: str, **said: Any) -> None:
        done(writer, planning(path, Seat(seat), who="ann", **said))

    def refused(words: str, seat: str = "ana", **said: Any) -> None:
        asked = planning(path, Seat(seat), who="ann", **said)
        assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)

    away = SeasonRuling(days_away=40, work_excused=True)
    short = "Ann owes 2 seasons of work in 1220, and this would leave none."
    refused(short, seat="sg", activity=WATCH, times=4)
    plan("sg", activity=WATCH, times=4, ruling=away)
    with SagaReader.open(path) as saga:
        told = list(saga.diary())[-1].words
    assert told.endswith(
        " They are away for 40 days of Spring 1220. It counts as work they owe."
    )
    rest = [(each, 0, True) for each in ("Summer", "Autumn", "Winter")]
    assert rulings(path) == [("Spring", 40, True), *rest]
    plan("ana", activity=WATCH, later=True)
    assert rulings(path) == [("Spring", 40, True), *rest]
    refused("only the storyguide can drop that plan", activity=None)
    refused("only the storyguide can drop that plan", activity=None, later=True)

    # Seasons excused count as work, and something else isn't excused.
    plan("ana", activity=WATCH_AND_READ)
    assert rulings(path) == [("Spring", 40, False), *rest]
    refused("leave none", activity=WATCH_AND_READ, later=True, season=SUMMER)
    assert rulings(path)[0] == ("Spring", 40, False)
    spring_is = f"{SPRING} has 92 days."
    refused(spring_is, seat="sg", activity=WATCH, ruling=SeasonRuling(days_away=93))
    plan("sg", activity=None, later=True)
    assert rulings(path) == rest


def test_days_away_outlast_the_run_they_are_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """They hold up what the rest of a run is changed to, and stay planned when it
    gets to its goal early."""
    who = Character(
        id="ann",
        name="Ann",
        type="companion",
        owner="ana",
        abilities=(AbilityXp(id="ab_awareness", xp=3),),
    )
    first = SeasonPlan(
        id="p1",
        character_id="ann",
        year=1220,
        season="Spring",
        activity=WATCH,
        run_id="run",
        goal=1,
    )
    away = replace(first, id="p2", season="Summer", days_away=92)
    away = replace(away, days_away_settled=92)
    path = new_saga(
        tmp_path, who, first, away, replace(first, id="p3", season="Autumn")
    )
    doing = seasons.ACTIVITIES["exposure"]
    with monkeypatch.context() as patch:
        study = replace(doing, effort=lambda context, doing: "study")
        patch.setattr(seasons, "ACTIVITIES", {"exposure": study})
        later = planning(path, Desk(), activity=WATCH, who="ann", later=True)
        with writer_on(path) as writer:
            assert_refused_unchanged(
                writer, path, later, reason="invalid", match="lost all three months"
            )
    with writer_on(path) as writer:
        done(writer, AdvanceSeason(actor=Desk(), read=whole(path), sources=()))
    assert rulings(path) == [("Spring", 0, False), ("Summer", 92, False)]
    # It says only that they are away, which nobody has settled with no plan.
    assert plans(path, "ann")[1] == replace(
        away, activity=None, run_id="", goal=None, days_away_settled=0
    )


def test_a_run_until_done_goes_round_a_season_they_are_away_for_the_whole_of(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    who = Character(id="ann", name="Ann", type="companion", owner="ana")
    gone = SeasonPlan(
        id="gone",
        character_id="ann",
        year=1220,
        season="Summer",
        activity=None,
        days_away=92,
    )
    path = new_saga(tmp_path, who, gone)
    study = replace(seasons.ACTIVITIES["exposure"], effort=lambda *_: "study")
    monkeypatch.setattr(seasons, "ACTIVITIES", {"exposure": study})
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), activity=WATCH, who="ann", until=1))
        done(writer, AdvanceSeason(actor=Desk(), read=whole(path), sources=()))
    spring, summer, autumn = plans(path, "ann")
    assert spring.applied and summer == gone
    assert (autumn.season, autumn.goal) == ("Autumn", 1)


@pytest.mark.parametrize(("moderate", "severe"), [(0, 0), (-1, 2), (92, 1), (True, 0)])
def test_days_hurt_are_some_of_one_season(moderate: int, severe: int):
    with pytest.raises((TypeError, ValueError)):
        spring(moderate=moderate, severe=severe)


def test_an_older_saga_opens_with_no_days_hurt_or_away(tmp_path: Path):
    who = Character(id="ann", name="Ann")
    plan = SeasonPlan(
        id="p1", character_id="ann", year=1220, season="Spring", activity=WATCH
    )
    path = new_saga(tmp_path, who, plan)
    with sqlite3.connect(path) as raw:
        for table, names in (
            ("character", ("days_hurt",)),
            ("season_plan", ("days_away", "work_excused")),
        ):
            ((body,),) = raw.execute(f"SELECT body FROM {table}")
            fields = json.loads(body)
            for name in names:
                del fields[name]
            raw.execute(f"UPDATE {table} SET body = ?", (json.dumps(fields),))
        without_diary_kinds(raw)
        drop_books(raw)
        without_parens(raw)
        raw.execute("PRAGMA user_version = 30")
    raw.close()
    with SagaStore.open(path) as saga:
        assert saga.get(Character, "ann").record == who
        assert saga.get(SeasonPlan, "p1").record == plan


def test_a_run_goes_on_excused_but_not_away_and_a_viewer_is_told_why(
    ruled: tuple[SingleWriter, Path],
):
    writer, path = ruled
    ruling = SeasonRuling(days_away=61, work_excused=True)
    asked = planning(path, Seat("sg"), activity=WATCH, who="ann", ruling=ruling)
    done(writer, replace(asked, until=1))
    drop = planning(path, Seat("sg"), activity=None, who="ann", season=SUMMER)
    done(writer, replace(drop, later=True))
    catalog = load_definitive_edition()
    with SagaReader.open(path) as saga:
        player, stranger = Viewer("ana", "player"), Viewer("ben", "player")
        shown = planned_seasons(saga, player, "ann", catalog)
        theirs = planned_seasons(saga, stranger, "ann", catalog)
        owed = seasons_owed(saga, player, "ann", catalog, 1220)
        assert seasons_owed(saga, stranger, "ann", catalog, 1220) is None
    assert shown and theirs and owed
    assert (shown[0].days_away, shown[0].gains, shown[0].lost) == (
        61,
        "1 experience in Awareness",
        "They lost 2 months of it.",
    )
    assert (theirs[0].days_away, theirs[0].lost) == (61, "")
    assert (owed.work.total, owed.worship.total, owed.free) == (2, 0, 2)
    done(writer, AdvanceSeason(actor=Desk(), read=whole(path), sources=()))
    assert rulings(path) == [("Spring", 61, True), ("Summer", 0, True)]
