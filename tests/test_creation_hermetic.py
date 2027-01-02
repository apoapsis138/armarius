"""What a master alone can teach before play: the Arts opened, and spells.

Books cited:
- Opening the Arts, and what an apprentice does before and after: Ars Magica Fifth
  Edition: Definitive Edition, pp. 270-272
- Learning spells from a teacher: the same, p. 251
- Skilled and Weak Parens: the same, pp. 108, 152
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    assert_refused_unchanged,
)
from lesson_kit import taught
from parens_kit import (
    ANA,
    ANA_SEES,
    ARC,
    AUTUMN,
    BEA,
    CATALOG,
    CREO,
    FLAMES,
    JUPITER,
    OPENING,
    PALM,
    PETRA,
    PILUM,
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
    held_by,
    learning,
    magi_fixture,  # noqa: F401
    path_fixture,  # noqa: F401
    plan_before,
    put,
    row_of,
    spent_by,
    start_at,
    step_of,
    writer_fixture,  # noqa: F401
)

from armarius.calendarium import SeasonYear, first_morning
from armarius.commands import (
    Desk,
    FinishCreation,
    PlanSeasonBefore,
    SingleWriter,
    SwitchRule,
)
from armarius.port import StepView
from armarius.port.forms import Ticked
from armarius.port.plan_before import PlanBeforeForm
from armarius.port.seasons_page import seasons_view
from armarius.records import (
    ARTS,
    SEASONS,
    Activity,
    Chosen,
    PlanSubject,
    SeasonPlan,
    TakenEntry,
    TypedLabTotal,
    TypedTeacher,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    experience_left,
    seasons_before,
)
from armarius.seats import Viewer
from armarius.store import SagaReader


@pytest.mark.usefixtures("magi")
def test_what_a_hidden_parens_opens_or_teaches_tells_none_of_his_scores(
    writer: SingleWriter, path: Path
) -> None:
    do(writer, plan_before(path, OPENING, teacher_id="severinus"))
    spells = learning(PALM, PILUM)
    do(writer, plan_before(path, spells, SUMMER, teacher_id="severinus"))

    def told() -> str:
        step = step_of(path, "petra", ANA_SEES, "stage_apprenticeship")
        forms = [
            asked_of(path, PlanBeforeForm(character_id="petra", season=each), ANA_SEES)
            for each in (SPRING, SUMMER)
        ]
        return repr((step, [form.asked({}) for form in forms]))

    assert row_of(
        step_of(path, "petra", ANA_SEES, "stage_apprenticeship"), SUMMER
    ).cells[3:] == ("Palm of Flame (5), Pilum of Fire (20)", "25 levels")
    shown = told()
    assert "severinus" not in shown
    for each in ("highest Lab", "Total of", "below 5", "Deficient", "30"):
        assert each not in shown, each
    put(writer, path, "severinus", arts=arts_of(creo=6, ignem=6))
    assert "Lab Total" in spent_by(path, "petra")[SUMMER].problem
    assert "The lesson can't be given as planned." in told()
    assert "Total of" not in told() and "severinus" not in told()
    # Kept or dropped, but never for other spells, which would try him for his own.
    for doing in (learning(PALM), OPENING):
        tried = plan_before(path, doing, SUMMER, actor=ANA)
        assert_refused_unchanged(writer, path, tried)
    do(writer, plan_before(path, None, SUMMER, actor=ANA))


@pytest.mark.usefixtures("magi")
def test_a_lesson_that_couldnt_be_given_teaches_nothing_once_lived(
    writer: SingleWriter, path: Path
) -> None:
    do(writer, plan_before(path, OPENING, teacher_id="severinus"))
    do(writer, plan_before(path, learning(ARC), SUMMER, teacher_id="severinus"))
    put(writer, path, "severinus", arts=())
    finish(writer, path, "petra")
    assert not held_by(path, "petra")[0].spells
    put(writer, path, "petra", play_state="In Creation")
    row = row_of(step_of(path, "petra", BEA, "stage_apprenticeship"), SUMMER)
    assert row.cells[-1] == "-" and "Gives" not in repr(row.details)
    assert not spent_by(path, "petra")[SUMMER].is_from_master


@pytest.mark.usefixtures("magi")
def test_no_art_or_spell_is_learnt_before_the_season_that_opens_their_arts(
    writer: SingleWriter, path: Path
) -> None:
    put(writer, path, "petra", arts=())
    do(writer, plan_before(path, taught(CREO), teacher_id="severinus"))
    do(writer, plan_before(path, learning(PALM), SUMMER, teacher_id="severinus"))
    spent = spent_by(path, "petra")
    for each in (SPRING, SUMMER):
        assert spent[each].problem == "Their Arts aren't open yet."
    do(writer, plan_before(path, None, SUMMER))
    do(writer, plan_before(path, OPENING, SUMMER, teacher_id="severinus"))
    do(writer, plan_before(path, taught(CREO), AUTUMN, teacher_id="severinus"))
    spent = spent_by(path, "petra")
    assert spent[SPRING].problem and not spent[SUMMER].problem
    assert gains_of(path, "petra", SPRING, SUMMER, AUTUMN) == [0, 0, 10 + 1]
    his = spent_by(path, "severinus")[SUMMER]
    assert his.activity and his.activity.name == "opening_the_arts"
    assert [(each.subject.ability_id, each.xp) for each in his.gains] == [
        ("ab_teaching", 2)
    ]
    again = plan_before(path, OPENING, WINTER, teacher_id="severinus")
    assert_refused_unchanged(writer, path, again, match="open already")
    twice = plan_before(path, learning(PALM), WINTER, teacher_id="severinus", times=2)
    assert_refused_unchanged(writer, path, twice, match="one season at a time")


@pytest.mark.usefixtures("magi")
@pytest.mark.parametrize("first", ["petra", "severinus"])
def test_spells_are_hers_once_taught_and_within_every_lab_total(
    writer: SingleWriter, path: Path, first: str
) -> None:
    """Each within hers of 25, and together within his of 30 (DE p. 251)."""
    do(writer, plan_before(path, OPENING, teacher_id="severinus"))
    learn = plan_before(path, learning(PALM, ARC), SUMMER, teacher_id="severinus")
    over = replace(learn, activity=learning(PALM, PILUM, ARC))
    assert_refused_unchanged(writer, path, over, match="50 levels of CrIg")
    # Creo Auram 10 is within his 20 and her 15, as Creo Ignem 25 is within both.
    for which, why in (
        ((ARC, JUPITER), "35 levels are more than their teacher's highest Lab Total"),
        ((FLAMES,), "level 35, and their own Lab Total for it is 25"),
    ):
        refused = replace(learn, activity=learning(*which))
        assert_refused_unchanged(writer, path, refused, match=why)
    do(writer, learn)
    again = plan_before(path, learning(PALM), AUTUMN, teacher_id="severinus")
    assert_refused_unchanged(writer, path, again, match="know Palm of Flame already")
    finish(writer, path, first)
    finish(writer, path, "severinus" if first == "petra" else "petra")
    with SagaReader.open(path) as saga:
        page = str(seasons_view(saga, BEA, CATALOG, year=1215).seasons)
    for told in (
        "Opening the Arts: Severinus",
        "Teaching: All fifteen Arts",
        "Learning spells: Severinus",
    ):
        assert told in page
    assert held_by(path, "petra")[0].spells == (PALM, ARC)
    assert not held_by(path, "severinus")[0].spells
    put(writer, path, "petra", play_state="In Creation")
    assert not spent_by(path, "petra")[SUMMER].problem


@pytest.mark.usefixtures("magi")
def test_a_master_who_isnt_in_the_saga_is_typed(
    writer: SingleWriter, path: Path
) -> None:
    opened = TypedTeacher(name="Hugh", below_five=("perdo", "herbam"))
    do(writer, plan_before(path, OPENING, typed_teacher=opened))
    assert not spent_by(path, "petra")[SPRING].problem

    def hugh(total: int) -> PlanSeasonBefore:
        most = TypedLabTotal(technique="creo", form="ignem", total=total)
        who = TypedTeacher(name="Hugh", lab_totals=(most,))
        return plan_before(path, learning(PALM, PILUM), SUMMER, typed_teacher=who)

    assert_refused_unchanged(writer, path, hugh(24), match="Lab Total of 24")
    do(writer, hugh(25))
    assert not spent_by(path, "petra")[SUMMER].problem


def test_raw_vis_teaches_by_a_typed_die_and_only_an_aura_her_player_knows_of(
    writer: SingleWriter, path: Path
) -> None:
    """The stress die and the aura (DE p. 378), and nothing is assumed of the die."""
    ignem = Activity(name="vis_study", subjects=(PlanSubject(art="ignem"),))
    do(writer, plan_before(path, ignem, stress_die=7))
    assert spent_by(path, "petra")[SPRING].problem == "Their Arts aren't open yet."
    do(writer, plan_before(path, OPENING, teacher_id="severinus"))

    form = PlanBeforeForm(character_id="petra", season=SUMMER)
    studies = {"activity": "vis_study", "vis_art": "ignem", "vis_place": "durenmar"}
    asked = agree(writer, path, form, ANA_SEES, **studies)
    takes = "Takes 1 pawn of Ignem vis. Nothing is taken from stock."
    unrolled = "Nothing is gained until the stress die is typed."
    assert asked.says.splitlines() == [takes, f"\u2718 {unrolled}"]
    assert spent_by(path, "petra")[SUMMER].problem == unrolled
    asked = agree(writer, path, form, ANA_SEES, stress_die="7")
    assert asked.says.splitlines()[1:] == [
        "Source Quality 12: stress die 7 + Magic aura 5.",
        "Expected gain: 12 experience.",
    ]
    assert gains_of(path, "petra", SUMMER) == [12]
    asked = agree(writer, path, form, ANA_SEES, stress_die="0", botched=True)
    assert asked.questions[-1].note == "1 botch die: a botch teaches nothing."
    assert asked.says.endswith("Expected gain: nothing, as the study botched.")
    assert gains_of(path, "petra", SUMMER) == [0]
    for odd in ("1", "x", "-2", "641", "0000000001"):
        assert asked_of(path, form, ANA_SEES).asked({"stress_die": odd}).problem

    for viewer in (ANA_SEES, BEA):
        hidden = agree(writer, path, form, viewer, vis_place="grove", stress_die="7")
        assert "Source Quality 7: stress die 7." in hidden.says
        assert "aura 5" not in repr(hidden).replace("Durenmar (Magic aura 5)", "")
    assert not held_by(path, "petra")[0].raw_vis


def test_help_in_the_laboratory_is_exposure_alone_and_only_an_apprentices(
    writer: SingleWriter, path: Path
) -> None:
    helps = Activity(name="lab_help", subjects=(THEORY,))
    do(writer, plan_before(path, helps))
    assert gains_of(path, "petra", SPRING) == [2]
    his = plan_before(path, helps, who="severinus")
    assert_refused_unchanged(writer, path, his, match="apprentice")


@pytest.mark.usefixtures("magi")
def test_opening_and_spells_are_planned_with_what_they_come_to(
    writer: SingleWriter, path: Path
) -> None:
    form = PlanBeforeForm(character_id="petra", season=SPRING)
    opens = {"activity": "opening_the_arts", "teacher": "severinus"}
    asked = agree(writer, path, form, BEA, **opens)
    assert asked.says == "Petra gets 0 in all fifteen Arts. Nothing else is learned."
    assert asked.advice.startswith("Severinus is below 5 in Intellego, Muto,")
    assert asked.advice.endswith("Petra will be Deficient in all of them.")
    typed = {"teacher": "(typed)", "teacher_name": "Hugh"}
    low = (Ticked(value="herbam"), Ticked(value="perdo"))
    by_hugh = asked_of(path, form, BEA).asked({**opens, **typed, "below_five": low})
    assert "Hugh is below 5 in Perdo and Herbam" in by_hugh.says and not by_hugh.advice

    form = replace(form, season=SUMMER)
    picks = {
        "activity": "learning_spells_from_teacher",
        "teacher": "severinus",
        "entries": (Ticked(value=PALM.id), Ticked(value=PILUM.id)),
    }
    hugh = asked_of(path, form, BEA).asked({**picks, **typed})
    assert hugh.questions[-1].label == "Their Lab Total for Creo Ignem"
    asked = agree(writer, path, form, BEA, **picks)
    assert asked.says.splitlines() == [
        "25 of 30 levels (Severinus's highest Lab Total among these).",
        "CrIg: 25 of 30 from Severinus; each spell within Petra's Lab Total of 25.",
    ]
    hers = step_of(path, "petra", BEA, "stage_apprenticeship")
    told = row_of(hers, SPRING).cells[2:]
    assert told == ("Opening the Arts: Severinus", "All fifteen Arts", "0")
    his = step_of(path, "severinus", BEA, "stage_after_apprenticeship")
    assert row_of(his, SPRING).cells[2:] == ("Teaching", "All fifteen Arts", "2")


@pytest.mark.usefixtures("magi")
def test_a_weak_parens_takes_from_what_each_year_teaches_his_lessons_first(
    writer: SingleWriter, path: Path
) -> None:
    """60 experience and 30 levels over fifteen years (DE p. 152), of which she has
    had five. A skilled one's are to spend instead (DE p. 108)."""
    do(writer, plan_before(path, OPENING, AUTUMN, teacher_id="severinus"))
    do(writer, plan_before(path, taught(THEORY), SUMMER, teacher_id="severinus"))
    usual = {
        at: sum(gain.xp for gain in each.gains)
        for at, each in spent_by(path, "petra").items()
    }
    put(writer, path, "petra", virtues_and_flaws=also_with("vf_weak_parens"))
    fewer = {
        at: usual[at] - sum(gain.xp for gain in each.gains)
        for at, each in spent_by(path, "petra").items()
    }
    assert (fewer[SPRING], fewer[SUMMER]) == (0, 4)
    assert sum(fewer.values()) == 5 * 4 and min(fewer.values()) == 0

    form = PlanBeforeForm(character_id="petra", season=SUMMER)
    told = [asked_of(path, form, each).asked({}).says for each in (ANA_SEES, BEA)]
    less = "Weak Parens: 4 less experience."
    assert told[0] == f"Expected gain: {usual[SUMMER] - 4} experience."
    assert told[1].endswith(less)
    for viewer, is_told in ((ANA_SEES, False), (BEA, True)):
        row = row_of(step_of(path, "petra", viewer, "stage_apprenticeship"), SUMMER)
        assert (less in repr(row)) == is_told

    learn = plan_before(path, learning(PALM, ARC), WINTER, teacher_id="severinus")
    assert_refused_unchanged(writer, path, learn, match="30, less 2 for Weak Parens")
    later = plan_before(path, learning(ARC, PALM), YEAR_AFTER, teacher_id="severinus")
    assert_refused_unchanged(writer, path, later, match="30, less 4 for Weak Parens")
    do(writer, replace(learn, activity=learning(ARC)))
    finish(writer, path, "petra")

    for entry, points, levels in (
        ("vf_weak_parens", 0, 0),
        ("vf_skilled_parens", 20, 10),
    ):
        who = replace(PETRA, virtues_and_flaws=also_with(entry))
        context = RuleContext(saga=INFO, character=who, aura=NO_AURA, catalog=CATALOG)
        for stage, left in (
            ("stage_apprenticeship", points),
            ("stage_starting_spells", levels),
        ):
            budget = context.budget(stage)
            assert budget and experience_left(context, budget).total == left


