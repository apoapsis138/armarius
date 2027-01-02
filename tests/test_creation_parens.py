"""An apprentice and their parens, both In Creation, planned season by season.

Books cited:
- Planning so: Ars Magica Fifth Edition: Definitive Edition, p. 55
- A season a year from the master: the same, p. 270
- Teaching, and what it exposes the teacher to: the same, p. 378
- Opening the Arts, and what an apprentice does before and after: the same, pp. 270-272
- Learning spells from a teacher: the same, p. 251
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    writer_on,
)
from lesson_kit import scores, taught

from armarius.calendarium import SeasonYear, first_morning
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    Command,
    Delete,
    Desk,
    FinishCreation,
    LowerTeacherScores,
    PlanSeasonBefore,
    Put,
    RecordsRead,
    Seat,
    SetSeasonsStartAge,
    SingleWriter,
    SwitchRule,
    replay,
)
from armarius.port import Entry, StepView, character_worksheet
from armarius.port.forms import ActForm, Answer, Ticked
from armarius.port.plan_before import PlanBeforeForm, SeasonBySeasonForm
from armarius.port.seasons_page import seasons_view
from armarius.port.subject import subject
from armarius.port.teacher_scores import lowered_by
from armarius.records import (
    ARTS,
    SEASONS,
    AbilityXp,
    Activity,
    ArtXp,
    Aura,
    Character,
    Chosen,
    CreationSpend,
    Grant,
    Place,
    PlanGain,
    PlanSubject,
    ScoresThen,
    ScoreThen,
    Season,
    SeasonPlan,
    TakenEntry,
    TypedLabTotal,
    TypedTeacher,
)
from armarius.remote.protocol import LowerTeacherScoresMsg
from armarius.rules import (
    NO_AURA,
    RuleContext,
    SeasonBefore,
    as_lowered,
    experience_left,
    seasons_before,
    subject_score,
    without_gains,
)
from armarius.seats import Viewer
from armarius.store import SagaReader
from armarius.store.transfer import export_saga, import_saga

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
    for done in (his[SPRING], his[SUMMER]):
        assert done.activity and done.activity.name == "teaching"
        assert [gain.xp for gain in done.gains] == [2]
    # Hers are the only ones saved until one of them is finished.
    assert not _read(path, "severinus")[1]
    _do(writer, _before(path, None, SPRING))
    assert _gains(path, "petra", SUMMER) == [10]
    teaching = Activity(
        name="exposure", subjects=(PlanSubject(ability_id="ab_teaching"),)
    )
    _do(writer, _before(path, teaching, who="severinus"))
    assert _gains(path, "petra", SUMMER) == [11]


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
    for age in (-1, 24):
        refused = start(age)
        assert_refused_unchanged(writer, path, refused, match="begins at that age")
    form = SeasonBySeasonForm(character_id="severinus", start_age=61, asks_age=True)
    assert "begins at" in _asked(path, form, BEA).asked({"start_age": -1}).problem
    assert_refused_unchanged(writer, path, start(12, "petra"), match="begins at")


def _put(writer: SingleWriter, path: Path, who: str, **changed: Any) -> None:
    held, _, read = _read(path, who)
    record = replace(held, **changed)
    _do(writer, Put(actor=SG, read=read, record=record, words="Changed."))


def test_a_parens_whose_seasons_are_lived_still_teaches_when_moved_back(
    writer: SingleWriter, path: Path
) -> None:
    _lessons(writer, path)
    _finish(writer, path, "severinus")
    _put(writer, path, "severinus", play_state="In Creation")
    assert _gains(path, "petra", SPRING, SUMMER) == [10, 11]
    _do(writer, _before(path, taught(THEORY), AUTUMN, teacher_id="severinus"))


def test_what_was_given_for_free_is_never_taken_off_a_lived_season() -> None:
    given = (Grant(reason="Ours", book="House Rules", page=9),)
    free = AbilityXp(id="ab_magic_theory", xp=5, granted_xp=5, grants=given)
    who = replace(SEVERINUS, abilities=(free,))
    assert without_gains(who, (PlanGain(subject=THEORY, xp=2),)) == who


def test_his_own_plan_outlasts_a_lesson_his_player_couldnt_know_of(
    writer: SingleWriter, path: Path
) -> None:
    """Bob plans a season that a private apprentice's lesson takes already."""
    writer.admit("bob", "player")
    _put(writer, path, "severinus", owner="bob")
    _put(writer, path, "petra", owner="")
    _do(writer, _before(path, taught(THEORY), teacher_id="severinus"))
    theory = Activity(name="exposure", subjects=(THEORY,))
    _do(writer, _before(path, theory, who="severinus", actor=Seat("bob")))
    _put(writer, path, "petra", owner="ana", known=True)
    assert _spent(path, "petra")[SPRING].problem == (
        "Severinus already has a plan for Spring 1215."
    )
    (own,) = _read(path, "severinus")[1]
    _finish(writer, path, "severinus")
    assert own.id in {each.id for each in _read(path, "severinus")[1]}


