"""A parens and their apprentice, both In Creation, and how a test plans for them.
A file imports a fixture by its `_fixture` name, with every fixture it takes."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    new_saga,
    writer_on,
)
from lesson_kit import scores, taught

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    Command,
    FinishCreation,
    PlanSeasonBefore,
    Put,
    RecordsRead,
    Seat,
    SetSeasonsStartAge,
    SingleWriter,
    replay,
)
from armarius.port import Entry, StepView, character_worksheet
from armarius.port.forms import ActForm, Answer
from armarius.records import (
    ARTS,
    AbilityXp,
    Activity,
    ArtXp,
    Aura,
    Character,
    Place,
    PlanSubject,
    SeasonPlan,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    SeasonBefore,
)
from armarius.seats import Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA, SG = Seat("ana"), Seat("sg")
ANA_SEES, BEA = Viewer("ana", "player"), Viewer("sg", "storyguide")
THEORY = PlanSubject(ability_id="ab_magic_theory")
SPRING, SUMMER = SeasonYear("Spring", 1215), SeasonYear("Summer", 1215)
AUTUMN = SeasonYear("Autumn", 1215)
YEAR_AFTER = SeasonYear("Spring", 1216)
#: Two experience short of a score of 2 in Teaching, which one lesson gives him.
#: His Parma Magica keeps The Gift of each from the other (DE p. 146).
SEVERINUS = Character(
    id="severinus",
    name="Severinus",
    house="house_bonisagus",
    storyguide_id="sg",
    type="magus",
    play_state="In Creation",
    virtues_and_flaws=MAY_CAST,
    year_of_birth=1155,
    apprenticed_at=10,
    seasons_start_age=60,
    abilities=(
        *scores(magic_theory=5, parma_magica=1),
        AbilityXp(id="ab_teaching", xp=13),
    ),
)
PETRA = Character(
    id="petra",
    name="Petra",
    owner="ana",
    storyguide_id="sg",
    type="magus",
    play_state="In Creation",
    virtues_and_flaws=MAY_CAST,
    year_of_birth=1205,
    apprenticed_at=10,
    seasons_start_age=10,
    parens_id="severinus",
    abilities=scores(),
)
#: The players know of both, and of the aura of the first alone.
PLACES = tuple(
    Place(
        id=each.casefold(),
        name=each,
        known=True,
        auras=(Aura(realm="magic", rating=5, known=known),),
    )
    for each, known in (("Durenmar", True), ("Grove", False))
)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, SEVERINUS, PETRA, *PLACES)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("sg", "storyguide")
        yield single


def held_by(path: Path, who: str) -> tuple[Character, list[SeasonPlan], RecordsRead]:
    with SagaReader.open(path) as saga:
        held = saga.get(Character, who)
        plans = list(saga.season_plans(character_id=who))
    read = {who: held.version} | {each.record.id: each.version for each in plans}
    return held.record, [each.record for each in plans], RecordsRead(read)


def plan_before(
    path: Path,
    doing: Activity | None,
    season: SeasonYear = SPRING,
    *,
    who: str = "petra",
    actor: Actor = SG,
    **said: Any,
) -> PlanSeasonBefore:
    return PlanSeasonBefore(
        actor=actor,
        read=held_by(path, who)[2],
        character_id=who,
        season=season,
        activity=doing,
        **said,
    )


def do(writer: SingleWriter, command: Command) -> Applied:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result
    return result


def finish(writer: SingleWriter, path: Path, who: str) -> None:
    read = held_by(path, who)[2]
    do(writer, FinishCreation(actor=SG, read=read, character_id=who))


def spent_by(path: Path, who: str) -> dict[SeasonYear, SeasonBefore]:
    with SagaReader.open(path) as saga, saga.snapshot():
        character = saga.get(Character, who).record
        context = RuleContext(
            saga=INFO, character=character, aura=NO_AURA, catalog=CATALOG
        )
        return {each.season: each for each in replay(saga, context)}


def gains_of(path: Path, who: str, *seasons: SeasonYear) -> list[int]:
    spent = spent_by(path, who)
    return [sum(gain.xp for gain in spent[each].gains) for each in seasons]


def give_lessons(writer: SingleWriter, path: Path) -> None:
    for season in (SPRING, SUMMER):
        do(writer, plan_before(path, taught(THEORY), season, teacher_id="severinus"))


def asked_of(path: Path, form: ActForm, viewer: Viewer) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def agree(
    writer: SingleWriter, path: Path, form: ActForm, viewer: Viewer, **given: Answer
) -> Any:
    """Agree to just what is asked, as the window does, and give what it said."""
    request = asked_of(path, form, viewer)
    asked = request.asked(given)
    assert not asked.problem, asked.problem
    answers = {each.key: each.now for each in asked.questions} | given
    do(writer, request.command(answers))
    return asked


def step_of(path: Path, who: str, viewer: Viewer, stage: str) -> StepView:
    with SagaReader.open(path) as saga:
        sheet = character_worksheet(saga, viewer, who, CATALOG)
    assert sheet
    return next(each for each in sheet.steps if each.key == stage)


def row_of(step: StepView, season: SeasonYear) -> Entry:
    assert step.seasons and step.seasons.listed
    return next(e for e in step.seasons.listed.entries if e.key == str(season))


def put(writer: SingleWriter, path: Path, who: str, **changed: Any) -> None:
    held, _, read = held_by(path, who)
    record = replace(held, **changed)
    do(writer, Put(actor=SG, read=read, record=record, words="Changed."))


OPENING = Activity(name="opening_the_arts")
CREO = PlanSubject(art="creo")
WINTER = SeasonYear("Winter", 1215)
PALM, PILUM, ARC, FLAMES, JUPITER, EYES = (
    TakenEntry(id=f"spell_{name}")
    for name in (
        "palm_of_flame",
        "pilum_of_fire",
        "arc_of_fiery_ribbons",
        "ball_of_abysmal_flame",
        "jupiters_resounding_blow",
        "eyes_of_the_cat",
    )
)


def learning(*which: TakenEntry) -> Activity:
    return Activity(name="learning_spells_from_teacher", spells=which)


def arts_of(**xp: int) -> tuple[ArtXp, ...]:
    return tuple(ArtXp(art=art, xp=xp[art]) for art in ARTS if art in xp)


@pytest.fixture(name="magi")
def magi_fixture(writer: SingleWriter, path: Path) -> None:
    """His Lab Total in Creo Ignem is 15 + 10 + Magic Theory 5. Hers is
    17 + 10 - 2, as she is a child."""
    put(writer, path, "severinus", arts=arts_of(creo=120, ignem=55))
    put(writer, path, "petra", arts=arts_of(creo=153, ignem=55))


def also_with(entry: str) -> tuple[TakenEntry, ...]:
    return (*MAY_CAST, TakenEntry(id=entry))


def start_at(
    writer: SingleWriter, path: Path, age: int | None, who: str = "severinus"
) -> None:
    command = SetSeasonsStartAge(
        actor=SG,
        read=held_by(path, who)[2],
        character_id=who,
        start_age=age,
        replaces=True,
    )
    do(writer, command)


def put_in_play(writer: SingleWriter, path: Path) -> None:
    """Finished, with no season of his recorded."""
    start_at(writer, path, None)
    finish(writer, path, "severinus")
