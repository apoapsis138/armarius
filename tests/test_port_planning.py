"""The Planning chapter and its forms at the port: what a sheet shows of a
character's seasons, what Plan Season asks, and what its answers change, in play
and before it.

Books cited:
- Seasons: Ars Magica Fifth Edition: Definitive Edition, p. 376
- Training, Teaching and Reading: the same, pp. 377-380
- Creation season by season: the same, p. 55
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    KeepAsIs,
    assert_refused_unchanged,
    new_saga,
    writer_on,
)
from rules_kit import wound
from season_kit import SPRING, STUDY, THEORY, planning, plans

from armarius import rules
from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    Desk,
    FinishCreation,
    Put,
    RecordsRead,
    SeasonRuling,
    Seat,
    SingleWriter,
)
from armarius.port import (
    Act,
    Asked,
    Entry,
    SectionView,
    SheetView,
    StepSeasons,
    StepView,
    character_sheet,
    character_worksheet,
)
from armarius.port.forms import (
    OUT_OF_DATE,
    ActForm,
    Answer,
    Choice,
    PreparedForm,
    prepare_next,
)
from armarius.port.plan_before import PlanBeforeForm, SeasonBySeasonForm
from armarius.port.plan_season import (
    DefaultPlanForm,
    DropSeasonForm,
    EditSeasonForm,
    PlanSeasonForm,
)
from armarius.records import (
    AbilityXp,
    Activity,
    Aura,
    Character,
    Covenant,
    CreationSpend,
    Place,
    PlanGain,
    PlanSubject,
    SagaDate,
    SeasonPlan,
    TakenEntry,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer(id="ana", role="player")
BEN = Viewer(id="ben", role="player")
BEA = Viewer(id="bea", role="storyguide")
SUMMER, AUTUMN = SeasonYear("Summer", 1220), SeasonYear("Autumn", 1220)
SPRING_AFTER = SeasonYear("Spring", 1221)
AWARENESS = PlanSubject(ability_id="ab_awareness")
BOTH = Activity(name="exposure", subjects=(THEORY, AWARENESS))

HALL = Place(
    id="hall",
    name="Keep",
    known=True,
    auras=(Aura(realm="magic", rating=3, known=True),),
)
CRYPT = Place(id="crypt", name="The Crypt")
GARDEN = Place(id="garden", name="Garden", known=True)
ORDER = Covenant(id="order", name="Durenmar", known=True, place_id="hall")
MARCUS = Character(
    id="marcus",
    name="Marcus",
    type="magus",
    owner="ana",
    known=True,
    covenant_id="order",
    virtues_and_flaws=MAY_CAST,
    abilities=(AbilityXp(id="ab_magic_theory", xp=32),),
)
GROG = Character(
    id="grog",
    name="Hugo",
    type="grog",
    known=True,
    covenant_id="order",
    abilities=(AbilityXp(id="ab_awareness", xp=15),),
)
#: Two of Ana's whom nothing tells apart but where they plan to be.
HERMITS = tuple(
    replace(MARCUS, id=each, name="Hermit", covenant_id=None)
    for each in ("here", "nowhere")
)
ELDER = replace(MARCUS, id="elder")
SMITH = replace(GROG, id="smith")
#: Done with the Winter before the saga's date.
DONE = SeasonPlan(
    id="done",
    character_id="elder",
    year=1219,
    season="Winter",
    activity=BOTH,
    place_id="crypt",
    applied=True,
    gains=(PlanGain(subject=THEORY, xp=1), PlanGain(subject=AWARENESS, xp=1)),
)
#: Done by one who can't do it again: only a magus is exposed to an Art.
NO_MORE = replace(
    DONE,
    id="no_more",
    character_id="smith",
    activity=Activity(name="exposure", subjects=(PlanSubject(art="creo"),)),
    gains=(),
)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    people = (MARCUS, GROG, *HERMITS, ELDER, SMITH)
    return new_saga(tmp_path, HALL, CRYPT, GARDEN, ORDER, *people, DONE, NO_MORE)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("ben", "player")
        yield single


def _asked(path: Path, form: ActForm, viewer: Viewer = DESKTOP) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _filled(request: Any, **given: Answer) -> dict[str, Answer]:
    """An answer to each question, every one not `given` as it starts."""
    return {each.key: each.now for each in request.asked(given).questions} | given


def _save(
    writer: SingleWriter,
    path: Path,
    form: ActForm,
    viewer: Viewer = DESKTOP,
    **given: Answer,
) -> None:
    request = _asked(path, form, viewer)
    done = writer.submit(request.command(_filled(request, **given))).result(10)
    assert isinstance(done, Applied), done


def _plan(season: SeasonYear | None = None, who: str = "marcus") -> PlanSeasonForm:
    return PlanSeasonForm(character_id=who, season=season)


def _run_from(path: Path, season: SeasonYear, who: str = "marcus") -> PlanSeasonForm:
    """What Edit goes on to for that season and the rest of its run."""
    which = _asked(path, EditSeasonForm(character_id=who, season=season))
    return which.command({"which": "rest"})


def _length(path: Path, form: ActForm) -> tuple[Choice, ...]:
    """What the form offers under For."""
    questions = _asked(path, form).asked({}).questions
    return next(each.choices for each in questions if each.key == "for")


def _is_stale(path: Path, form: ActForm) -> bool:
    with SagaReader.open(path) as saga:
        opened = prepare_next(form, saga, DESKTOP, CATALOG)
    return not isinstance(opened, PreparedForm) and opened.words == OUT_OF_DATE


def _sheet(path: Path, viewer: Viewer = DESKTOP, who: str = "marcus") -> SheetView:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, who, CATALOG)
    assert sheet is not None
    return sheet


def _section(sheet: SheetView, key: str) -> SectionView:
    return next(each for each in sheet.sections if each.key == key)


def _rows(sheet: SheetView, key: str) -> list[tuple[str, ...]]:
    return [each.cells for each in _section(sheet, key).entries]


def _this(path: Path, viewer: Viewer = DESKTOP, who: str = "marcus") -> dict[str, str]:
    """What This Season says, by its label."""
    said = _section(_sheet(path, viewer, who), "this_season").entries
    return {each.cells[0]: each.cells[1] for each in said}


def _labels(acts: tuple[Act, ...]) -> list[str]:
    return [each.label for each in acts]


def _named(asked: Asked) -> dict[str, str]:
    """What each question's field says."""
    said: dict[str, str] = {}
    for each in asked.questions:
        named = {choice.value: choice.label for choice in each.choices}
        if each.listing:
            named = {e.key: e.alone or e.cells[0] for e in each.listing.entries}
        said[each.label] = named.get(str(each.now), str(each.now))
    return said


