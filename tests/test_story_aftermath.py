"""A chapter's cast and its aftermath: the Adventure written as plans
(DE pp. 376-377), days away for a magus who keeps his lab work (p. 265),
story experience for a grog (Grogs p. 67)."""

from ars_magica_manager import (
    attention,
    commands,
    story_aftermath,
    story_chapters,
    story_lines,
)
from ars_magica_manager.adventure_subjects import ADVENTURE_SUBJECTS
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Covenant,
    CovenantDiaryEntry,
    Saga,
    SeasonPlan,
)
from ars_magica_manager.rules import activities as rules
from ars_magica_manager.seasons.plans import plan_for


def _saga() -> tuple[Saga, Covenant, CovenantDiaryEntry]:
    saga = Saga(id="s", name="Saga", current_year=1221, current_season="Summer")
    covenant = Covenant(id="c", saga_id="s", name="Fengheld", played=True)
    magus = Character(id="m", name="Aelfric", type="magus", covenant_id="c")
    magus.arts["ignem"] = ArtScore(xp=10)
    magus.abilities.append(Ability("Brawl", xp=5))
    grog = Character(id="g", name="Gus", type="grog", covenant_id="c")
    grog.abilities.append(Ability("Brawl", xp=5))
    saga.covenants = [covenant]
    saga.characters = [magus, grog]
    _story, line = story_lines.make(saga, covenant, "The Black Tower")
    return saga, covenant, line


def _run(step: object, *answers: dict) -> object:
    for values in answers:
        assert isinstance(step, commands.Form), step
        filled = {f.key: f.value for f in step.fields()}
        filled.update(values)
        problem = step.validate(filled) if step.validate else None
        assert problem is None, problem
        step = step.apply(filled)
    return step


def _take_up(saga: Saga, covenant: Covenant, story: CovenantDiaryEntry) -> object:
    found = story_lines.story_of(saga, story)
    assert found is not None
    return story_chapters.take_up(saga, found)


def test_the_cast_goes_on_to_the_adventure_as_plans_and_story_experience():
    saga, covenant, story = _saga()
    end = _run(
        _take_up(saga, covenant, story),
        {"words": "Up the tower", "went_m": True, "went_g": True, "days": 10},
        {"quality": 8},
        {ADVENTURE_SUBJECTS: [("art:ignem", 5), ("ability:Brawl", 3)]},
        {ADVENTURE_SUBJECTS: [("ability:Brawl", 5)]},
    )
    assert isinstance(end, list)
    magus, grog = saga.characters
    plan = plan_for(saga, magus, "Summer", 1221)
    assert plan is not None and plan.activity == rules.ADVENTURE
    assert plan.source_quality == 8
    assert {(a.subject, a.points) for a in plan.allocations} == {
        ("art:ignem", 5),
        ("ability:Brawl", 3),
    }
    assert grog.abilities[0].xp == 10
    [chapter] = [e for e in covenant.diary if e.category == "Chapter"]
    assert chapter.cast == ["m", "g"] and chapter.days == 10 and chapter.closed


def test_a_second_chapter_in_the_season_updates_the_adventure_never_doubles_it():
    saga, covenant, story = _saga()
    for quality, points in ((6, 4), (9, 5)):
        _run(
            _take_up(saga, covenant, story),
            {"words": "Again", "went_m": True},
            {"quality": quality},
            {ADVENTURE_SUBJECTS: [("art:ignem", points)]},
        )
    adventures = [p for p in saga.season_plans if p.activity == rules.ADVENTURE]
    [plan] = adventures
    assert plan.source_quality == 9
    assert [(a.subject, a.points) for a in plan.allocations] == [("art:ignem", 5)]


def test_a_magus_keeping_his_lab_work_has_the_days_away_added():
    saga, covenant, story = _saga()
    saga.season_plans.append(SeasonPlan("m", 1221, "Summer", "vis_study"))
    _run(
        _take_up(saga, covenant, story),
        {"words": "A short ride", "went_m": True, "days": 7},
        {"quality": 5, "take_m": story_aftermath.LAB},
    )
    plan = plan_for(saga, saga.characters[0], "Summer", 1221)
    assert plan is not None and plan.activity == "vis_study" and plan.days_away == 7


def test_more_than_five_to_one_subject_is_refused():
    values = {ADVENTURE_SUBJECTS: [("art:ignem", 6)]}
    assert story_aftermath.subject_problem(values, 8) is not None
    values = {ADVENTURE_SUBJECTS: [("art:ignem", 5), ("ability:Brawl", 5)]}
    assert "more than the Source Quality" in (
        story_aftermath.subject_problem(values, 8) or ""
    )
    assert story_aftermath.subject_problem({ADVENTURE_SUBJECTS: []}, 8) == (
        "Choose a subject and the points it gets."
    )


def test_the_adventure_goes_to_any_number_of_subjects():
    """DE p. 376: split among every Art and Ability the story used, at most
    5 to one, with no cap on how many."""
    saga, covenant, story = _saga()
    magus = saga.characters[0]
    for art in ("creo", "rego", "vim", "corpus"):
        magus.arts[art] = ArtScore()
    five = [(f"art:{a}", 2) for a in ("ignem", "creo", "rego", "vim", "corpus")]
    _run(
        _take_up(saga, covenant, story),
        {"words": "Up the tower", "went_m": True},
        {"quality": 10},
        {ADVENTURE_SUBJECTS: five},
    )
    plan = plan_for(saga, magus, "Summer", 1221)
    assert plan is not None
    assert [(a.subject, a.points) for a in plan.allocations] == five


def test_a_grog_takes_story_experience_in_any_number_of_abilities():
    saga, covenant, story = _saga()
    grog = saga.characters[1]
    names = ["Athletics", "Hunt", "Stealth", "Survival"]
    grog.abilities += [Ability(n) for n in names]
    _run(
        _take_up(saga, covenant, story),
        {"words": "Over the hill", "went_g": True},
        {"quality": 10},
        {ADVENTURE_SUBJECTS: [(f"ability:{n}", 2) for n in ["Brawl", *names]]},
    )
    assert [a.xp for a in grog.abilities] == [7, 2, 2, 2, 2]


def test_a_grogs_story_experience_escapes_the_ability_names():
    saga, covenant, story = _saga()
    grog = saga.characters[1]
    grog.abilities = [Ability("Area Lore [Tower]")]
    said = _run(
        _take_up(saga, covenant, story),
        {"words": "Down the road", "went_g": True},
        {"quality": 5},
        {ADVENTURE_SUBJECTS: [("ability:Area Lore [Tower]", 5)]},
    )
    assert isinstance(said, list)
    assert "Gus gains Area Lore \\[Tower] +5." in said


def test_a_cancelled_aftermath_leaves_the_chapter_on_needs_you():
    saga, covenant, story = _saga()
    step = _run(_take_up(saga, covenant, story), {"words": "Up", "went_m": True})
    assert isinstance(step, commands.Form)  # the aftermath, not answered
    closes = [i for i in attention.items(saga) if i.need == attention.CLOSE]
    assert len(closes) == 1 and closes[0].take_up is not None
    assert "went: Aelfric" in "\n".join(
        story_chapters.story_thread(saga, covenant, story)
    )
