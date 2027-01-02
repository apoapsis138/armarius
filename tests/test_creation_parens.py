"""An apprentice and their parens, both In Creation, planned season by season.

Books cited:
- Planning so: Ars Magica Fifth Edition: Definitive Edition, p. 55
- A season a year from the master: the same, p. 270
- Teaching, and what it exposes the teacher to: the same, p. 378
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    assert_refused_unchanged,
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
from armarius.port.plan_before import PlanBeforeForm, SeasonBySeasonForm
from armarius.records import AbilityXp, Activity, Character, PlanSubject, SeasonPlan
from armarius.rules import NO_AURA, RuleContext, SeasonBefore
from armarius.seats import Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA, SG = Seat("ana"), Seat("sg")
ANA_SEES, BEA = Viewer("ana", "player"), Viewer("sg", "storyguide")
THEORY = PlanSubject(ability_id="ab_magic_theory")
SPRING, SUMMER = SeasonYear("Spring", 1215), SeasonYear("Summer", 1215)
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


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, SEVERINUS, PETRA)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("sg", "storyguide")
        yield single


def _read(path: Path, who: str) -> tuple[Character, list[SeasonPlan], RecordsRead]:
    with SagaReader.open(path) as saga:
        held = saga.get(Character, who)
        plans = list(saga.season_plans(character_id=who))
    read = {who: held.version} | {each.record.id: each.version for each in plans}
    return held.record, [each.record for each in plans], RecordsRead(read)


def _before(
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
        read=_read(path, who)[2],
        character_id=who,
        season=season,
        activity=doing,
        **said,
    )


def _do(writer: SingleWriter, command: Command) -> Applied:
    result = writer.submit(command).result(10)
    assert isinstance(result, Applied), result
    return result


def _finish(writer: SingleWriter, path: Path, who: str) -> None:
    read = _read(path, who)[2]
    _do(writer, FinishCreation(actor=SG, read=read, character_id=who))


def _spent(path: Path, who: str) -> dict[SeasonYear, SeasonBefore]:
    with SagaReader.open(path) as saga, saga.snapshot():
        character = saga.get(Character, who).record
        context = RuleContext(
            saga=INFO, character=character, aura=NO_AURA, catalog=CATALOG
        )
        return {each.season: each for each in replay(saga, context)}


def _gains(path: Path, who: str, *seasons: SeasonYear) -> list[int]:
    spent = _spent(path, who)
    return [sum(gain.xp for gain in spent[each].gains) for each in seasons]


def _lessons(writer: SingleWriter, path: Path) -> None:
    for season in (SPRING, SUMMER):
        _do(writer, _before(path, taught(THEORY), season, teacher_id="severinus"))


def test_a_lesson_fills_in_both_their_seasons_and_each_uses_the_scores_of_its_own(
    writer: SingleWriter, path: Path
) -> None:
    """Communication 0 + Teaching + 3, and 6 for one student (DE p. 378). The first
    lesson raises his Teaching from 1 to 2, which the second has."""
    _lessons(writer, path)
    assert _gains(path, "petra", SPRING, SUMMER) == [1 + 3 + 6, 2 + 3 + 6]
    his = _spent(path, "severinus")
    assert [
        (his[each].activity.name, [gain.xp for gain in his[each].gains])  # type: ignore[union-attr]
        for each in (SPRING, SUMMER)
    ] == [("teaching", [2])] * 2
    # Hers are the only ones saved until one of them is finished.
    assert not _read(path, "severinus")[1]


@pytest.mark.parametrize("first", ["petra", "severinus"])
def test_either_may_be_finished_first(
    writer: SingleWriter, path: Path, first: str
) -> None:
    """A finished parens teaches with the scores his lived seasons say he had then,
    and a finished apprentice's lessons still fill in his."""
    _lessons(writer, path)
    _finish(writer, path, first)
    assert _gains(path, "petra", SPRING, SUMMER) == [10, 11]
    _finish(writer, path, "severinus" if first == "petra" else "petra")
    for who, gave in (("petra", [10, 11]), ("severinus", [2, 2])):
        _, plans, _ = _read(path, who)
        lived = [each for each in plans if each.year == 1215][:2]
        assert [sum(gain.xp for gain in each.gains) for each in lived] == gave


def test_nobody_is_planned_twice_in_one_season(
    writer: SingleWriter, path: Path
) -> None:
    theory = Activity(name="exposure", subjects=(THEORY,))
    _do(writer, _before(path, theory, who="severinus"))
    lesson = _before(path, taught(THEORY), teacher_id="severinus")
    assert_refused_unchanged(writer, path, lesson, match="Severinus already has a plan")
    _do(writer, replace(lesson, season=SUMMER))
    clash = _before(path, theory, SUMMER, who="severinus")
    assert_refused_unchanged(writer, path, clash, match="teaches an apprentice")


def test_a_hidden_parens_is_planned_by_their_storyguide_alone(
    writer: SingleWriter, path: Path
) -> None:
    """What he could teach would tell his scores to a player who tried each
    subject."""
    tried = _before(path, taught(THEORY), actor=ANA, teacher_id="severinus")
    nobody = replace(tried, teacher_id="nobody")
    told = {
        str(assert_refused_unchanged(writer, path, each, match="lesson"))
        for each in (tried, nobody)
    }
    assert len(told) == 1


def _asked(path: Path, form: ActForm, viewer: Viewer) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _agree(
    writer: SingleWriter, path: Path, form: ActForm, viewer: Viewer, **given: Answer
) -> Any:
    """Agree to just what is asked, as the window does, and give what it said."""
    request = _asked(path, form, viewer)
    asked = request.asked(given)
    assert not asked.problem, asked.problem
    answers = {each.key: each.now for each in asked.questions} | given
    _do(writer, request.command(answers))
    return asked


