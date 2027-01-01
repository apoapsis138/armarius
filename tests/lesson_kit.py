"""The teachers and students that the tests of lessons use."""

from __future__ import annotations

from typing import Any

from conftest import MAY_CAST

from armarius.commands import Seat
from armarius.records import (
    AbilityXp,
    Activity,
    Character,
    Covenant,
    Place,
    PlanSubject,
    TakenEntry,
)

ANA, BEN, SG, OTHER = Seat("ana"), Seat("ben"), Seat("sg"), Seat("other")
AWARENESS = PlanSubject(ability_id="ab_awareness")
TEACHING_IT = PlanSubject(ability_id="ab_teaching")
OCCITAN = PlanSubject(ability_id="ab_living_language", detail="Occitan")
LATIN = PlanSubject(ability_id="ab_dead_language", detail="Latin")
#: The experience for a score, by the score.
XP = {0: 0, 1: 5, 2: 15, 3: 30, 4: 50, 5: 75, 6: 105}


def scores(**by_id: int) -> tuple[AbilityXp, ...]:
    """Everyone speaks Occitan unless they are said to have a score of 0 in it."""
    asked = {"living_language": 5} | by_id
    details = {"living_language": "Occitan", "dead_language": "Latin"}
    return tuple(
        AbilityXp(id=f"ab_{name}", detail=details.get(name, ""), xp=XP[score])
        for name, score in asked.items()
        if score
    )


def person(who: str, name: str, *, gifted: bool = False, **said: Any) -> Character:
    entries: tuple[TakenEntry, ...] = MAY_CAST if gifted else ()
    usual: dict[str, Any] = {
        "type": "companion",
        "virtues_and_flaws": entries,
        "abilities": scores(),
    }
    return Character(id=who, name=name, **(usual | said))


def teaching(
    subject: PlanSubject = AWARENESS, *exposure: PlanSubject, **said: Any
) -> Activity:
    return Activity(
        name="teaching",
        subjects=(subject,),
        exposure=exposure or (TEACHING_IT,),
        **said,
    )


def taught(subject: PlanSubject = AWARENESS) -> Activity:
    return Activity(name="taught", subjects=(subject,))


def training(subject: PlanSubject, **said: Any) -> Activity:
    return Activity(name="training", subjects=(subject,), **said)


def trained(subject: PlanSubject) -> Activity:
    return Activity(name="trained", subjects=(subject,))


CRYPT = Place(id="crypt", name="The Crypt", storyguide_id="sg")
HALL = Place(id="hall", name="The Hall", known=True)
LIBRARY = Place(id="library", name="A Library", known=True)
HOME = Covenant(id="home", name="Durenmar", known=True, place_id="hall")
