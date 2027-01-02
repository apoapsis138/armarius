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
from armarius.records import Activity, Character, PlanSubject, SeasonPlan
from armarius.store import SagaReader

SPRING, SUMMER = SeasonYear("Spring", 1220), SeasonYear("Summer", 1220)
AUTUMN, WINTER = SeasonYear("Autumn", 1220), SeasonYear("Winter", 1220)
THEORY = PlanSubject(ability_id="ab_magic_theory")
STUDY = Activity(name="exposure", subjects=(THEORY,))
#: Of an Ability no book has, so nobody can.
LOST = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_nothing"),))


def plans(path: Path, who: str = "marcus") -> list[SeasonPlan]:
    with SagaReader.open(path) as saga:
        return [stored.record for stored in saga.season_plans(character_id=who)]


def every_name(path: Path) -> frozenset[tuple[str, str]]:
    """What somebody agrees to who was warned of every name there is to tell."""
    with SagaReader.open(path) as saga:
        people = [each.record for each in saga.find(Character)]
    return frozenset((who.id, other.owner) for who in people for other in people)


def planning(
    path: Path,
    actor: Actor,
    season: SeasonYear = SPRING,
    activity: Activity | None = STUDY,
    who: str = "marcus",
    **said: Any,
) -> PlanSeason:
    """The Command of somebody who has read the character and their plans, and
    agrees to every name it tells."""
    with SagaReader.open(path) as saga:
        read = saga.versions([who]) | {
            stored.record.id: stored.version
            for stored in saga.season_plans(character_id=who)
        }
    asked: dict[str, Any] = {
        "read": RecordsRead({who: 0} | read),
        "agreed": every_name(path),
    } | said
    return PlanSeason(
        actor=actor, character_id=who, season=season, activity=activity, **asked
    )


def advance(writer: SingleWriter, path: Path, actor: Actor | None = None) -> Result:
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    return writer.submit(AdvanceSeason(actor=actor or Desk(), read=read)).result(10)