@pytest.mark.usefixtures("magi")
def test_a_skilled_parenss_points_are_spent_beside_the_seasons(
    writer: SingleWriter, path: Path
) -> None:
    """They are to spend, and every season is still planned (DE p. 108)."""
    do(writer, plan_before(path, OPENING, SPRING, teacher_id="severinus"))
    bare = step_of(path, "petra", BEA, "stage_apprenticeship")
    assert (bare.meters, bare.table, bare.spells) == ((), None, ())

    put(writer, path, "petra", virtues_and_flaws=also_with("vf_skilled_parens"))
    step = step_of(path, "petra", BEA, "stage_apprenticeship")
    assert [(each.total, each.unit) for each in step.meters] == [
        (20, "xp"),
        (10, "levels"),
    ]
    assert step.table and step.spells and step.seasons and step.seasons.is_on
    assert step.lists_seasons_first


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
            virtues_and_flaws=also_with("vf_weak_parens"),
            arts=arts_of(creo=1),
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
                activity=learning(PALM),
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


def test_a_lesson_that_fails_leaves_a_weak_parens_to_take_from_the_rest_of_its_year() -> (
    None
):
    who = replace(
        PETRA,
        apprenticed_at=10,
        virtues_and_flaws=also_with("vf_weak_parens"),
        arts=arts_of(creo=1),
    )
    context = RuleContext(
        saga=replace(INFO, date=first_morning(SeasonYear("Summer", 1216))),
        character=who,
        aura=NO_AURA,
        catalog=CATALOG,
    )
    hugh = TypedTeacher(name="Hugh", score=5, communication=3, teaching=1)
    plans = [
        SeasonPlan(
            id=season.season,
            character_id="petra",
            year=season.year,
            season=season.season,
            activity=taught(THEORY),
            typed_teacher=replace(hugh, score=score),
        )
        for season, score in ((WINTER, 1), (YEAR_AFTER, 5))
    ]
    usual = replace(who, virtues_and_flaws=MAY_CAST)
    had, gave = (
        {
            each.season: each
            for each in seasons_before(each, plans, lambda then, _: then)
        }
        for each in (replace(context, character=usual), context)
    )
    assert had[WINTER].problem and had[YEAR_AFTER].gains
    less = [
        sum(gain.xp for gain in had[each].gains)
        - sum(gain.xp for gain in gave[each].gains)
        for each in (SPRING, SUMMER, AUTUMN, YEAR_AFTER)
    ]
    assert (sum(less[:3]), less[3]) == (4, 4)