def test_he_teaches_one_private_apprentice_a_season(
    tmp_path: Path,
) -> None:
    quinta = replace(PETRA, id="quinta", name="Quinta", owner="")
    path = new_saga(tmp_path, replace(SEVERINUS, owner="bob"), PETRA, quinta)
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        lesson = _before(path, taught(THEORY), who="quinta", teacher_id="severinus")
        _do(writer, lesson)
        second = _before(path, taught(THEORY), teacher_id="severinus")
        assert_refused_unchanged(writer, path, second, match="already has a plan")


@pytest.mark.parametrize("first", ["petra", "severinus"])
def test_a_lesson_she_learnt_nothing_from_took_his_season_all_the_same(
    writer: SingleWriter, path: Path, first: str
) -> None:
    _lessons(writer, path)
    _put(writer, path, "petra", abilities=scores(magic_theory=5))
    _finish(writer, path, first)
    _finish(writer, path, "severinus" if first == "petra" else "petra")
    assert _gains(path, "petra", SPRING, SUMMER) == [0, 0]
    his = _spent(path, "severinus")
    assert [his[each].gains[0].subject.ability_id for each in (SPRING, SUMMER)] == [
        "ab_teaching"
    ] * 2


def test_a_lesson_before_her_seasons_begin_takes_none_of_his(
    writer: SingleWriter, path: Path
) -> None:
    _lessons(writer, path)
    _put(writer, path, "petra", year_of_birth=1206)
    assert _spent(path, "severinus")[SPRING].plan is None


def test_a_player_who_cant_plan_for_a_parens_they_read_keeps_or_drops_the_lesson(
    writer: SingleWriter, path: Path
) -> None:
    _lessons(writer, path)
    _put(writer, path, "severinus", known=True)
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    asked = _agree(writer, path, form, ANA_SEES)
    assert asked.intro == "Severinus of House Bonisagus teaches Magic Theory."
    new = PlanBeforeForm(character_id="petra", season=AUTUMN)
    offered = _asked(path, new, ANA_SEES).asked({"activity": "taught"})
    assert "severinus" not in repr(offered)
    tried = _before(path, taught(THEORY), AUTUMN, actor=ANA, teacher_id="severinus")
    assert_refused_unchanged(writer, path, tried, match="Only whoever plans")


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


def _spells(*which: TakenEntry) -> Activity:
    return Activity(name="learning_spells_from_teacher", spells=which)


def _arts(**xp: int) -> tuple[ArtXp, ...]:
    return tuple(ArtXp(art=art, xp=xp[art]) for art in ARTS if art in xp)


@pytest.fixture(name="magi")
def magi_fixture(writer: SingleWriter, path: Path) -> None:
    """His Lab Total in Creo Ignem is 15 + 10 + Magic Theory 5. Hers is
    17 + 10 - 2, as she is a child."""
    _put(writer, path, "severinus", arts=_arts(creo=120, ignem=55))
    _put(writer, path, "petra", arts=_arts(creo=153, ignem=55))


@pytest.mark.usefixtures("magi")
def test_what_a_hidden_parens_opens_or_teaches_tells_none_of_his_scores(
    writer: SingleWriter, path: Path
) -> None:
    _do(writer, _before(path, OPENING, teacher_id="severinus"))
    spells = _spells(PALM, PILUM)
    _do(writer, _before(path, spells, SUMMER, teacher_id="severinus"))

    def told() -> str:
        step = _step(path, "petra", ANA_SEES, "stage_apprenticeship")
        forms = [
            _asked(path, PlanBeforeForm(character_id="petra", season=each), ANA_SEES)
            for each in (SPRING, SUMMER)
        ]
        return repr((step, [form.asked({}) for form in forms]))

    assert _row(_step(path, "petra", ANA_SEES, "stage_apprenticeship"), SUMMER).cells[
        3:
    ] == ("Palm of Flame (5), Pilum of Fire (20)", "25 levels")
    shown = told()
    assert "severinus" not in shown
    for each in ("highest Lab", "Total of", "below 5", "Deficient", "30"):
        assert each not in shown, each
    _put(writer, path, "severinus", arts=_arts(creo=6, ignem=6))
    assert "Lab Total" in _spent(path, "petra")[SUMMER].problem
    assert "The lesson can't be given as planned." in told()
    assert "Total of" not in told() and "severinus" not in told()
    # Kept or dropped, but never for other spells, which would try him for his own.
    for doing in (_spells(PALM), OPENING):
        tried = _before(path, doing, SUMMER, actor=ANA)
        assert_refused_unchanged(writer, path, tried)
    _do(writer, _before(path, None, SUMMER, actor=ANA))


