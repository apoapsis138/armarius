"""The Planning chapter and its forms at the port: what a sheet shows of a
character's seasons, what Plan Season asks, and what its answers change
(DE p. 376)."""

from __future__ import annotations

from collections.abc import Iterator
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
from armarius.commands import Applied, Desk, SeasonRuling, SingleWriter
from armarius.port import Act, Asked, SectionView, SheetView, character_sheet
from armarius.port.forms import (
    OUT_OF_DATE,
    ActForm,
    Answer,
    Choice,
    PreparedForm,
    prepare_next,
)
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
    Place,
    PlanGain,
    PlanSubject,
    SagaDate,
    SeasonPlan,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer(id="ana", role="player")
BEN = Viewer(id="ben", role="player")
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
