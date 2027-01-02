"""Run Downtime at the port: who may ask for it, when it is asked about first,
whose dice it offers, and what it says it waits for."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, writer_on
from rules_kit import wound
from season_kit import SPRING
from test_bound_to_realm import ANN, HOME, KEEP
from test_downtime import MARCUS, PELAGIUS

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.port.downtime import DowntimeCheck, DowntimeForm, downtime_act
from armarius.records import BoundCheck, Record, Season, WhoRolls
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
#: Its Recovery roll is due as the saga opens.
HURT = replace(
    PELAGIUS,
    wounds=(replace(wound("Light"), interval_from=replace(INFO.date, year=1219)),),
)


def saga(folder: Path, *records: Record, who_rolls: WhoRolls = "app") -> Path:
    return new_saga(folder, *records, info=replace(INFO, who_rolls=who_rolls))


def check(path: Path, until: SeasonYear, *, own_dice: bool = False) -> Any:
    asked = DowntimeCheck(began=INFO.date, until=until, own_dice=own_dice)
    with SagaReader.open(path) as reader:
        return asked.request(reader, DESKTOP, CATALOG)


@pytest.mark.parametrize(
    ("records", "who_rolls", "until", "asks"),
    [
        ((PELAGIUS,), "app", SeasonYear("Spring", 1230), False),
        ((PELAGIUS,), "app", SeasonYear("Summer", 1230), True),
        ((HURT,), "app", SeasonYear("Summer", 1230), True),
        ((HURT,), "allowed", SeasonYear("Summer", 1230), True),
        ((HURT,), "every", SeasonYear("Summer", 1230), False),
        ((MARCUS,), "app", SeasonYear("Summer", 1230), False),
    ],
)
def test_a_run_over_ten_years_that_can_begin_is_asked_about(
    tmp_path: Path,
    records: tuple[Record, ...],
    who_rolls: WhoRolls,
    until: SeasonYear,
    asks: bool,
) -> None:
    """A roll that the app makes keeps no run from beginning."""
    request = check(saga(tmp_path, *records, who_rolls=who_rolls), until)
    assert (request.title == "Run over Ten Years?") is asks
    assert bool(request.asked().says) is asks


@pytest.mark.parametrize(
    ("own_dice", "stopped"), [(True, "dice due"), (False, "plans")]
)
def test_what_a_run_waits_for_is_what_it_was_refused_for(
    tmp_path: Path, own_dice: bool, stopped: str
) -> None:
    path = saga(tmp_path, MARCUS, HURT, who_rolls="allowed")
    request = check(path, SeasonYear("Winter", 1220), own_dice=own_dice)
    with writer_on(path) as writer:
        asked = request.command({})
        result = assert_refused_unchanged(writer, path, asked, reason="invalid")
    assert ("waits for its dice" in result.words) is own_dice
    assert request.refused(result).downtime.stopped == stopped


@pytest.mark.parametrize(("season", "offered"), [("Summer", False), ("Autumn", True)])
def test_dice_are_offered_for_a_roll_only_a_later_season_may_call_for(
    tmp_path: Path, season: Season, offered: bool
) -> None:
    """DE p. 120: she is well this Spring, as it is rolled for already."""
    well = replace(
        ANN, last_bound_check=BoundCheck(season="Spring", year=1220, failed=False)
    )
    path = saga(tmp_path, KEEP, HOME, well, who_rolls="allowed")
    with SagaReader.open(path) as reader:
        request: Any = DowntimeForm(season=SPRING).request(reader, DESKTOP, CATALOG)
    asked = request.asked({"season": season, "year": 1220})
    assert ("Dice" in [each.label for each in asked.questions]) is offered


def test_only_a_storyguide_with_a_season_left_to_run_to_is_offered_it() -> None:
    last, before = SeasonYear("Winter", 9999), SeasonYear("Autumn", 9999)
    assert downtime_act(DESKTOP, last) is None
    assert downtime_act(DESKTOP, before) is not None
    assert downtime_act(Viewer("ana", "player"), before) is None