def _step(path: Path, who: str, viewer: Viewer, stage: str) -> StepView:
    with SagaReader.open(path) as saga:
        sheet = character_worksheet(saga, viewer, who, CATALOG)
    assert sheet
    return next(each for each in sheet.steps if each.key == stage)


def _row(step: StepView, season: SeasonYear) -> Entry:
    assert step.seasons and step.seasons.listed
    return next(e for e in step.seasons.listed.entries if e.key == str(season))


def test_a_lesson_is_planned_with_the_parens_and_shown_on_both_worksheets(
    writer: SingleWriter, path: Path
) -> None:
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    asked = _agree(
        writer,
        path,
        form,
        BEA,
        **{
            "activity": "taught",
            "teacher": "severinus",
            "about:severinus": "ab_magic_theory",
        },
    )
    assert "Expected gain: 10 experience." in asked.says
    hers = _step(path, "petra", BEA, "stage_apprenticeship")
    assert hers.seasons
    line = "Apprentice to Severinus of House Bonisagus from Spring 1215."
    assert hers.seasons.span == line
    assert _row(hers, SPRING).cells[2:] == ("Taught: Severinus", "Magic Theory", "10")
    his = _step(path, "severinus", BEA, "stage_after_apprenticeship")
    row = _row(his, SPRING)
    assert row.cells[2:] == ("Teaching", "Magic Theory", "2")
    assert not row.acts
    planned = PlanBeforeForm(character_id="severinus", season=SPRING)
    assert _asked(path, planned, BEA) is None


def test_a_hidden_parens_is_told_by_name_house_lesson_and_total_alone(
    writer: SingleWriter, path: Path
) -> None:
    _lessons(writer, path)
    step = _step(path, "petra", ANA_SEES, "stage_apprenticeship")
    row = _row(step, SPRING)
    line = "Taught: Severinus of House Bonisagus"
    assert row.cells[2:] == (line, "Magic Theory", "10")
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    asked = _agree(writer, path, form, ANA_SEES)
    assert asked.intro == "Severinus of House Bonisagus teaches Magic Theory."
    assert asked.says == "Expected gain: 10 experience."
    assert [each.key for each in asked.questions] == ["activity"]
    assert not (asked.facts or asked.tables)
    other = _asked(path, PlanBeforeForm(character_id="petra", season=SUMMER), ANA_SEES)
    for shown in (asked, step, other.asked({"activity": "taught"})):
        assert "severinus" not in repr(shown) and "Source Quality" not in repr(shown)
    # Kept as it was, and hers to drop.
    assert _gains(path, "petra", SPRING) == [10]
    _do(writer, _before(path, None, actor=ANA))
    assert _row(_step(path, "petra", ANA_SEES, "stage_apprenticeship"), SPRING).cells[
        2:
    ] == ("Exposure (default)", "Magic Theory", "2")


def test_why_a_hidden_parens_cant_teach_it_is_told_to_no_player(
    writer: SingleWriter, path: Path
) -> None:
    """Petra comes to know as much as he does, which says his score."""
    _lessons(writer, path)
    held, _, read = _read(path, "severinus")
    low = replace(held, abilities=scores(magic_theory=1, parma_magica=1))
    _do(writer, Put(actor=SG, read=read, record=low, words="He knew less."))
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    theirs = _step(path, "petra", BEA, "stage_apprenticeship")
    assert "score of 2" in repr(_row(theirs, SPRING))
    hers = _step(path, "petra", ANA_SEES, "stage_apprenticeship")
    told = repr((hers, _asked(path, form, ANA_SEES).asked({})))
    assert "The lesson can't be given as planned." in told
    assert "score of" not in told and "severinus" not in told


def test_a_parens_is_asked_what_age_his_seasons_start_at(
    writer: SingleWriter, path: Path
) -> None:
    after = "stage_after_apprenticeship"
    off = SeasonBySeasonForm(character_id="severinus", start_age=None)
    _agree(writer, path, off, BEA)
    step = _step(path, "severinus", BEA, after)
    assert step.seasons and not step.seasons.is_on
    form = step.seasons.switch.form
    request = _asked(path, form, BEA)
    (age,) = request.asked({}).questions
    assert (request.title, request.confirm) == ("Season by season", "Start")
    assert (age.label, age.now) == ("Severinus's seasons start at age", 60)
    assert age.note == "The year Petra's apprenticeship began: 1215."
    assert "reached" in request.asked({"start_age": 90}).problem
    _agree(writer, path, form, BEA, start_age=61)
    assert _read(path, "severinus")[0].seasons_start_age == 61
    # The years before are still paid for by points.
    step = _step(path, "severinus", BEA, after)
    assert step.seasons and step.seasons.is_on and step.years and step.seasons.listed


def test_a_parens_seasons_start_at_any_age_after_his_apprenticeship(
    writer: SingleWriter, path: Path
) -> None:
    def start(age: int, who: str = "severinus") -> SetSeasonsStartAge:
        return SetSeasonsStartAge(
            actor=SG,
            read=_read(path, who)[2],
            character_id=who,
            start_age=age,
            replaces=True,
        )

    _do(writer, start(61))
    assert _read(path, "severinus")[0].seasons_start_age == 61
    assert_refused_unchanged(writer, path, start(24), match="begins at that age")
    assert_refused_unchanged(writer, path, start(12, "petra"), match="begins at")
