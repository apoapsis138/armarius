"""An apprentice and their parens, both In Creation, planned season by season.

Books cited:
- Planning so: Ars Magica Fifth Edition: Definitive Edition, p. 55
- A season a year from the master: the same, p. 270
- Teaching, and what it exposes the teacher to: the same, p. 378
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    writer_on,
)
from lesson_kit import scores, taught
from parens_kit import (
    ANA,
    ANA_SEES,
    ARC,
    AUTUMN,
    BEA,
    CATALOG,
    CREO,
    EYES,
    OPENING,
    PALM,
    PETRA,
    SEVERINUS,
    SG,
    SPRING,
    SUMMER,
    THEORY,
    WINTER,
    YEAR_AFTER,
    agree,
    also_with,
    arts_of,
    asked_of,
    do,
    finish,
    gains_of,
    give_lessons,
    held_by,
    learning,
    magi_fixture,  # noqa: F401
    path_fixture,  # noqa: F401
    plan_before,
    put,
    put_in_play,
    row_of,
    spent_by,
    start_at,
    step_of,
    writer_fixture,  # noqa: F401
)

from armarius.calendarium import SeasonYear
from armarius.commands import (
    Delete,
    LowerTeacherScores,
    Put,
    RecordsRead,
    Seat,
    SetSeasonsStartAge,
    SingleWriter,
)
from armarius.port.plan_before import PlanBeforeForm, SeasonBySeasonForm
from armarius.port.subject import subject
from armarius.port.teacher_scores import lowered_by
from armarius.records import (
    ARTS,
    AbilityXp,
    Activity,
    CreationSpend,
    Grant,
    PlanGain,
    PlanSubject,
    ScoresThen,
    ScoreThen,
    Season,
    SeasonPlan,
    TypedLabTotal,
    TypedTeacher,
)
from armarius.remote.protocol import LowerTeacherScoresMsg
from armarius.rules import (
    NO_AURA,
    RuleContext,
    as_lowered,
    subject_score,
    without_gains,
)
from armarius.seats import Viewer
from armarius.store import SagaReader
from armarius.store.transfer import export_saga, import_saga


def test_a_lesson_fills_in_both_their_seasons_and_each_uses_the_scores_of_its_own(
    writer: SingleWriter, path: Path
) -> None:
    """Communication 0 + Teaching + 3, and 6 for one student (DE p. 378). The first
    lesson raises his Teaching from 1 to 2, which the second has."""
    give_lessons(writer, path)
    assert gains_of(path, "petra", SPRING, SUMMER) == [1 + 3 + 6, 2 + 3 + 6]
    his = spent_by(path, "severinus")
    for done in (his[SPRING], his[SUMMER]):
        assert done.activity and done.activity.name == "teaching"
        assert [gain.xp for gain in done.gains] == [2]
    # Hers are the only ones saved until one of them is finished.
    assert not held_by(path, "severinus")[1]
    do(writer, plan_before(path, None, SPRING))
    assert gains_of(path, "petra", SUMMER) == [10]
    teaching = Activity(
        name="exposure", subjects=(PlanSubject(ability_id="ab_teaching"),)
    )
    do(writer, plan_before(path, teaching, who="severinus"))
    assert gains_of(path, "petra", SUMMER) == [11]


@pytest.mark.parametrize("first", ["petra", "severinus"])
def test_either_may_be_finished_first(
    writer: SingleWriter, path: Path, first: str
) -> None:
    """A finished parens teaches with the scores his lived seasons say he had then,
    and a finished apprentice's lessons still fill in his."""
    give_lessons(writer, path)
    finish(writer, path, first)
    assert gains_of(path, "petra", SPRING, SUMMER) == [10, 11]
    finish(writer, path, "severinus" if first == "petra" else "petra")
    for who, gave in (("petra", [10, 11]), ("severinus", [2, 2])):
        _, plans, _ = held_by(path, who)
        lived = [each for each in plans if each.year == 1215][:2]
        assert [sum(gain.xp for gain in each.gains) for each in lived] == gave