@pytest.mark.parametrize(
    ("now", "quiet", "lessons", "took"),
    [
        # The first year is 2 short, and the lesson of the second has room for it.
        (1217, ("Winter 1215", "Spring 1216"), ("Summer 1216",), (2, 0, 6)),
        # The last two give nothing, and the lessons of two years have room for it.
        (
            1220,
            ("Spring 1215", "Summer 1215", "Spring 1216"),
            ("Summer 1216", "Summer 1217"),
            (2, 2, 0, 10, 6),
        ),
    ],
)
def test_lessons_give_what_any_year_is_short_of_before_exposure_does(
    now: int, quiet: tuple[str, ...], lessons: tuple[str, ...], took: tuple[int, ...]
) -> None:
    """Every other season teaches a spell, which gives no experience."""
    who = replace(
        PETRA,
        apprenticed_at=10,
        virtues_and_flaws=also_with("vf_weak_parens"),
        arts=arts_of(creo=1),
    )
    context = RuleContext(
        saga=replace(INFO, date=first_morning(SeasonYear("Spring", now))),
        character=who,
        aura=NO_AURA,
        catalog=CATALOG,
    )
    hugh = TypedTeacher(name="Hugh", score=5, communication=3, teaching=1)
    of_spells = TypedTeacher(
        name="Hugh",
        lab_totals=(TypedLabTotal(technique="creo", form="ignem", total=9),),
    )
    plans = [
        SeasonPlan(
            id=f"{season} {year}",
            character_id="petra",
            year=year,
            season=season,
            activity=taught(THEORY)
            if f"{season} {year}" in lessons
            else learning(PALM),
            typed_teacher=hugh if f"{season} {year}" in lessons else of_spells,
        )
        for year in range(1215, now)
        for season in SEASONS
        if f"{season} {year}" not in quiet
    ]
    usual = replace(who, virtues_and_flaws=MAY_CAST)
    had, gave = (
        {
            str(each.season): sum(gain.xp for gain in each.gains)
            for each in seasons_before(each, plans, lambda then, _: then)
        }
        for each in (replace(context, character=usual), context)
    )
    assert tuple(had[each] - gave[each] for each in (*quiet, *lessons)) == took