def test_a_season_is_planned_with_exposure(writer: SingleWriter, path: Path):
    """One source a season, 2 experience in one subject or 1 in each of two."""
    request = _asked(path, _plan())
    asked = request.asked({})
    assert request.title == "Plan Season: Marcus"
    assert _named(asked) == {
        "Season": "Spring 1220 (now)",
        "Activity": "Exposure",
        "Experience in": "Magic Theory (score 3)",
        "…and in": "(one subject only)",
        "Place": "Keep (Magic 3)",
        "For": "This season only",
        "Days away": "0",
    }
    assert [e.cells for e in asked.tables[0].entries] == [
        ("Magic Theory", "+2 xp", "3 (32 xp)", "3 (34 xp)")
    ]
    assert [(f.label, f.value) for f in asked.facts] == [
        ("Work owed", "None: four seasons free")
    ]
    _save(writer, path, _plan(), second="ab_awareness")
    (made,) = plans(path)
    assert (made.year, made.season, made.activity) == (1220, "Spring", BOTH)
    assert (made.place_id, made.run_id) == ("hall", "")


def test_the_sheet_shows_their_seasons(writer: SingleWriter, path: Path):
    _save(writer, path, _plan(who="elder"))
    _save(writer, path, _plan(SUMMER, "elder"), second="ab_awareness")
    _save(writer, path, _plan(SeasonYear("Winter", 1222), "elder"))
    sheet = _sheet(path, who="elder")
    assert _section(sheet, "this_season").title == "This Season (Spring 1220)"
    assert _rows(sheet, "this_season") == [
        ("Activity", "Exposure"),
        ("Subject", "Magic Theory"),
        ("Would give", "Magic Theory +2 xp"),
        ("Place", "Keep"),
        ("Work owed", "None: a Hermetic magus has four seasons free"),
    ]
    assert _rows(sheet, "seasons_ahead") == [
        ("Summer 1220", "Exposure", "Magic Theory, Awareness", "+1 xp, +1 xp", "Keep"),
        ("Autumn 1220", "Nothing planned", "", "", "—"),
        ("Winter 1220", "Nothing planned", "", "", "—"),
        ("Winter 1222", "Exposure", "Magic Theory", "+2 xp", "Keep"),
    ]
    marks = [
        (each.cells, each.season and each.season.planned)
        for each in _section(sheet, "seasons").entries
    ]
    assert marks == [
        (("Winter 1222", "Exposure", "+2 xp"), True),
        (("Spring 1220", "Exposure", "+2 xp"), True),
        (("Summer 1220", "Exposure", "+2 xp"), True),
        (("Winter 1219", "Exposure", "+2 xp"), False),
    ]