def test_nobody_is_planned_twice_in_one_season(
    writer: SingleWriter, path: Path
) -> None:
    theory = Activity(name="exposure", subjects=(THEORY,))
    do(writer, plan_before(path, theory, who="severinus"))
    lesson = plan_before(path, taught(THEORY), teacher_id="severinus")
    assert_refused_unchanged(writer, path, lesson, match="Severinus already has a plan")
    do(writer, replace(lesson, season=SUMMER))
    clash = plan_before(path, theory, SUMMER, who="severinus")
    assert_refused_unchanged(writer, path, clash, match="teaches an apprentice")


def test_a_hidden_parens_is_planned_by_their_storyguide_alone(
    writer: SingleWriter, path: Path
) -> None:
    """What he could teach would tell his scores to a player who tried each
    subject."""
    tried = plan_before(path, taught(THEORY), actor=ANA, teacher_id="severinus")
    nobody = replace(tried, teacher_id="nobody")
    told = {
        str(assert_refused_unchanged(writer, path, each, match="lesson"))
        for each in (tried, nobody)
    }
    assert len(told) == 1


def test_a_lesson_is_planned_with_the_parens_and_shown_on_both_worksheets(
    writer: SingleWriter, path: Path
) -> None:
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    asked = agree(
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
    hers = step_of(path, "petra", BEA, "stage_apprenticeship")
    assert hers.seasons
    line = "Apprentice to Severinus of House Bonisagus from Spring 1215."
    assert hers.seasons.span == line
    assert row_of(hers, SPRING).cells[2:] == ("Taught: Severinus", "Magic Theory", "10")
    his = step_of(path, "severinus", BEA, "stage_after_apprenticeship")
    row = row_of(his, SPRING)
    assert row.cells[2:] == ("Teaching", "Magic Theory", "2")
    assert not row.acts
    planned = PlanBeforeForm(character_id="severinus", season=SPRING)
    assert asked_of(path, planned, BEA) is None


def test_a_hidden_parens_is_told_by_name_house_lesson_and_total_alone(
    writer: SingleWriter, path: Path
) -> None:
    give_lessons(writer, path)
    step = step_of(path, "petra", ANA_SEES, "stage_apprenticeship")
    row = row_of(step, SPRING)
    line = "Taught: Severinus of House Bonisagus"
    assert row.cells[2:] == (line, "Magic Theory", "10")
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    asked = agree(writer, path, form, ANA_SEES)
    assert asked.intro == "Severinus of House Bonisagus teaches Magic Theory."
    assert asked.says == "Expected gain: 10 experience."
    assert [each.key for each in asked.questions] == ["activity"]
    assert not (asked.facts or asked.tables)
    other = asked_of(
        path, PlanBeforeForm(character_id="petra", season=SUMMER), ANA_SEES
    )
    for shown in (asked, step, other.asked({"activity": "taught"})):
        assert "severinus" not in repr(shown) and "Source Quality" not in repr(shown)
    # Kept as it was, and hers to drop.
    assert gains_of(path, "petra", SPRING) == [10]
    do(writer, plan_before(path, None, actor=ANA))
    assert row_of(
        step_of(path, "petra", ANA_SEES, "stage_apprenticeship"), SPRING
    ).cells[2:] == ("Exposure (default)", "Magic Theory", "2")


def test_why_a_hidden_parens_cant_teach_it_is_told_to_no_player(
    writer: SingleWriter, path: Path
) -> None:
    """Petra comes to know as much as he does, which says his score."""
    give_lessons(writer, path)
    held, _, read = held_by(path, "severinus")
    low = replace(held, abilities=scores(magic_theory=1, parma_magica=1))
    do(writer, Put(actor=SG, read=read, record=low, words="He knew less."))
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    theirs = step_of(path, "petra", BEA, "stage_apprenticeship")
    assert "score of 2" in repr(row_of(theirs, SPRING))
    hers = step_of(path, "petra", ANA_SEES, "stage_apprenticeship")
    told = repr((hers, asked_of(path, form, ANA_SEES).asked({})))
    assert "The lesson can't be given as planned." in told
    assert "score of" not in told and "severinus" not in told


def test_a_parens_is_asked_what_age_his_seasons_start_at(
    writer: SingleWriter, path: Path
) -> None:
    after = "stage_after_apprenticeship"
    off = SeasonBySeasonForm(character_id="severinus", start_age=None)
    agree(writer, path, off, BEA)
    step = step_of(path, "severinus", BEA, after)
    assert step.seasons and not step.seasons.is_on
    form = step.seasons.switch.form
    request = asked_of(path, form, BEA)
    (age,) = request.asked({}).questions
    assert (request.title, request.confirm) == ("Season by season", "Start")
    assert (age.label, age.now) == ("Severinus's seasons start at age", 60)
    assert age.note == "The year Petra's apprenticeship began: 1215."
    assert "reached" in request.asked({"start_age": 90}).problem
    agree(writer, path, form, BEA, start_age=61)
    assert held_by(path, "severinus")[0].seasons_start_age == 61
    # The years before are still paid for by points.
    step = step_of(path, "severinus", BEA, after)
    assert step.seasons and step.seasons.is_on and step.years and step.seasons.listed


def test_a_parens_seasons_start_at_any_age_after_his_apprenticeship(
    writer: SingleWriter, path: Path
) -> None:
    def start(age: int, who: str = "severinus") -> SetSeasonsStartAge:
        return SetSeasonsStartAge(
            actor=SG,
            read=held_by(path, who)[2],
            character_id=who,
            start_age=age,
            replaces=True,
        )

    do(writer, start(61))
    assert held_by(path, "severinus")[0].seasons_start_age == 61
    for age in (-1, 24):
        refused = start(age)
        assert_refused_unchanged(writer, path, refused, match="begins at that age")
    do(writer, start(25))
    step = step_of(path, "severinus", BEA, "stage_after_apprenticeship")
    assert step.seasons and step.seasons.is_on and not step.empty_note
    form = SeasonBySeasonForm(character_id="severinus", start_age=61, asks_age=True)
    assert "begins at" in asked_of(path, form, BEA).asked({"start_age": -1}).problem
    assert_refused_unchanged(writer, path, start(12, "petra"), match="begins at")


def test_a_parens_whose_seasons_are_lived_still_teaches_when_moved_back(
    writer: SingleWriter, path: Path
) -> None:
    give_lessons(writer, path)
    finish(writer, path, "severinus")
    put(writer, path, "severinus", play_state="In Creation")
    assert gains_of(path, "petra", SPRING, SUMMER) == [10, 11]
    do(writer, plan_before(path, taught(THEORY), AUTUMN, teacher_id="severinus"))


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
    put(writer, path, "severinus", owner="bob")
    put(writer, path, "petra", owner="")
    do(writer, plan_before(path, taught(THEORY), teacher_id="severinus"))
    theory = Activity(name="exposure", subjects=(THEORY,))
    do(writer, plan_before(path, theory, who="severinus", actor=Seat("bob")))
    put(writer, path, "petra", owner="ana", known=True)
    assert spent_by(path, "petra")[SPRING].problem == (
        "Severinus already has a plan for Spring 1215."
    )
    (own,) = held_by(path, "severinus")[1]
    finish(writer, path, "severinus")
    assert own.id in {each.id for each in held_by(path, "severinus")[1]}


def test_he_teaches_one_private_apprentice_a_season(
    tmp_path: Path,
) -> None:
    quinta = replace(PETRA, id="quinta", name="Quinta", owner="")
    path = new_saga(tmp_path, replace(SEVERINUS, owner="bob"), PETRA, quinta)
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        lesson = plan_before(path, taught(THEORY), who="quinta", teacher_id="severinus")
        do(writer, lesson)
        second = plan_before(path, taught(THEORY), teacher_id="severinus")
        assert_refused_unchanged(writer, path, second, match="already has a plan")


@pytest.mark.parametrize("first", ["petra", "severinus"])
def test_a_lesson_she_learnt_nothing_from_took_his_season_all_the_same(
    writer: SingleWriter, path: Path, first: str
) -> None:
    give_lessons(writer, path)
    put(writer, path, "petra", abilities=scores(magic_theory=5))
    finish(writer, path, first)
    finish(writer, path, "severinus" if first == "petra" else "petra")
    assert gains_of(path, "petra", SPRING, SUMMER) == [0, 0]
    his = spent_by(path, "severinus")
    assert [his[each].gains[0].subject.ability_id for each in (SPRING, SUMMER)] == [
        "ab_teaching"
    ] * 2


def test_a_lesson_before_her_seasons_begin_takes_none_of_his(
    writer: SingleWriter, path: Path
) -> None:
    give_lessons(writer, path)
    put(writer, path, "petra", year_of_birth=1206)
    assert spent_by(path, "severinus")[SPRING].plan is None


def test_a_player_who_cant_plan_for_a_parens_they_read_keeps_or_drops_the_lesson(
    writer: SingleWriter, path: Path
) -> None:
    give_lessons(writer, path)
    put(writer, path, "severinus", known=True)
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    asked = agree(writer, path, form, ANA_SEES)
    assert asked.intro == "Severinus of House Bonisagus teaches Magic Theory."
    new = PlanBeforeForm(character_id="petra", season=AUTUMN)
    offered = asked_of(path, new, ANA_SEES).asked({"activity": "taught"})
    assert "severinus" not in repr(offered)
    tried = plan_before(path, taught(THEORY), AUTUMN, actor=ANA, teacher_id="severinus")
    assert_refused_unchanged(writer, path, tried, match="Only whoever plans")


def test_a_finished_masters_scores_are_lowered_for_one_year_by_who_runs_him(
    writer: SingleWriter, path: Path
) -> None:
    put_in_play(writer, path)
    for season in (SPRING, YEAR_AFTER):
        do(writer, plan_before(path, taught(THEORY), season, teacher_id="severinus"))
    request = asked_of(path, PlanBeforeForm(character_id="petra", season=SPRING), BEA)
    lower = request.asked({}).aside
    assert lower.label == "Severinus's scores in 1215\u2026"
    asked = asked_of(path, lower.form, BEA).asked({})
    assert [(each.label, each.now) for each in asked.questions] == [
        ("Magic Theory", 5),
        ("Teaching", 1),
        ("Communication", 0),
    ]
    assert "today" in asked.says
    assert asked_of(path, lower.form, BEA).asked({"communication": 1}).problem
    agree(writer, path, lower.form, BEA, communication=-2)
    assert gains_of(path, "petra", SPRING, YEAR_AFTER) == [8, 10]
    again = asked_of(path, lower.form, BEA).asked({})
    assert [each.now for each in again.questions] == [5, 1, -2]

    def told(viewer: Viewer) -> str:
        form = PlanBeforeForm(character_id="petra", season=SPRING)
        asked = asked_of(path, form, viewer).asked({})
        return repr((step_of(path, "petra", viewer, "stage_apprenticeship"), asked))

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
    put_in_play(writer, path)
    his = held_by(path, "severinus")[2]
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
    form = by.act(context, learning(EYES), 1215).form
    asked = asked_of(path, form, BEA).asked({})
    assert [one.label for one in asked.questions] == [
        "Muto",
        "Animal",
        "Corpus",
        "Magic Theory",
    ]


def _lower(path: Path, score: int, year: int = 1215, **said: Any) -> LowerTeacherScores:
    asked: dict[str, Any] = {"actor": SG, "character_id": "severinus", "year": year}
    his = held_by(path, "severinus")[2].versions["severinus"]
    asked |= {"read": RecordsRead({"severinus": his})} | said
    return LowerTeacherScores(**asked, scores=(ScoreThen(subject=THEORY, score=score),))


def test_who_may_lower_a_masters_scores_and_when(
    writer: SingleWriter, path: Path
) -> None:
    assert_refused_unchanged(writer, path, _lower(path, 4), match="being made")
    put_in_play(writer, path)
    for whose in ("severinus", "nobody"):
        tried = _lower(path, 4, actor=ANA, character_id=whose)
        refused = assert_refused_unchanged(writer, path, tried, reason="not permitted")
        assert refused.words == "A player may not make that change."
    assert_refused_unchanged(writer, path, _lower(path, 6), match="5 or lower")
    late = _lower(path, 4, INFO.date.year)
    assert_refused_unchanged(writer, path, late, match="before this one")
    do(writer, _lower(path, 4))
    do(writer, _lower(path, 5))
    assert not held_by(path, "severinus")[0].scores_then

    put(writer, path, "severinus", play_state="In Creation")
    start_at(writer, path, 60)
    finish(writer, path, "severinus")
    assert_refused_unchanged(writer, path, _lower(path, 4), match="recorded")


def test_a_lowered_score_is_all_that_is_left_of_it() -> None:
    """One they had not yet learned has no experience for Puissant to add to, and no
    Art shares another's (DE p. 77)."""
    four = ("aquam", "auram", "ignem", "terram")
    who = replace(
        SEVERINUS,
        virtues_and_flaws=also_with("vf_elemental_magic"),
        arts=arts_of(**dict.fromkeys(four, 20)),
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
            do(writer, plan_before(path, taught(THEORY), at, teacher_id="severinus"))
    asides = [
        asked_of(path, PlanBeforeForm(character_id="petra", season=at), BEA)
        .asked({})
        .aside
        for at in (SPRING, AUTUMN)
    ]
    assert [each is not None for each in asides] == [begins == "Summer", False]


@pytest.mark.usefixtures("magi")
def test_what_their_seasons_before_play_keep_is_exported_and_imported(
    writer: SingleWriter, path: Path, tmp_path: Path
) -> None:
    put_in_play(writer, path)
    do(writer, _lower(path, 4))
    opened = TypedTeacher(name="Hugh", below_five=("perdo",))
    do(writer, plan_before(path, OPENING, typed_teacher=opened))
    most = TypedLabTotal(technique="creo", form="ignem", total=9)
    hugh = TypedTeacher(name="Hugh", lab_totals=(most,))
    do(writer, plan_before(path, learning(PALM), SUMMER, typed_teacher=hugh))
    ignem = Activity(name="vis_study", subjects=(PlanSubject(art="ignem"),))
    do(writer, plan_before(path, ignem, AUTUMN, stress_die=0, botched=True))
    do(writer, plan_before(path, taught(THEORY), WINTER, teacher_id="severinus"))
    with SagaReader.open(path) as saga:
        text = export_saga(saga)
    (tmp_path / "copy").mkdir()
    copied = tmp_path / "copy" / path.name
    with import_saga(text, copied) as copy:
        assert export_saga(copy) == text
    for who in ("severinus", "petra"):
        assert held_by(copied, who)[:2] == held_by(path, who)[:2]
    (lowered,) = held_by(copied, "severinus")[0].scores_then
    assert lowered.scores == (ScoreThen(subject=THEORY, score=4),)


@pytest.mark.usefixtures("magi")
@pytest.mark.parametrize("finished", [False, True])
def test_an_apprentice_keeps_their_seasons_when_the_master_is_deleted(
    writer: SingleWriter, path: Path, *, finished: bool
) -> None:
    """What a weak parens costs is still taken once."""
    put(writer, path, "petra", virtues_and_flaws=also_with("vf_weak_parens"))
    do(writer, plan_before(path, OPENING, teacher_id="severinus"))
    do(writer, plan_before(path, learning(ARC), SUMMER, teacher_id="severinus"))
    for season in (AUTUMN, YEAR_AFTER):
        do(writer, plan_before(path, taught(THEORY), season, teacher_id="severinus"))
    if finished:
        finish(writer, path, "severinus")

    def came() -> dict[SeasonYear, Any]:
        return {at: (e.gains, e.problem) for at, e in spent_by(path, "petra").items()}

    def her_player_sees() -> str:
        return repr(step_of(path, "petra", ANA_SEES, "stage_apprenticeship"))

    had, seen = came(), her_player_sees()
    read = held_by(path, "severinus")[2]
    do(writer, Delete(actor=SG, read=read, character_id="severinus"))
    assert came() == had and had[AUTUMN][0]
    assert her_player_sees() == seen and "below 5" not in seen

    for viewer in (ANA_SEES, BEA):
        step = step_of(path, "petra", viewer, "stage_apprenticeship")
        assert row_of(step, AUTUMN).cells[2] == "Taught: Severinus of House Bonisagus"
        assert "No season opens" not in repr(step)
        assert step.seasons and step.seasons.listed
        (year,) = (each for each in step.seasons.listed.entries if each.key == "1215")
        assert not year.is_advised
        form = PlanBeforeForm(character_id="petra", season=AUTUMN)
        asked = agree(writer, path, form, viewer)
        assert asked.intro == "Severinus of House Bonisagus teaches Magic Theory."
    assert came() == had
    other = plan_before(path, taught(CREO), AUTUMN)
    assert_refused_unchanged(writer, path, other, match="lesson")
    finish(writer, path, "petra")
    assert held_by(path, "petra")[0].spells == (ARC,)
