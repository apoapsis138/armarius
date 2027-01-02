"""The teachers and students that the tests of lessons use."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from conftest import MAY_CAST, new_saga
from season_kit import planning

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    Delete,
    PlanSeason,
    Put,
    RecordsRead,
    Seat,
    SingleWriter,
)
from armarius.port import Asked, SectionView
from armarius.port.forms import ActForm
from armarius.port.plan_season import PlanSeasonForm
from armarius.records import (
    AbilityXp,
    Activity,
    Art,
    ArtXp,
    Character,
    Covenant,
    Place,
    PlanSubject,
    TakenEntry,
)
from armarius.seats import Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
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

PLAYER, OTHERS = Viewer("ana", "player"), Viewer("ben", "player")
STORYGUIDE = Viewer("sg", "storyguide")

MARCUS = person("marcus", "Marcus", owner="ana", covenant_id="home")
#: Ben's, whom Ana reads.
JULIA = person("julia", "Julia", owner="ben", known=True)
#: Whom everyone knows, and whom no player does.
OTTO = person("otto", "Otto", known=True, abilities=scores(awareness=5, teaching=1))
VEILED = replace(OTTO, id="veiled", name="Tytalus", known=False, storyguide_id="sg")


def a_saga(folder: Path, *others: Character | Place) -> Path:
    folder.mkdir(exist_ok=True)
    return new_saga(folder, CRYPT, HALL, LIBRARY, HOME, *others)


def magi(folder: Path, art: Art) -> Path:
    """Marcus, who has Secondary Insight, and Julia, who can teach them that Art."""
    insight = TakenEntry(id="vf_secondary_insight")
    gifted: dict[str, Any] = {"type": "magus", "virtues_and_flaws": MAY_CAST}
    who = gifted | {"virtues_and_flaws": (*MAY_CAST, insight)}
    able = scores(awareness=5, teaching=1)
    arts = (ArtXp(art=art, xp=55),)
    teacher = replace(JULIA, **gifted, arts=arts, abilities=able)
    return a_saga(folder, replace(MARCUS, **who), teacher)


def admit(writer: SingleWriter) -> None:
    for player in ("ana", "ben"):
        writer.admit(player, "player")
    writer.admit("sg", "storyguide")


def done(writer: SingleWriter, asked: PlanSeason | Put | Delete) -> None:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result


def give(
    writer: SingleWriter,
    path: Path,
    who: str = "otto",
    actor: Actor = SG,
    **said: Any,
) -> None:
    asked: dict[str, Any] = {"activity": teaching()} | said
    done(writer, planning(path, actor, who=who, **asked))


def join(
    writer: SingleWriter,
    path: Path,
    who: str = "marcus",
    actor: Actor = ANA,
    **said: Any,
) -> None:
    asked: dict[str, Any] = {"activity": taught(), "teacher_id": "otto"} | said
    done(writer, planning(path, actor, who=who, **asked))


def change(writer: SingleWriter, path: Path, who: str, **said: Any) -> None:
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, who)
    read = RecordsRead({who: stored.version})
    record = replace(stored.record, **said)
    done(writer, Put(actor=SG, read=read, record=record, words="Changed."))


def request(path: Path, form: ActForm, viewer: Viewer = PLAYER) -> Any:
    with SagaReader.open(path) as saga:
        found = form.request(saga, viewer, CATALOG)
    assert found is not None
    return found


def planning_for(who: str = "marcus", **said: Any) -> PlanSeasonForm:
    return PlanSeasonForm(character_id=who, **said)


def table(asked: Asked, key: str) -> SectionView:
    return next(each for each in asked.tables if each.key == key)


def rows(asked: Asked, key: str) -> list[tuple[str, ...]]:
    return [each.cells for each in table(asked, key).entries]


def agreed(form: Any, **said: Any) -> Any:
    """The Command that the form's answers as they stand come to, but for `said`."""
    asked = form.asked(said)
    assert not asked.problem, asked.problem
    return form.command({each.key: each.now for each in asked.questions} | said)
