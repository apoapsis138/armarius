"""What the tests of Season plans plan, and how they ask for it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from armarius.calendarium import SeasonYear
from armarius.commands import (
    Actor,
    AdvanceSeason,
    Desk,
    PlanSeason,
    RecordsRead,
    Result,
    SingleWriter,
    WholeSaga,
)
from armarius.records import Activity, PlanSubject, SeasonPlan
from armarius.store import SagaReader

SPRING = SeasonYear("Spring", 1220)
THEORY = PlanSubject(ability_id="ab_magic_theory")
STUDY = Activity(name="exposure", subjects=(THEORY,))
#: Of an Ability no book has, so nobody can.
LOST = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_nothing"),))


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


def advance(writer: SingleWriter, path: Path, actor: Actor | None = None) -> Result:
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    return writer.submit(AdvanceSeason(actor=actor or Desk(), read=read)).result(10)
