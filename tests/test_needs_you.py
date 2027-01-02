"""What waits for somebody at the table, as the storyguide and as each player
may have it. No row, count or control may tell a player of anybody else."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, MAY_CAST, new_saga, writer_on
from season_kit import STUDY, plans

from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Command
from armarius.port import FormRequest, needs_you, still_to_plan
from armarius.records import (
    TROUPE,
    Activity,
    Character,
    DaysHurt,
    PlanSubject,
    SagaDate,
    SeasonPlan,
    Wound,
    WoundLevel,
)
from armarius.seats import DESKTOP, TABLE, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA, BEN = Viewer("ana", "player"), Viewer("ben", "player")
SG, OTHER = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
LOST = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_nothing"),))
LATE = SagaDate(year=1220, month=4, day=20)


TAKEN = SagaDate(year=1220, month=3, day=1)

MARCUS = Character(
    id="marcus",
    name="Marcus",
    type="magus",
    owner="ana",
    virtues_and_flaws=MAY_CAST,
)
JOCOSA = Character(
    id="jocosa", name="Jocosa", type="companion", owner="ben", known=True
)
#: Nobody but the storyguide `other` knows of them.
HIDDEN = Character(id="hidden", name="Tremere", type="grog", storyguide_id="other")


def wounded(who: Character, level: WoundLevel = "Medium") -> Character:
    wound = Wound(
        id=f"w-{who.id}",
        level=level,
        cause="injury",
        day_taken=TAKEN,
        interval_from=TAKEN,
    )
    return replace(who, wounds=(wound,))


def planned(who: str, activity: Activity | None = STUDY, days: int = 0) -> SeasonPlan:
    return SeasonPlan(
        id=f"plan-{who}",
        character_id=who,
        year=1220,
        season="Spring",
        activity=activity,
        days_away=days,
    )


#: Each of them in every group somebody like them can be in.
BUSY = (
    wounded(MARCUS),
    planned("marcus", LOST, 40),
    wounded(JOCOSA),
    planned("jocosa", None, 40),
    wounded(HIDDEN),
    planned("hidden", STUDY, 40),
)


def rows(path: Path, viewer: Viewer) -> dict[str, list[tuple[str, str, bool]]]:
    """Each group's rows by its title: who, why, and whether they can settle it."""
    with SagaReader.open(path) as saga:
        return {
            group.title: [
                (r.entry.cells[0], r.entry.cells[2], bool(r.entry.acts))
                for r in group.rows
            ]
            for group in needs_you(saga, viewer, CATALOG)
        }


AWAY = "40 days away: an Adventure, or a shortened season"
ROLL = "Medium Wound: roll due 1 April 1220"
CANT = "✘ Exposure: The catalog has no such Ability."
NOTHING = "Nothing planned for Spring 1220"


@pytest.fixture(name="busy")
def busy_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, *BUSY, info=replace(INFO, date=LATE))


def test_a_player_has_rows_for_their_own_characters_and_no_hint_of_others(busy: Path):
    assert rows(busy, ANA) == {
        "A plan that can't happen": [("Marcus", CANT, True)],
        "A recovery roll waiting": [("Marcus", ROLL, True)],
        "Days away to settle": [("Marcus", AWAY, True)],
    }
    assert rows(busy, BEN) == {
        "No plan": [("Jocosa", NOTHING, True)],
        "A recovery roll waiting": [("Jocosa", ROLL, True)],
        "Days away to settle": [("Jocosa", AWAY, True)],
    }
    for nobody in (Viewer("cai", "player"), TABLE):
        assert rows(busy, nobody) == {}


def test_a_storyguide_has_all_they_run_and_learns_nothing_of_anothers(busy: Path):
    everything = rows(busy, OTHER)
    assert list(everything) == [
        "No plan",
        "A plan that can't happen",
        "A recovery roll waiting",
        "Days away to settle",
    ]
    assert ("Tremere", AWAY, True) in everything["Days away to settle"]
    for viewer in (SG, DESKTOP):
        without = {
            title: [row for row in listed if row[0] != "Tremere"]
            for title, listed in everything.items()
        }
        assert rows(busy, viewer) == without


def test_a_storyguide_is_told_who_holds_the_season_though_another_runs_them(
    tmp_path: Path,
):
    marcus = replace(wounded(MARCUS), storyguide_id="other")
    path = new_saga(
        tmp_path, marcus, planned("marcus", None, 40), info=replace(INFO, date=LATE)
    )
    assert rows(path, SG) == {"No plan": [("Marcus", NOTHING, False)]}