@pytest.mark.usefixtures("magi")
def test_a_lesson_that_couldnt_be_given_teaches_nothing_once_lived(
    writer: SingleWriter, path: Path
) -> None:
    _do(writer, _before(path, OPENING, teacher_id="severinus"))
    _do(writer, _before(path, _spells(ARC), SUMMER, teacher_id="severinus"))
    _put(writer, path, "severinus", arts=())
    _finish(writer, path, "petra")
    assert not _read(path, "petra")[0].spells
    _put(writer, path, "petra", play_state="In Creation")
    row = _row(_step(path, "petra", BEA, "stage_apprenticeship"), SUMMER)
    assert row.cells[-1] == "-" and "Gives" not in repr(row.details)
    assert not _spent(path, "petra")[SUMMER].is_from_master


@pytest.mark.usefixtures("magi")
def test_no_art_or_spell_is_learnt_before_the_season_that_opens_their_arts(
    writer: SingleWriter, path: Path
) -> None:
    _put(writer, path, "petra", arts=())
    _do(writer, _before(path, taught(CREO), teacher_id="severinus"))
    _do(writer, _before(path, _spells(PALM), SUMMER, teacher_id="severinus"))
    spent = _spent(path, "petra")
    for each in (SPRING, SUMMER):
        assert spent[each].problem == "Their Arts aren't open yet."
    _do(writer, _before(path, None, SUMMER))
    _do(writer, _before(path, OPENING, SUMMER, teacher_id="severinus"))
    _do(writer, _before(path, taught(CREO), AUTUMN, teacher_id="severinus"))
    spent = _spent(path, "petra")
    assert spent[SPRING].problem and not spent[SUMMER].problem
    assert _gains(path, "petra", SPRING, SUMMER, AUTUMN) == [0, 0, 10 + 1]
    his = _spent(path, "severinus")[SUMMER]
    assert his.activity and his.activity.name == "opening_the_arts"
    assert [(each.subject.ability_id, each.xp) for each in his.gains] == [
        ("ab_teaching", 2)
    ]
    again = _before(path, OPENING, WINTER, teacher_id="severinus")
    assert_refused_unchanged(writer, path, again, match="open already")
    twice = _before(path, _spells(PALM), WINTER, teacher_id="severinus", times=2)
    assert_refused_unchanged(writer, path, twice, match="one season at a time")


@pytest.mark.usefixtures("magi")
@pytest.mark.parametrize("first", ["petra", "severinus"])
def test_spells_are_hers_once_taught_and_within_every_lab_total(
    writer: SingleWriter, path: Path, first: str
) -> None:
    """Each within hers of 25, and together within his of 30 (DE p. 251)."""
    _do(writer, _before(path, OPENING, teacher_id="severinus"))
    learn = _before(path, _spells(PALM, ARC), SUMMER, teacher_id="severinus")
    over = replace(learn, activity=_spells(PALM, PILUM, ARC))
    assert_refused_unchanged(writer, path, over, match="50 levels of CrIg")
    # Creo Auram 10 is within his 20 and her 15, as Creo Ignem 25 is within both.
    for which, why in (
        ((ARC, JUPITER), "35 levels are more than their teacher's highest Lab Total"),
        ((FLAMES,), "level 35, and their own Lab Total for it is 25"),
    ):
        refused = replace(learn, activity=_spells(*which))
        assert_refused_unchanged(writer, path, refused, match=why)
    _do(writer, learn)
    again = _before(path, _spells(PALM), AUTUMN, teacher_id="severinus")
    assert_refused_unchanged(writer, path, again, match="know Palm of Flame already")
    _finish(writer, path, first)
    _finish(writer, path, "severinus" if first == "petra" else "petra")
    with SagaReader.open(path) as saga:
        page = str(seasons_view(saga, BEA, CATALOG, year=1215).seasons)
    for told in (
        "Opening the Arts: Severinus",
        "Teaching: All fifteen Arts",
        "Learning spells: Severinus",
    ):
        assert told in page
    assert _read(path, "petra")[0].spells == (PALM, ARC)
    assert not _read(path, "severinus")[0].spells
    _put(writer, path, "petra", play_state="In Creation")
    assert not _spent(path, "petra")[SUMMER].problem