@pytest.mark.usefixtures("magi")
def test_an_apprenticeship_says_what_its_master_left_undone(
    writer: SingleWriter, path: Path
) -> None:
    """Their Arts unopened, a year without a season of his, and the Arts he was below
    5 in (DE p. 270)."""
    unopened = "No season opens their Arts."

    def step(viewer: Viewer) -> StepView:
        return step_of(path, "petra", viewer, "stage_apprenticeship")

    assert [each.mark for each in step(ANA_SEES).checks if each.words == unopened] == [
        "\u2718"
    ]
    put(
        writer,
        path,
        "severinus",
        arts=arts_of(**dict.fromkeys(ARTS, 15) | {"herbam": 1}),
    )
    do(writer, plan_before(path, OPENING, teacher_id="severinus"))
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
    put(writer, path, "petra", virtues_and_flaws=(*MAY_CAST, flaw))
    assert low not in repr(step(BEA))


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("by_seasons", [True, False])
def test_arts_nobody_opened_stop_a_strict_creation(
    writer: SingleWriter, path: Path, *, strict: bool, by_seasons: bool
) -> None:
    """One whose apprenticeship was bought with points had them opened in it."""
    unopened = "No season opens their Arts."
    do(writer, SwitchRule(actor=Desk(), key="strict_creation", on=strict))
    if not by_seasons:
        start_at(writer, path, None, "petra")
    read = held_by(path, "petra")[2]
    finishing = FinishCreation(actor=SG, read=read, character_id="petra")
    if strict:
        result: Any = assert_refused_unchanged(writer, path, finishing)
    else:
        result = do(writer, finishing)
    assert (unopened in [each.words for each in result.checks]) == by_seasons