def test_each_season_has_the_acts_open_for_it(writer: SingleWriter, path: Path):
    _save(writer, path, _plan(SUMMER))
    sheet = _sheet(path)
    this, ahead = _section(sheet, "this_season"), _section(sheet, "seasons_ahead")
    assert _labels(this.acts) == ["Plan", "Same as Last Season", "Default Plan"]
    # Nothing came before this season, and Summer came before Autumn.
    assert [bool(act.why_not) for act in this.acts] == [False, True, False]
    planned, free, *_ = ahead.entries
    assert _labels(planned.acts) == ["Edit", "Drop", "Same as Last Season"]
    assert _labels(free.acts) == ["Plan", "Same as Last Season"]
    assert not free.acts[1].why_not
    assert ahead.acts[0].form == _plan(AUTUMN)
    players = _sheet(path, ANA)
    assert _labels(_section(players, "this_season").acts) == [
        "Plan",
        "Same as Last Season",
    ]


def test_another_player_is_told_no_more_than_the_plans(
    writer: SingleWriter, path: Path
):
    """What a season would give, and what someone does by default, hang on what
    only who plays them may know."""
    _save(writer, path, _plan(SUMMER))
    for who in ("marcus", "grog"):
        sheet = _sheet(path, BEN, who)
        for key in ("this_season", "seasons_ahead", "seasons"):
            view = _section(sheet, key)
            assert not (*view.acts, *view.then, *view.entry_acts)
            assert not any(each.acts for each in view.entries)
        assert ("Activity", "Nothing planned") in _rows(sheet, "this_season")
        assert "Work owed" not in _this(path, BEN, who)
        for form in (
            _plan(who=who),
            EditSeasonForm(character_id=who, season=SUMMER),
            DropSeasonForm(character_id=who, season=SUMMER),
            DefaultPlanForm(character_id=who),
        ):
            assert _asked(path, form, BEN) is None
    row = _rows(_sheet(path, BEN), "seasons_ahead")[0]
    assert row == ("Summer 1220", "Exposure", "Magic Theory", "", "Keep")
    assert _asked(path, DefaultPlanForm(character_id="marcus"), ANA) is None


def test_a_place_the_player_does_not_know_of_reads_as_none(
    writer: SingleWriter, path: Path
):
    """A plan at a hidden Place, and one at no Place, ask the same and show the
    same; saving either leaves it where it is."""
    who = [each.id for each in HERMITS]
    for each, place in zip(who, ("crypt", "(unsaid)"), strict=True):
        _save(writer, path, _plan(SUMMER, each), place=place)
    asked = [_asked(path, _plan(SUMMER, each), ANA).asked({}) for each in who]
    assert asked[0] == asked[1]
    assert "Crypt" not in repr(asked[0])
    assert _named(asked[0])["Place"] == "Not said"
    shown = [_rows(_sheet(path, ANA, each), "seasons_ahead") for each in who]
    assert shown[0] == shown[1]
    for each, place in zip(who, ("crypt", None), strict=True):
        _save(writer, path, _plan(SUMMER, each), ANA, second="ab_awareness")
        assert [made.place_id for made in plans(path, each)] == [place]
    # Done again, it is where the form says: at their covenant, or where a plan
    # there is already has it.
    again = PlanSeasonForm(character_id="elder", season=SPRING, repeats=True)
    for place in ("Keep (Magic 3)", "Garden"):
        assert _named(_asked(path, again, ANA).asked({}))["Place"] == place
        _save(writer, path, again, ANA)
        said = _this(path, ANA, "elder")["Place"]
        assert place.startswith(said)
        _save(writer, path, _plan(SPRING, "elder"), place="garden")