@pytest.mark.usefixtures("magi")
def test_a_master_who_isnt_in_the_saga_is_typed(
    writer: SingleWriter, path: Path
) -> None:
    opened = TypedTeacher(name="Hugh", below_five=("perdo", "herbam"))
    _do(writer, _before(path, OPENING, typed_teacher=opened))
    assert not _spent(path, "petra")[SPRING].problem

    def hugh(total: int) -> PlanSeasonBefore:
        most = TypedLabTotal(technique="creo", form="ignem", total=total)
        who = TypedTeacher(name="Hugh", lab_totals=(most,))
        return _before(path, _spells(PALM, PILUM), SUMMER, typed_teacher=who)

    assert_refused_unchanged(writer, path, hugh(24), match="Lab Total of 24")
    _do(writer, hugh(25))
    assert not _spent(path, "petra")[SUMMER].problem


def test_raw_vis_teaches_by_a_typed_die_and_only_an_aura_her_player_knows_of(
    writer: SingleWriter, path: Path
) -> None:
    """The stress die and the aura (DE p. 378), and nothing is assumed of the die."""
    ignem = Activity(name="vis_study", subjects=(PlanSubject(art="ignem"),))
    _do(writer, _before(path, ignem, stress_die=7))
    assert _spent(path, "petra")[SPRING].problem == "Their Arts aren't open yet."
    _do(writer, _before(path, OPENING, teacher_id="severinus"))

    form = PlanBeforeForm(character_id="petra", season=SUMMER)
    studies = {"activity": "vis_study", "vis_art": "ignem", "vis_place": "durenmar"}
    asked = _agree(writer, path, form, ANA_SEES, **studies)
    takes = "Takes 1 pawn of Ignem vis. Nothing is taken from stock."
    unrolled = "Nothing is gained until the stress die is typed."
    assert asked.says.splitlines() == [takes, f"\u2718 {unrolled}"]
    assert _spent(path, "petra")[SUMMER].problem == unrolled
    asked = _agree(writer, path, form, ANA_SEES, stress_die="7")
    assert asked.says.splitlines()[1:] == [
        "Source Quality 12: stress die 7 + Magic aura 5.",
        "Expected gain: 12 experience.",
    ]
    assert _gains(path, "petra", SUMMER) == [12]
    asked = _agree(writer, path, form, ANA_SEES, stress_die="0", botched=True)
    assert asked.questions[-1].note == "1 botch die: a botch teaches nothing."
    assert asked.says.endswith("Expected gain: nothing, as the study botched.")
    assert _gains(path, "petra", SUMMER) == [0]
    for odd in ("1", "x", "-2", "641", "0000000001"):
        assert _asked(path, form, ANA_SEES).asked({"stress_die": odd}).problem

    for viewer in (ANA_SEES, BEA):
        hidden = _agree(writer, path, form, viewer, vis_place="grove", stress_die="7")
        assert "Source Quality 7: stress die 7." in hidden.says
        assert "aura 5" not in repr(hidden).replace("Durenmar (Magic aura 5)", "")
    assert not _read(path, "petra")[0].raw_vis


def test_help_in_the_laboratory_is_exposure_alone_and_only_an_apprentices(
    writer: SingleWriter, path: Path
) -> None:
    helps = Activity(name="lab_help", subjects=(THEORY,))
    _do(writer, _before(path, helps))
    assert _gains(path, "petra", SPRING) == [2]
    his = _before(path, helps, who="severinus")
    assert_refused_unchanged(writer, path, his, match="apprentice")


@pytest.mark.usefixtures("magi")
def test_opening_and_spells_are_planned_with_what_they_come_to(
    writer: SingleWriter, path: Path
) -> None:
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    opens = {"activity": "opening_the_arts", "teacher": "severinus"}
    asked = _agree(writer, path, form, BEA, **opens)
    assert asked.says == "Petra gets 0 in all fifteen Arts. Nothing else is learned."
    assert asked.advice.startswith("Severinus is below 5 in Intellego, Muto,")
    assert asked.advice.endswith("Petra will be Deficient in all of them.")
    typed = {"teacher": "(typed)", "teacher_name": "Hugh"}
    low = (Ticked(value="herbam"), Ticked(value="perdo"))
    by_hugh = _asked(path, form, BEA).asked({**opens, **typed, "below_five": low})
    assert "Hugh is below 5 in Perdo and Herbam" in by_hugh.says and not by_hugh.advice

    form = replace(form, season=SUMMER)
    picks = {
        "activity": "learning_spells_from_teacher",
        "teacher": "severinus",
        "entries": (Ticked(value=PALM.id), Ticked(value=PILUM.id)),
    }
    hugh = _asked(path, form, BEA).asked({**picks, **typed})
    assert hugh.questions[-1].label == "Their Lab Total for Creo Ignem"
    asked = _agree(writer, path, form, BEA, **picks)
    assert asked.says.splitlines() == [
        "25 of 30 levels (Severinus's highest Lab Total among these).",
        "CrIg: 25 of 30 from Severinus; each spell within Petra's Lab Total of 25.",
    ]
    hers = _step(path, "petra", BEA, "stage_apprenticeship")
    told = _row(hers, SPRING).cells[2:]
    assert told == ("Opening the Arts: Severinus", "All fifteen Arts", "0")
    his = _step(path, "severinus", BEA, "stage_after_apprenticeship")
    assert _row(his, SPRING).cells[2:] == ("Teaching", "All fifteen Arts", "2")