def test_an_adventure_waits_for_its_number_and_then_to_be_shared_out(tmp_path: Path):
    """Days away take nothing from one (DE p. 376), so none are left to settle."""
    adventure = Activity(name="adventure")
    short = Activity(
        name="adventure",
        subjects=(PlanSubject(ability_id="ab_awareness"),),
        shares=(2,),
    )
    path = new_saga(
        tmp_path,
        MARCUS,
        planned("marcus", adventure, 40),
        JOCOSA,
        replace(planned("jocosa", short, 40), source_quality=8),
        HIDDEN,
        planned("hidden", adventure, 40),
        info=replace(INFO, date=LATE),
    )
    given = "The storyguide hasn't given this Adventure a Source Quality."
    shared = "✘ Adventure: 6 points to share."
    assert rows(path, ANA) == {"No Source Quality": [("Marcus", given, True)]}
    assert rows(path, BEN) == {"A plan that can't happen": [("Jocosa", shared, True)]}
    assert rows(path, SG) == {
        "A plan that can't happen": [("Jocosa", shared, True)],
        "No Source Quality": [("Marcus", given, True)],
    }
    # The season doesn't wait for a grog, who would spend it as by default.
    assert rows(path, OTHER)["No Source Quality"] == [
        ("Marcus", given, True),
        ("Tremere", given, True),
    ]
    # One who can do nothing at all goes on none, whatever it is worth.
    (tmp_path / "down").mkdir()
    down = wounded(HIDDEN, "Incapacitating")
    still = new_saga(
        tmp_path / "down",
        down,
        planned("hidden", adventure, 40),
        info=replace(INFO, date=LATE),
    )
    assert "No Source Quality" not in rows(still, OTHER)
    with SagaReader.open(path) as saga:
        listed = still_to_plan(saga, ANA, CATALOG).rows
        assert [each.entry.cells[::2] for each in listed] == [
            ("Jocosa", shared),
            ("Marcus", "No Source Quality"),
        ]


def test_the_still_to_plan_are_the_same_for_everyone_at_the_table(busy: Path):
    with SagaReader.open(busy) as saga:
        for viewer in (ANA, BEN, SG, DESKTOP):
            listed = still_to_plan(saga, viewer, CATALOG).rows
            assert [each.entry.cells[::2] for each in listed] == [
                ("Jocosa", "No plan"),
                ("Marcus", CANT),
            ]
        by_ana = still_to_plan(saga, ANA, CATALOG).rows
        assert [bool(each.entry.acts) for each in by_ana] == [False, True]


@pytest.mark.parametrize(
    ("record", "changes"),
    [
        (MARCUS, {"play_state": "In Creation"}),
        (MARCUS, {"dead_on": TAKEN, "death_cause": "injury"}),
        (MARCUS, {"baneful_circumstances": True}),
    ],
)
def test_somebody_who_cant_be_waited_for_isnt(
    tmp_path: Path, record: Character, changes: dict[str, object]
):
    who = replace(wounded(record), **changes)
    plan = [] if "play_state" in changes else [planned("marcus")]
    path = new_saga(tmp_path, who, *plan, info=replace(INFO, date=LATE))
    assert rows(path, DESKTOP) == {}


@pytest.mark.parametrize(
    ("days", "hurt", "waits"),
    [
        (29, 0, False),
        (30, 0, True),
        (92, 0, True),
        # Days badly hurt count towards the month, and alone are nobody's to settle.
        (15, 15, True),
        (0, 30, False),
    ],
)
def test_days_away_wait_to_be_settled_once_they_take_a_month(
    tmp_path: Path, days: int, hurt: int, waits: bool
):
    """DE p. 379: each full month lost takes a third of what they would learn."""
    lost = DaysHurt(until=LATE, severe=hurt) if hurt else None
    grog = replace(HIDDEN, storyguide_id="", days_hurt=lost)
    path = new_saga(tmp_path, grog, planned("hidden", STUDY, days))
    assert ("Days away to settle" in rows(path, DESKTOP)) is waits


def test_a_row_goes_once_what_it_asks_is_done(tmp_path: Path):
    """The same saga, read again after its own form is saved."""
    path = new_saga(tmp_path, replace(MARCUS, owner=TROUPE))
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        writer.admit("ana", "player")
        ((row,),) = [group.rows for group in needs_you(saga, ANA, CATALOG)]
        (act,) = row.entry.acts
        form = act.form.request(saga, ANA, CATALOG)
        assert isinstance(form, FormRequest)
        answers = {each.key: each.now for each in form.asked({}).questions}
        command = form.command(answers)
        assert isinstance(command, Command)
        made = writer.submit(command).result(10)
        assert isinstance(made, Applied)
        assert needs_you(saga, ANA, CATALOG) == ()
    assert len(plans(path)) == 1