def test_only_a_storyguide_is_asked_for_a_ruling(writer: SingleWriter, path: Path):
    asked = _asked(path, _plan(), ANA).asked({})
    assert "Days away" not in _named(asked)
    ruling = next(q for q in _asked(path, _plan()).asked({}).questions if q.heading)
    assert (ruling.heading, ruling.label) == ("Storyguide's Ruling", "Days away")
    wrong = _asked(path, _plan()).asked({"days_away": -30})
    assert wrong.problem
    assert not wrong.tables
    _save(writer, path, _plan(), days_away=40)
    (made,) = plans(path)
    assert made.days_away == 40
    # The player may change the plan, but neither drop it nor say less of it.
    drop = next(
        each
        for each in _section(_sheet(path, ANA), "this_season").acts
        if each.label == "Drop"
    )
    assert drop.why_not
    only = "40. Only their storyguide can drop this plan."
    assert _this(path, ANA)["Days away"] == only
    assert "Days away" not in _this(path)
    _save(writer, path, _plan(SPRING), ANA, second="ab_awareness")
    assert plans(path)[0].days_away == 40


def test_too_few_seasons_of_work_wait_for_a_ruling(
    writer: SingleWriter, path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Every activity but work takes a free season (DE p. 376)."""
    use = rules.seasons.ACTIVITIES["exposure"]

    def free(_: rules.RuleContext) -> Literal["free"]:
        return "free"

    monkeypatch.setitem(rules.seasons.ACTIVITIES, "exposure", replace(use, use=free))
    for season in (SPRING, SUMMER):
        _save(writer, path, _plan(season, "grog"))
    form = _plan(AUTUMN, "grog")
    asked = _asked(path, form).asked({})
    short = "Hugo owes 2 seasons of work in 1220, and this would leave 1."
    assert asked.problem == short
    assert asked.facts[0].problem
    assert asked.facts[0].value == "✘ One season short: see the ruling"
    tick = asked.questions[-1]
    assert (tick.label, tick.note) == ("Allow too few seasons of work", short)
    _save(writer, path, form, excused=True)
    assert [each.work_excused for each in plans(path, "grog")] == [False, False, True]
    # It stays allowed once there is work enough without it, and a day is added.
    _save(writer, path, DropSeasonForm(character_id="grog", season=SPRING))
    for days in (0, 3):
        _save(writer, path, form, days_away=days)
        assert [each.work_excused for each in plans(path, "grog")] == [False, True]
    # What was ruled of one season says nothing of those added after it, nor of
    # the rest of a run.
    longer: dict[str, Any] = {"for": "several", "times": 2, "days_away": 4}
    _save(writer, path, DropSeasonForm(character_id="grog", season=SUMMER))
    _save(writer, path, form, **longer)
    assert [each.work_excused for each in plans(path, "grog")] == [True, False]
    for said in ({"ruling": SeasonRuling(work_excused=True)}, {"times": 2}):
        ruled = planning(path, Desk(), SPRING_AFTER, who="grog", **said)
        assert isinstance(writer.submit(ruled).result(10), Applied)
    _save(writer, path, _run_from(path, SPRING_AFTER, "grog"), days_away=3)
    after = [each for each in plans(path, "grog") if each.year == 1221]
    assert [each.work_excused for each in after] == [True, False]
    assert after[0].days_away == 3


def test_a_run_is_planned_and_then_changed_from_one_season_on(
    writer: SingleWriter, path: Path
):
    given: dict[str, Any] = {"for": "several", "times": 4}
    _save(writer, path, _plan(), **given)
    assert len({each.run_id for each in plans(path)}) == 1
    edit = EditSeasonForm(character_id="marcus", season=AUTUMN)
    which = _asked(path, edit)
    assert [c.label for c in which.asked({}).questions[0].choices] == [
        "Only this one",
        "This one and the 1 after it",
    ]
    rest = which.command({"which": "rest"})
    # One of them alone stays as long as it is: a season is planned after it.
    alone = _length(path, which.command({"which": "once"}))
    assert [each.label for each in alone] == ["This season only"]
    before = _asked(path, EditSeasonForm(character_id="marcus", season=SUMMER))
    _save(writer, path, rest, second="ab_awareness")
    assert [each.activity for each in plans(path)] == [STUDY, STUDY, BOTH, BOTH]
    drop = DropSeasonForm(character_id="marcus", season=AUTUMN)
    said = [_asked(path, drop).asked({"which": each}).says for each in ("once", "rest")]
    assert ["Winter 1220" in each for each in said] == [False, True]
    _save(writer, path, drop)
    assert [each.season for each in plans(path)] == ["Spring", "Summer", "Winter"]
    # Summer alone may now go on, as no season comes right after it.
    offered = {c.label for c in _length(path, _plan(SUMMER))}
    assert "Several seasons" in offered
    # Neither answer to a question asked before the drop plans the season anew,
    # nor changes less of the run than it said.
    for asked, which_ones, stale in (
        (which, "once", True),
        (which, "rest", True),
        (before, "once", False),
        (before, "rest", True),
    ):
        assert _is_stale(path, asked.command({"which": which_ones})) == stale


def test_the_rest_of_a_run_stays_as_long_as_it_is(writer: SingleWriter, path: Path):
    given: dict[str, Any] = {"for": "until", "until": 4}
    _save(writer, path, _plan(), **given)
    asked = _asked(path, _run_from(path, SUMMER)).asked({})
    assert _named(asked)["For"] == "Until done"
    until = next(each for each in asked.questions if each.key == "until")
    assert until.note == "9 seasons to a score of 4. 8 are planned."
    given = {"for": "several", "times": 2}
    _save(writer, path, _plan(SPRING_AFTER, "elder"), **given)
    length = _length(path, _run_from(path, SPRING_AFTER, "elder"))
    assert [each.label for each in length] == ["This season and 1 after it"]


def test_until_done_says_how_far_off_it_is(writer: SingleWriter, path: Path):
    given: dict[str, Any] = {"for": "until", "until": 4}
    asked = _asked(path, _plan()).asked(given)
    until = next(each for each in asked.questions if each.key == "until")
    assert until.note == "9 seasons to a score of 4."
    _save(writer, path, _plan(), **given)
    assert [each.goal for each in plans(path)] == [4] * 9
    already = _asked(path, _run_from(path, SPRING)).asked({"until": 3})
    assert already.problem == "They have already come that far."


def test_the_same_again_is_only_offered_for_them_to_save(
    writer: SingleWriter, path: Path
):
    _save(writer, path, _plan(), second="ab_awareness", place="crypt")
    again = PlanSeasonForm(character_id="marcus", season=SUMMER, repeats=True)
    asked = _asked(path, again).asked({})
    assert _named(asked)["…and in"] == "Awareness (score 0)"
    assert _named(asked)["Place"] == "The Crypt (Mundane)"
    assert len(plans(path)) == 1
    _save(writer, path, again)
    assert plans(path)[1].activity == BOTH


def test_what_cannot_be_done_again_says_why(path: Path):
    again = PlanSeasonForm(character_id="smith", season=SPRING, repeats=True)
    asked = _asked(path, again).asked({})
    assert _named(asked)["Experience in"] == "Creo (score 0)"
    assert asked.problem
    assert not asked.tables


def test_whoever_is_incapacitated_is_told_so_of_this_season_alone(
    writer: SingleWriter, path: Path
):
    """The season can't end while that is what stops them, and they may be well
    again before a later one."""
    given: dict[str, Any] = {"for": "several", "times": 2}
    _save(writer, path, _plan(), **given)
    for who in (MARCUS, GROG):
        hurt = replace(who, wounds=(wound("Incapacitating"),))
        with SagaReader.open(path) as saga:
            hurt = replace(
                hurt, wounds=(replace(hurt.wounds[0], day_taken=saga.info().date),)
            )
        assert isinstance(writer.submit(KeepAsIs(record=hurt)).result(10), Applied)
        assert _this(path, who=who.id)["Would give"] == "✘ They are Incapacitated."
        later = _rows(_sheet(path, who=who.id), "seasons_ahead")[0]
        assert "✘" not in " ".join(later) and "xp" in later[3]
    asked = _asked(path, _plan(SPRING)).asked({})
    assert (asked.says, asked.tables) == ("They are Incapacitated.", ())


def test_an_answer_gone_stale_is_refused(writer: SingleWriter, path: Path):
    request = _asked(path, _plan())
    _save(writer, path, _plan(SUMMER))
    _save(writer, path, _plan())
    late = request.command(_filled(request))
    assert_refused_unchanged(writer, path, late, reason="stale")


def test_a_default_is_set_and_taken_back(writer: SingleWriter, path: Path):
    """Left alone, a grog is exposed to what they know best."""
    assert _this(path, who="grog") == {
        "Activity": "Default: Exposure",
        "Subject": "Awareness",
        "Would give": "+2 xp",
        "Place": "Keep",
        "Set by": "As the rules suggest",
    }
    form = DefaultPlanForm(character_id="grog")
    assert _named(_asked(path, form).asked({})) == {"Activity": "As the rules suggest"}
    _save(writer, path, form, activity="exposure", first="ab_brawl")
    said = _this(path, who="grog")
    assert (said["Subject"], said["Set by"]) == ("Brawl", "Their own default")
    _save(writer, path, form, activity="by_rule")
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "grog").record.default_plan is None
    # One who has plans has a default as well.
    form = DefaultPlanForm(character_id="elder")
    _save(writer, path, form, activity="exposure", first="ab_brawl")


def test_nobody_plans_for_the_dead_or_for_one_being_made(tmp_path: Path):
    died = SagaDate(year=1220, month=2, day=1)
    dead = replace(MARCUS, id="dead", dead_on=died, death_cause="injury")
    making = replace(MARCUS, id="making", play_state="In Creation")
    path = new_saga(tmp_path, HALL, ORDER, dead, making, info=INFO)
    for who, shown in (("dead", ["seasons"]), ("making", [])):
        sheet = _sheet(path, who=who)
        keys = {"this_season", "seasons_ahead", "seasons"}
        assert [s.key for s in sheet.sections if s.key in keys] == shown
        assert _asked(path, _plan(who=who)) is None
        assert _asked(path, DefaultPlanForm(character_id=who)) is None


JOCOSA = Character(
    id="ch",
    name="Jocosa",
    owner="ana",
    storyguide_id="bea",
    type="companion",
    play_state="In Creation",
    year_of_birth=1210,
    abilities=(AbilityXp(id="ab_brawl", xp=15),),
    creation_ledger=(
        CreationSpend(
            budget="stage_later_life", buys="abilities", target="ab_brawl", amount=15
        ),
    ),
)
#: Known to her storyguide alone.
SECRET = Character(
    id="secret",
    name="The Veiled One",
    storyguide_id="bea",
    play_state="In Play",
    abilities=(AbilityXp(id="ab_brawl", xp=75),),
)
ODO = Character(
    id="smith",
    name="Odo",
    known=True,
    storyguide_id="bea",
    play_state="In Play",
    abilities=(AbilityXp(id="ab_brawl", xp=75),),
)
ON = SeasonBySeasonForm(character_id="ch", start_age=5)
OFF = SeasonBySeasonForm(character_id="ch", start_age=None)
REDCAP = (TakenEntry(id="vf_redcap"),)
FIRST = PlanBeforeForm(character_id="ch", season=SeasonYear("Spring", 1215))
#: Training from someone typed in.
WAT = {
    "activity": "trained",
    "teacher": "(typed)",
    "teacher_name": "Old Wat, miller",
    "teacher_score": 5,
    "about:(typed)": "ab_brawl",
}


@pytest.fixture(name="early")
def early_fixture(tmp_path: Path) -> Path:
    # Nobody too badly hurt to act can teach.
    hurt = replace(ODO, id="hurt", name="Hob", wounds=(wound("Incapacitating"),))
    return new_saga(tmp_path, JOCOSA, SECRET, ODO, hurt)


@pytest.fixture(name="maker")
def maker_fixture(early: Path) -> Iterator[SingleWriter]:
    with writer_on(early) as single:
        single.admit("ana", "player")
        single.admit("bea", "storyguide")
        yield single


def _hers(early: Path, form: ActForm, viewer: Viewer = ANA) -> Any:
    with SagaReader.open(early) as saga:
        return form.request(saga, viewer, CATALOG)


def _agree(
    maker: SingleWriter,
    early: Path,
    form: ActForm,
    given: Mapping[str, Answer] | None = None,
    viewer: Viewer = ANA,
) -> None:
    """Agree to just what is asked, as the window does."""
    request = _hers(early, form, viewer)
    asked = request.asked(given or {})
    assert not asked.problem, asked.problem
    answers = {each.key: each.now for each in asked.questions}
    result = maker.submit(request.command(answers)).result(10)
    assert isinstance(result, Applied), result


def _later_life(early: Path, viewer: Viewer = ANA) -> StepView:
    with SagaReader.open(early) as saga:
        sheet = character_worksheet(saga, viewer, "ch", CATALOG)
    assert sheet
    return next(each for each in sheet.steps if each.key == "stage_later_life")


def _seasons(early: Path, viewer: Viewer = ANA) -> StepSeasons:
    made = _later_life(early, viewer).seasons
    assert made
    return made


def _row(early: Path, key: str, viewer: Viewer = ANA) -> Entry:
    listed = _seasons(early, viewer).listed
    assert listed
    return next(each for each in listed.entries if each.key == key)


def _asks(asked: Asked) -> list[str]:
    return [each.label for each in asked.questions]


def _forms(acts: tuple[Act, ...]) -> dict[str, ActForm]:
    return {act.label: act.form for act in acts}


def test_the_switch_asks_only_where_something_is_lost(maker: SingleWriter, early: Path):
    before = _later_life(early)
    assert before.table and before.meters and before.seasons
    assert not before.seasons.is_on
    assert before.seasons.switch.form == ON
    assert before.seasons.cited == "DE p. 55"

    request = _hers(early, ON)
    assert (request.title, request.confirm) == ("Plan season by season?", "Replace")
    assert request.asked({}).says == (
        "Jocosa has 15 experience spent in Later Life. Planning season by season "
        "replaces it.\nLater stages will also be calculated season by season.\n"
        "This can't be undone."
    )
    _agree(maker, early, ON)
    step = _later_life(early)
    assert step.seasons and step.seasons.is_on and step.seasons.switch.form == OFF
    assert not step.table and not step.meters and not step.facts
    assert step.seasons.span == "Age 5 in Spring 1215 to Spring 1220: 20 seasons."
    # Nothing is planned and nothing spent, so nothing is asked either way.
    assert _hers(early, OFF).asked({}).is_silent
    _agree(maker, early, OFF)
    assert _hers(early, ON).asked({}).is_silent
    _agree(maker, early, ON)

    _agree(maker, early, FIRST, WAT | {"times": 2})
    request = _hers(early, OFF)
    assert (request.title, request.confirm) == ("Drop the planned seasons?", "Drop")
    assert request.asked({}).says == (
        "Jocosa has 2 seasons planned. Going back to experience by stage drops them."
        "\nThis can't be undone."
    )


def test_a_later_start_drops_the_seasons_planned_before_it(tmp_path: Path):
    early = new_saga(
        tmp_path, replace(JOCOSA, virtues_and_flaws=REDCAP, apprenticed_at=7)
    )
    later = replace(ON, start_age=7)
    with writer_on(early) as maker:
        maker.admit("ana", "player")
        _agree(maker, early, ON)
        _agree(maker, early, FIRST, WAT | {"times": 2})
        assert _hers(early, later).asked({}).says == (
            "Jocosa has 2 earlier seasons planned. Planning from age 7 drops them."
            "\nThis can't be undone."
        )
        _agree(maker, early, later)
    with SagaReader.open(early) as saga:
        assert not saga.season_plans(character_id="ch")


def test_seasons_from_an_age_no_step_begins_at_can_be_switched_off(tmp_path: Path):
    """As when a Redcap's Virtue is taken away. They count as the step they are in."""
    early = new_saga(tmp_path, replace(JOCOSA, seasons_start_age=7))
    with writer_on(early) as maker:
        maker.admit("ana", "player")
        hers = _seasons(early)
        assert hers.is_on and hers.switch.form == OFF
        assert hers.span == "Age 7 in Spring 1217 to Spring 1220: 12 seasons."
        _agree(maker, early, OFF)
        assert not _seasons(early).is_on


def test_each_season_is_listed_under_its_year(maker: SingleWriter, early: Path):
    _agree(maker, early, ON)
    _agree(maker, early, FIRST, WAT)
    spring, year = _row(early, "Spring 1215"), _row(early, "1215")
    assert spring.cells == (
        "Spring",
        "",
        "Trained: Old Wat, miller (typed)",
        "Brawl",
        "8",
    )
    assert spring.group == year.key and not year.group
    assert year.cells[:3] == ("1215", "5", "Trained x1, Exposure x3")
    assert [*_forms(spring.acts)] == ["Edit", "Drop"]
    summer = _row(early, "Summer 1215")
    assert summer.cells[2] == "Exposure (default)"
    assert [*_forms(summer.acts)] == ["Edit"]

    drop = _forms(spring.acts)["Drop"]
    request = _hers(early, drop)
    assert (request.title, request.confirm) == ("Drop Spring 1215?", "Drop")
    assert request.asked({}).says == (
        "Training in Brawl won't be planned for Spring 1215 any more."
    )
    _agree(maker, early, drop)
    # With no Ability there is nothing to be exposed to.
    assert _row(early, "Spring 1215").cells[2:] == ("Nothing", "", "-")


def test_what_isnt_in_the_saga_is_typed(maker: SingleWriter, early: Path):
    _agree(maker, early, ON)
    book = {
        "activity": "reading",
        "book": "(typed)",
        "book_title": "Ars Minor",
        "about:(typed)": "ab_artes_liberales",
    }
    asked = _hers(early, FIRST).asked(book)
    assert asked.problem == "Reading Artes Liberales needs a language at 4."
    about = ["Activity", "Book", "Title", "Kind", "Quality", "Ability"]
    assert _asks(asked) == [*about, "Seasons in a row"]
    assert "Level" in _asks(_hers(early, FIRST).asked(book | {"book_kind": "summa"}))

    taught = _hers(early, FIRST).asked(WAT | {"activity": "taught"})
    assert {"Communication", "Teaching"} <= {*_asks(taught)}
    assert not {"Communication", "Teaching"} & {*_asks(_hers(early, FIRST).asked(WAT))}


def test_a_typed_teacher_is_kept_as_they_were_described(tmp_path: Path):
    """Nobody needs a score in Teaching to teach, or has Parma Magica unasked."""
    speaks = AbilityXp(id="ab_living_language", detail="English", xp=75)
    early = new_saga(tmp_path, replace(JOCOSA, abilities=(speaks,)))
    with writer_on(early) as maker:
        maker.admit("ana", "player")

        def said_of_them(given: Mapping[str, Answer]) -> list[Answer]:
            asked = _hers(early, FIRST).asked(given)
            assert not asked.problem, asked.problem
            now = {each.key: each.now for each in asked.questions}
            return [now["teaching"], now["parma"]]

        _agree(maker, early, ON)
        taught = WAT | {"activity": "taught"}
        assert said_of_them(taught | {"teaching": 3}) == [3, False]
        _agree(maker, early, FIRST, taught | {"teaching": 0, "parma": True})
        assert said_of_them({}) == [0, True]

        # It is called what was typed once the season is over, too.
        with SagaReader.open(early) as saga:
            read = {"ch": saga.get(Character, "ch").version} | {
                each.record.id: each.version
                for each in saga.season_plans(character_id="ch")
            }
        finish = FinishCreation(
            actor=Seat("ana"), read=RecordsRead(read), character_id="ch"
        )
        assert isinstance(maker.submit(finish).result(10), Applied)
        with SagaReader.open(early) as saga:
            sheet = character_sheet(saga, ANA, "ch", CATALOG)
        assert "Old Wat, miller (typed)" in repr(sheet)


def test_a_hidden_teacher_is_offered_to_nobody_and_told_to_no_player(
    maker: SingleWriter, early: Path
):
    """The storyguide reads the Veiled One, but plans what her player would."""
    _agree(maker, early, ON)
    for viewer in (ANA, BEA):
        asked = _hers(early, FIRST, viewer).asked({"activity": "trained"})
        (who,) = [each for each in asked.questions if each.key == "teacher"]
        assert [each.label for each in who.choices] == [
            "Not in this saga: type below",
            "Odo",
        ]
    learns = {"activity": "trained", "teacher": "smith", "about:smith": "ab_brawl"}
    _agree(maker, early, FIRST, learns)
    assert _row(early, "Spring 1215").cells[2:] == ("Trained: Odo", "Brawl", "8")

    with SagaReader.open(early) as saga:
        held = saga.get(Character, "smith")
    hides = Put(
        actor=Seat("bea"),
        read=RecordsRead({"smith": held.version}),
        record=replace(held.record, known=False),
        words="Odo was hidden.",
    )
    assert isinstance(maker.submit(hides).result(10), Applied)
    hers, theirs = (_row(early, "Spring 1215", viewer) for viewer in (ANA, BEA))
    assert hers.is_broken and _row(early, "1215").is_broken
    assert hers.cells[2:] == ("Trained", "Brawl", "-")
    assert theirs.cells[2] == "Trained: Odo"
    assert "Odo" not in repr(_later_life(early))
    assert [each.mark for each in _later_life(early).checks].count("✘") == 1
    assert _later_life(early).mark == "✘"


def test_only_a_storyguide_rules_on_a_season_before_play(
    maker: SingleWriter, early: Path
):
    """She owes two seasons of work a year, so a third to herself is ruled on."""
    _agree(maker, early, ON)
    away = WAT | {"times": 4}
    refused = _hers(early, FIRST).asked(away)
    assert refused.problem and "Allow too few seasons of work" not in _asks(refused)
    asks = _hers(early, FIRST, BEA)
    asked = asks.asked(away)
    assert asked.problem == refused.problem
    assert _asks(asked)[-1] == "Allow too few seasons of work"
    _agree(maker, early, FIRST, away | {"excused": True}, BEA)
    assert _row(early, "1215").cells[2] == "Trained x4"