def _with(entry: str) -> tuple[TakenEntry, ...]:
    return (*MAY_CAST, TakenEntry(id=entry))


@pytest.mark.usefixtures("magi")
def test_a_weak_parens_takes_from_what_each_year_teaches_his_lessons_first(
    writer: SingleWriter, path: Path
) -> None:
    """60 experience and 30 levels over fifteen years (DE p. 152), of which she has
    had five. A skilled one's are to spend instead (DE p. 108)."""
    _do(writer, _before(path, OPENING, AUTUMN, teacher_id="severinus"))
    _do(writer, _before(path, taught(THEORY), SUMMER, teacher_id="severinus"))
    usual = {
        at: sum(gain.xp for gain in each.gains)
        for at, each in _spent(path, "petra").items()
    }
    _put(writer, path, "petra", virtues_and_flaws=_with("vf_weak_parens"))
    fewer = {
        at: usual[at] - sum(gain.xp for gain in each.gains)
        for at, each in _spent(path, "petra").items()
    }
    assert (fewer[SPRING], fewer[SUMMER]) == (0, 4)
    assert sum(fewer.values()) == 5 * 4 and min(fewer.values()) == 0

    form = PlanBeforeForm(character_id="petra", season=SUMMER)
    told = [_asked(path, form, each).asked({}).says for each in (ANA_SEES, BEA)]
    less = "Weak Parens: 4 less experience."
    assert told[0] == f"Expected gain: {usual[SUMMER] - 4} experience."
    assert told[1].endswith(less)
    for viewer, is_told in ((ANA_SEES, False), (BEA, True)):
        row = _row(_step(path, "petra", viewer, "stage_apprenticeship"), SUMMER)
        assert (less in repr(row)) == is_told

    learn = _before(path, _spells(PALM, ARC), WINTER, teacher_id="severinus")
    assert_refused_unchanged(writer, path, learn, match="30, less 2 for Weak Parens")
    later = _before(path, _spells(ARC, PALM), YEAR_AFTER, teacher_id="severinus")
    assert_refused_unchanged(writer, path, later, match="30, less 4 for Weak Parens")
    _do(writer, replace(learn, activity=_spells(ARC)))
    _finish(writer, path, "petra")

    for entry, points, levels in (
        ("vf_weak_parens", 0, 0),
        ("vf_skilled_parens", 20, 10),
    ):
        who = replace(PETRA, virtues_and_flaws=_with(entry))
        context = RuleContext(saga=INFO, character=who, aura=NO_AURA, catalog=CATALOG)
        for stage, left in (
            ("stage_apprenticeship", points),
            ("stage_starting_spells", levels),
        ):
            budget = context.budget(stage)
            assert budget and experience_left(context, budget).total == left


@pytest.mark.parametrize(
    "now", [SeasonYear("Autumn", 1216), SeasonYear("Spring", 1217)], ids=str
)
def test_what_a_weak_parenss_last_year_is_short_of_comes_from_lessons_first(
    now: SeasonYear,
) -> None:
    """Of a year that has begun too. The Exposure before a lesson gives only what the
    lesson can't."""
    context = RuleContext(
        saga=replace(INFO, date=first_morning(now)),
        character=replace(
            PETRA,
            apprenticed_at=10,
            virtues_and_flaws=_with("vf_weak_parens"),
            arts=_arts(creo=1),
        ),
        aura=NO_AURA,
        catalog=CATALOG,
    )
    hugh = TypedTeacher(name="Hugh", score=5, communication=3, teaching=1)
    plans = [
        SeasonPlan(
            id="lesson",
            character_id="petra",
            year=1215,
            season="Summer",
            activity=taught(THEORY),
            typed_teacher=hugh,
        ),
        *(
            SeasonPlan(
                id=f"none-{each}",
                character_id="petra",
                year=1216,
                season=each,
                activity=_spells(PALM),
                typed_teacher=TypedTeacher(
                    name="Hugh",
                    lab_totals=(
                        TypedLabTotal(technique="creo", form="ignem", total=9),
                    ),
                ),
            )
            for each in SEASONS
        ),
    ]
    usual = replace(
        context, character=replace(context.character, virtues_and_flaws=MAY_CAST)
    )
    gave, had = (
        {
            each.season: sum(gain.xp for gain in each.gains)
            for each in seasons_before(who, plans, lambda then, _: then)
        }
        for who in (context, usual)
    )
    assert gave[SPRING] == had[SPRING] == 2
    assert gave[SUMMER] == had[SUMMER] - 2 * 4


@pytest.mark.usefixtures("magi")
def test_an_apprenticeship_says_what_its_master_left_undone(
    writer: SingleWriter, path: Path
) -> None:
    """Their Arts unopened, a year without a season of his, and the Arts he was below
    5 in (DE p. 270)."""
    unopened = "No season opens their Arts."

    def step(viewer: Viewer) -> StepView:
        return _step(path, "petra", viewer, "stage_apprenticeship")

    assert [each.mark for each in step(ANA_SEES).checks if each.words == unopened] == [
        "\u2718"
    ]
    _put(
        writer, path, "severinus", arts=_arts(**dict.fromkeys(ARTS, 15) | {"herbam": 1})
    )
    _do(writer, _before(path, OPENING, teacher_id="severinus"))
    shown = step(BEA)
    assert unopened not in repr(shown)
    low = (
        "Severinus was below 5 in Herbam when Petra's Arts were opened: "
        "Deficient Herbam."
    )
    assert low in [each.words for each in shown.checks]
    assert "Herbam" not in repr(step(ANA_SEES))
    assert shown.seasons and shown.seasons.listed
    years = {each.key: each for each in shown.seasons.listed.entries if not each.group}
    assert years["1216"].cells[2] == "Nothing from the master"
    assert years["1216"].is_advised and not years["1215"].is_advised

    flaw = TakenEntry(
        id="vf_deficient_form", choices=(Chosen(blank="form", value="herbam"),)
    )
    _put(writer, path, "petra", virtues_and_flaws=(*MAY_CAST, flaw))
    assert low not in repr(step(BEA))


def _start(
    writer: SingleWriter, path: Path, age: int | None, who: str = "severinus"
) -> None:
    command = SetSeasonsStartAge(
        actor=SG,
        read=_read(path, who)[2],
        character_id=who,
        start_age=age,
        replaces=True,
    )
    _do(writer, command)


def _in_play(writer: SingleWriter, path: Path) -> None:
    """Finished, with no season of his recorded."""
    _start(writer, path, None)
    _finish(writer, path, "severinus")


def test_a_finished_masters_scores_are_lowered_for_one_year_by_who_runs_him(
    writer: SingleWriter, path: Path
) -> None:
    _in_play(writer, path)
    for season in (SPRING, YEAR_AFTER):
        _do(writer, _before(path, taught(THEORY), season, teacher_id="severinus"))
    request = _asked(path, PlanBeforeForm(character_id="petra", season=SPRING), BEA)
    lower = request.asked({}).aside
    assert lower.label == "Severinus's scores in 1215\u2026"
    asked = _asked(path, lower.form, BEA).asked({})
    assert [(each.label, each.now) for each in asked.questions] == [
        ("Magic Theory", 5),
        ("Teaching", 1),
        ("Communication", 0),
    ]
    assert "today" in asked.says
    assert _asked(path, lower.form, BEA).asked({"communication": 1}).problem
    _agree(writer, path, lower.form, BEA, communication=-2)
    assert _gains(path, "petra", SPRING, YEAR_AFTER) == [8, 10]
    again = _asked(path, lower.form, BEA).asked({})
    assert [each.now for each in again.questions] == [5, 1, -2]

    def told(viewer: Viewer) -> str:
        form = PlanBeforeForm(character_id="petra", season=SPRING)
        asked = _asked(path, form, viewer).asked({})
        return repr((_step(path, "petra", viewer, "stage_apprenticeship"), asked))

    assert "Communication -2" in told(BEA)
    for each in ("severinus", "Communication -2", "scores in", "Source Quality"):
        assert each not in told(ANA_SEES), each
    with SagaReader.open(path) as reader:
        line = "Severinus's scores as a teacher in 1215 were set."
        assert line in [each.words for each in diary_read(reader, BEA)]
        assert "Severinus" not in repr(diary_read(reader, ANA_SEES))


def test_every_score_a_season_of_spells_turns_on_may_be_lowered_at_once(
    writer: SingleWriter, path: Path
) -> None:
    """A requisite counts toward a Lab Total, so it is asked for (DE p. 251)."""
    _in_play(writer, path)
    his = _read(path, "severinus")[2]
    each = [PlanSubject(art=art) for art in ARTS]
    sent: dict[str, Any] = {
        "type": "lower_teacher_scores",
        "request_id": "r",
        "as_role": "storyguide",
        "read": {"severinus": his.versions["severinus"]},
        "character_id": "severinus",
        "year": 1215,
        "scores": [{"subject": {"art": one.art}, "score": 0} for one in each]
        + [{"subject": {"ability_id": "ab_magic_theory"}, "score": 0}],
    }
    LowerTeacherScoresMsg.model_validate_json(json.dumps(sent))
    with SagaReader.open(path) as saga:
        hers = subject(saga, BEA, "petra", CATALOG, "In Creation")
        assert hers
        by = lowered_by(saga, BEA, hers, SPRING, CATALOG)
    assert by
    context = RuleContext(saga=INFO, character=PETRA, aura=NO_AURA, catalog=CATALOG)
    form = by.act(context, _spells(EYES), 1215).form
    asked = _asked(path, form, BEA).asked({})
    assert [one.label for one in asked.questions] == [
        "Muto",
        "Animal",
        "Corpus",
        "Magic Theory",
    ]


def _lower(path: Path, score: int, year: int = 1215, **said: Any) -> LowerTeacherScores:
    asked: dict[str, Any] = {"actor": SG, "character_id": "severinus", "year": year}
    his = _read(path, "severinus")[2].versions["severinus"]
    asked |= {"read": RecordsRead({"severinus": his})} | said
    return LowerTeacherScores(**asked, scores=(ScoreThen(subject=THEORY, score=score),))


def test_who_may_lower_a_masters_scores_and_when(
    writer: SingleWriter, path: Path
) -> None:
    assert_refused_unchanged(writer, path, _lower(path, 4), match="being made")
    _in_play(writer, path)
    for whose in ("severinus", "nobody"):
        tried = _lower(path, 4, actor=ANA, character_id=whose)
        refused = assert_refused_unchanged(writer, path, tried, reason="not permitted")
        assert refused.words == "A player may not make that change."
    assert_refused_unchanged(writer, path, _lower(path, 6), match="5 or lower")
    late = _lower(path, 4, INFO.date.year)
    assert_refused_unchanged(writer, path, late, match="before this one")
    _do(writer, _lower(path, 4))
    _do(writer, _lower(path, 5))
    assert not _read(path, "severinus")[0].scores_then

    _put(writer, path, "severinus", play_state="In Creation")
    _start(writer, path, 60)
    _finish(writer, path, "severinus")
    assert_refused_unchanged(writer, path, _lower(path, 4), match="recorded")


def test_a_lowered_score_is_all_that_is_left_of_it() -> None:
    """One they had not yet learned has no experience for Puissant to add to, and no
    Art shares another's (DE p. 77)."""
    four = ("aquam", "auram", "ignem", "terram")
    who = replace(
        SEVERINUS,
        virtues_and_flaws=_with("vf_elemental_magic"),
        arts=_arts(**dict.fromkeys(four, 20)),
        creation_ledger=tuple(
            CreationSpend(
                budget="stage_apprenticeship", buys="arts", target=art, amount=20
            )
            for art in four
        ),
    )
    context = RuleContext(saga=INFO, character=who, aura=NO_AURA, catalog=CATALOG)
    ignem, aquam = (PlanSubject(art=each) for each in ("ignem", "aquam"))
    before = subject_score(context, aquam)
    low = tuple(ScoreThen(subject=each, score=0) for each in (THEORY, ignem))
    then = replace(
        context, character=as_lowered(context, ScoresThen(year=1215, scores=low))
    )
    assert [subject_score(then, each) for each in (THEORY, ignem)] == [0, 0]
    assert subject_score(then, aquam) == before > 5
    held = {each.id: each.xp for each in then.character.abilities}
    assert not held.get("ab_magic_theory")


@pytest.mark.parametrize("begins", ["Spring", "Summer"])
def test_scores_are_lowered_only_for_lessons_before_his_recorded_seasons(
    tmp_path: Path, begins: Season
) -> None:
    lived = SeasonPlan(
        id="lived",
        character_id="severinus",
        year=1215,
        season=begins,
        activity=Activity(name="exposure", subjects=(THEORY,)),
        applied=True,
    )
    path = new_saga(tmp_path, replace(SEVERINUS, play_state="In Play"), PETRA, lived)
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        for at in (SPRING, AUTUMN):
            _do(writer, _before(path, taught(THEORY), at, teacher_id="severinus"))
    asides = [
        _asked(path, PlanBeforeForm(character_id="petra", season=at), BEA)
        .asked({})
        .aside
        for at in (SPRING, AUTUMN)
    ]
    assert [each is not None for each in asides] == [begins == "Summer", False]


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("by_seasons", [True, False])
def test_arts_nobody_opened_stop_a_strict_creation(
    writer: SingleWriter, path: Path, *, strict: bool, by_seasons: bool
) -> None:
    """One whose apprenticeship was bought with points had them opened in it."""
    unopened = "No season opens their Arts."
    _do(writer, SwitchRule(actor=Desk(), key="strict_creation", on=strict))
    if not by_seasons:
        _start(writer, path, None, "petra")
    read = _read(path, "petra")[2]
    finishing = FinishCreation(actor=SG, read=read, character_id="petra")
    if strict:
        result: Any = assert_refused_unchanged(writer, path, finishing)
    else:
        result = _do(writer, finishing)
    assert (unopened in [each.words for each in result.checks]) == by_seasons


@pytest.mark.usefixtures("magi")
def test_what_their_seasons_before_play_keep_is_exported_and_imported(
    writer: SingleWriter, path: Path, tmp_path: Path
) -> None:
    _in_play(writer, path)
    _do(writer, _lower(path, 4))
    opened = TypedTeacher(name="Hugh", below_five=("perdo",))
    _do(writer, _before(path, OPENING, typed_teacher=opened))
    most = TypedLabTotal(technique="creo", form="ignem", total=9)
    hugh = TypedTeacher(name="Hugh", lab_totals=(most,))
    _do(writer, _before(path, _spells(PALM), SUMMER, typed_teacher=hugh))
    ignem = Activity(name="vis_study", subjects=(PlanSubject(art="ignem"),))
    _do(writer, _before(path, ignem, AUTUMN, stress_die=0, botched=True))
    _do(writer, _before(path, taught(THEORY), WINTER, teacher_id="severinus"))
    with SagaReader.open(path) as saga:
        text = export_saga(saga)
    (tmp_path / "copy").mkdir()
    copied = tmp_path / "copy" / path.name
    with import_saga(text, copied) as copy:
        assert export_saga(copy) == text
    for who in ("severinus", "petra"):
        assert _read(copied, who)[:2] == _read(path, who)[:2]
    (lowered,) = _read(copied, "severinus")[0].scores_then
    assert lowered.scores == (ScoreThen(subject=THEORY, score=4),)


@pytest.mark.usefixtures("magi")
@pytest.mark.parametrize("finished", [False, True])
def test_an_apprentice_keeps_their_seasons_when_the_master_is_deleted(
    writer: SingleWriter, path: Path, *, finished: bool
) -> None:
    """What a weak parens costs is still taken once."""
    _put(writer, path, "petra", virtues_and_flaws=_with("vf_weak_parens"))
    _do(writer, _before(path, OPENING, teacher_id="severinus"))
    _do(writer, _before(path, _spells(ARC), SUMMER, teacher_id="severinus"))
    for season in (AUTUMN, YEAR_AFTER):
        _do(writer, _before(path, taught(THEORY), season, teacher_id="severinus"))
    if finished:
        _finish(writer, path, "severinus")

    def came() -> dict[SeasonYear, Any]:
        return {at: (e.gains, e.problem) for at, e in _spent(path, "petra").items()}

    def her_player_sees() -> str:
        return repr(_step(path, "petra", ANA_SEES, "stage_apprenticeship"))

    had, seen = came(), her_player_sees()
    read = _read(path, "severinus")[2]
    _do(writer, Delete(actor=SG, read=read, character_id="severinus"))
    assert came() == had and had[AUTUMN][0]
    assert her_player_sees() == seen and "below 5" not in seen

    for viewer in (ANA_SEES, BEA):
        step = _step(path, "petra", viewer, "stage_apprenticeship")
        assert _row(step, AUTUMN).cells[2] == "Taught: Severinus of House Bonisagus"
        assert "No season opens" not in repr(step)
        assert step.seasons and step.seasons.listed
        (year,) = (each for each in step.seasons.listed.entries if each.key == "1215")
        assert not year.is_advised
        form = PlanBeforeForm(character_id="petra", season=AUTUMN)
        asked = _agree(writer, path, form, viewer)
        assert asked.intro == "Severinus of House Bonisagus teaches Magic Theory."
    assert came() == had
    other = _before(path, taught(CREO), AUTUMN)
    assert_refused_unchanged(writer, path, other, match="lesson")
    _finish(writer, path, "petra")
    assert _read(path, "petra")[0].spells == (ARC,)
