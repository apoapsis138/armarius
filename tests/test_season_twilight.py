"""Wizard's Twilight, asked after Advance Time plays the season: the
Warping of a laboratory Disaster (everyone in the lab), a botch studying
vis, or a stabilized Discovery is added as the season plays, and each
magus it takes to the edge of Twilight is asked once the season is
played, in one form, a row each, Resist or Enter, starting on Resist;
closing resists for everyone. Entering willingly makes no roll to avoid
it, and before a Disaster's other effects it spares them its wounds.
Ars Magica Definitive Edition pp. 228 (Twilight), 275 (the Disaster
table; Errata p. 31)."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import commands, seasons, warping_response
from ars_magica_manager.forms import advance, downtime
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Breakthrough,
    Character,
    Characteristics,
    Covenant,
    Laboratory,
    Saga,
    SeasonPlan,
    Spell,
    XpAllocation,
)
from ars_magica_manager.rules import activities, experiment, lab_seasons, warping
from ars_magica_manager.rules import laboratory_seasons as ls
from ars_magica_manager.rules.xp import ability_xp, art_xp
from ars_magica_manager.seasons import twilight_held

TITLE = warping_response.ROLL


class _Dice(random.Random):
    """The faces given, then 5s."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args: Any, **kwargs: Any) -> int:
        return self.faces.pop(0) if self.faces else 5


def _saga() -> Saga:
    """Tiberius invents Bolt in an unsafe laboratory (Safety -3): a simple
    die of 1 is an accident, three botch dice (DE p. 288)."""
    covenant = Covenant(id="cov", saga_id="s", name="Keep")
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="cov")
    magus.characteristics = Characteristics(intelligence=2)
    magus.abilities = [Ability("Magic Theory", xp=ability_xp(6))]
    magus.arts = {"creo": ArtScore(xp=art_xp(10)), "ignem": ArtScore(xp=art_xp(10))}
    magus.assigned_lab_id = "lab"
    lab = Laboratory(id="lab", covenant_id="cov", name="Tower", owner_id="m")
    lab.characteristics.safety = -3
    saga = Saga(
        id="s", name="S", covenants=[covenant], characters=[magus], laboratories=[lab]
    )
    saga.spells = [Spell("bolt", "Bolt", "Creo", "Ignem", level=10)]
    seasons.set_plan(
        saga,
        SeasonPlan(
            "m", 1220, "Spring", lab_seasons.INVENT, lab_id="lab", spell_id="bolt"
        ),
    )
    return saga


#: A simple die of 1 and two zeroes on the three botch dice: two Warping
#: Points for everyone in the lab.
TWO_ZEROES = (1, 0, 0, 5)


def _advance(
    saga: Saga,
    faces: tuple[int, ...],
    *answers: Any,
    downtime_to: str = "",
) -> tuple[list[commands.Question], object]:
    """Advance Time (or Run Downtime to the season `downtime_to`, this
    year), answered Yes, then each Wizard's Twilight form with `answers`
    in turn (a dict of values, CANCELLED to close it, or a callable given
    the fields that returns the values); every other question as it
    comes. The questions asked, and the end."""
    dice = _Dice(*faces)
    queue = list(answers)
    seen: list[commands.Question] = []

    def ask(question: commands.Question) -> Any:
        seen.append(question)
        if isinstance(question, commands.Form):
            fields = question.fields()
            values = {f.key: f.value for f in fields if f.kind != "info"}
            if question.title == downtime.TITLE:
                return values | {"season": downtime_to, "year": saga.current_year}
            if question.title == TITLE:
                answer: Any = queue.pop(0)
                if callable(answer):
                    answer = answer(fields)
                if isinstance(answer, commands.Cancelled):
                    return answer
                return values | answer
            return values
        return True

    start = (
        downtime.downtime_form(saga, rng=lambda: dice)
        if downtime_to
        else advance.advance_season(saga, rng=lambda: dice)
    )
    outcome: object = commands.drive(start, ask)
    while isinstance(outcome, commands.Then):
        outcome = commands.drive(outcome.step, ask)
    assert isinstance(outcome, commands.Finished)
    return seen, outcome.end


def _asked(seen: list[commands.Question]) -> list[commands.Form]:
    return [q for q in seen if isinstance(q, commands.Form) and q.title == TITLE]


def test_a_lab_botch_asks_after_the_season_with_the_points_added():
    saga = _saga()
    magus = saga.characters[0]
    found: dict[str, Any] = {}

    def look(_fields: Any) -> dict[str, Any]:
        found["season"] = saga.current_season
        found["points"] = warping.total_points(magus)
        found["diary"] = [e.name for e in magus.diary]
        return {}

    seen, end = _advance(saga, TWO_ZEROES, look)
    assert len(_asked(seen)) == 1
    assert isinstance(end, advance.Played)
    # Asked once the season's plans are played, before the rest of it:
    # the date not yet moved on (nothing kept), the points added, and
    # Twilight not yet rolled.
    assert found["season"] == "Spring"
    assert found["points"] == 2
    assert "Wizard's Twilight" not in found["diary"]
    answers = [f for f in _asked(seen)[0].fields() if f.key.startswith("answer_")]
    assert [(f.label, f.value) for f in answers] == [
        ("Tiberius", warping_response.RESIST)
    ]


def _twilight_notes(magus: Character) -> str:
    """What the Warping's Diary entry says, its answer included."""
    return " ".join(e.details for e in magus.diary if e.activity == "Aging")


def test_entering_willingly_skips_the_roll_to_avoid_it():
    saga = _saga()
    _, end = _advance(saga, TWO_ZEROES, {"answer_0": warping_response.ENTER})
    notes = _twilight_notes(saga.characters[0])
    assert "The magus chooses to enter Twilight." in notes
    assert "Avoiding Twilight" not in notes
    assert isinstance(end, advance.Played)
    assert "Tiberius: The magus chooses to enter Twilight." in end.message
    # Dated from the season the points came, though answered after it.
    [entry] = [e for e in saga.characters[0].diary if e.name == "Wizard's Twilight"]
    assert (entry.season, entry.year) == ("Spring", 1220)


def test_closing_the_form_resists_for_everyone():
    saga = _saga()
    _advance(saga, TWO_ZEROES, commands.CANCELLED)
    notes = _twilight_notes(saga.characters[0])
    assert "Avoiding Twilight" in notes
    assert "chooses to enter" not in notes


def _helping(saga: Saga, helper: Character) -> None:
    """`helper` assists Tiberius this season, in the laboratory."""
    saga.characters.append(helper)
    seasons.set_plan(
        saga, SeasonPlan(helper.id, 1220, "Spring", ls.ASSIST, teacher_id="m")
    )


def test_every_magus_in_the_lab_has_a_row_and_a_mundane_helper_none():
    saga = _saga()
    livia = Character(id="l", name="Livia", type="magus", covenant_id="cov")
    livia.abilities = [Ability("Magic Theory", xp=ability_xp(3))]
    marcus = Character(id="g", name="Marcus", type="companion", covenant_id="cov")
    _helping(saga, livia)
    _helping(saga, marcus)
    seen, _ = _advance(saga, TWO_ZEROES, {})
    [form] = _asked(seen)
    rows = [f.label for f in form.fields() if f.key.startswith("answer_")]
    assert rows == ["Tiberius", "Livia"]
    # Points for everyone in the lab; Twilight only for those opened to
    # the Arts (DE p. 275).
    assert warping.total_points(marcus) == 2
    assert "Avoiding Twilight" not in _twilight_notes(marcus)


def _strix(saga: Saga) -> Character:
    """Nox, a strix helping in the lab: Vituperation, not Twilight."""
    nox = Character(id="n", name="Nox", type="magus", covenant_id="cov")
    nox.abilities = [Ability("Magic Theory", xp=ability_xp(3))]
    nox.traditions = ["trad_strigae"]
    _helping(saga, nox)
    return nox


def test_an_infernalist_in_the_lab_is_asked_about_vituperation():
    """An infernalist may accept Vituperation without the roll (RoP: The
    Infernal p. 95): their row says so."""
    saga = _saga()
    nox = _strix(saga)
    seen, _ = _advance(saga, TWO_ZEROES, {"answer_1": warping_response.ENTER})
    [form] = _asked(seen)
    rows = {f.label: f for f in form.fields() if f.key.startswith("answer_")}
    assert list(rows) == ["Tiberius", "Nox"]
    assert [label for label, _ in rows["Nox"].options] == [
        "Resist: roll to avoid Vituperation",
        "Accept Vituperation without the roll",
    ]
    assert "accepts Vituperation without the roll" in _twilight_notes(nox)


def test_an_infernalist_who_accepts_vituperation_takes_the_disaster_s_wounds():
    """Only magi who choose not to resist Twilight escape a Disaster's
    personal damage (DE p. 275; Errata p. 31)."""
    saga = _four_zeroes()
    nox = _strix(saga)
    seen, _ = _advance(saga, (1, 0, 0, 0, 0, 5), {"answer_1": warping_response.ENTER})
    [form] = _asked(seen)
    rows = [f for f in form.fields() if f.key == "_held_1"]
    assert warping_response.SPARES_WOUNDS not in str(rows[0].value)
    assert nox.wounds.states  # dealt as the Disaster played
    assert "takes none of its wounds" not in _twilight_notes(nox)


def _four_zeroes() -> Saga:
    saga = _saga()
    saga.laboratories[0].characteristics.safety = -5
    return saga


def test_entering_before_a_disaster_spares_its_wounds():
    saga = _four_zeroes()
    seen, _ = _advance(saga, (1, 0, 0, 0, 0, 5), {"answer_0": warping_response.ENTER})
    magus = saga.characters[0]
    [form] = _asked(seen)
    assert warping_response.SPARES_WOUNDS in " ".join(
        str(f.value) for f in form.fields()
    )
    assert magus.wounds.heavy == 0
    assert "takes none of its wounds" in _twilight_notes(magus)
    # The season's lines don't say everyone was wounded.
    said = " ".join(e.details for e in [*magus.diary, *saga.laboratories[0].diary])
    assert "Two Heavy Wounds for everyone in the lab." not in said
    assert "Tiberius takes none if they enter Twilight willingly" in said


def test_the_disaster_s_wound_line_names_only_those_entering_may_spare():
    """A mundane helper and a strix take the wounds whatever is answered
    (DE p. 275; Errata p. 31): the line names Tiberius alone."""
    saga = _four_zeroes()
    _helping(saga, Character(id="g", name="Marcus", type="companion"))
    _strix(saga)
    _advance(saga, (1, 0, 0, 0, 0, 5), {})
    said = " ".join(
        e.details for e in [*saga.characters[0].diary, *saga.laboratories[0].diary]
    )
    assert "Two Heavy Wounds for everyone in the lab" in said
    assert "unless they enter Twilight willingly" not in said
    assert "Tiberius takes none if they enter Twilight willingly" in said


def test_resisting_a_disaster_takes_its_wounds():
    saga = _four_zeroes()
    _advance(saga, (1, 0, 0, 0, 0, 5), {})
    # Dealt on the answer, before the season's Recovery, which tends them.
    assert saga.characters[0].wounds.states
    said = " ".join(
        e.details for e in [*saga.characters[0].diary, *saga.laboratories[0].diary]
    )
    assert "Two Heavy Wounds" in said


def test_a_vis_study_botch_asks_too():
    saga = _saga()
    saga.season_plans.clear()
    magus = saga.characters[0]
    magus.raw_vis = {"creo": 3}
    # Creo 10: two pawns, so two botch dice; the die and both botch dice 0.
    seasons.set_plan(
        saga,
        SeasonPlan(
            "m",
            1220,
            "Spring",
            activities.VIS_STUDY,
            [XpAllocation("art:Creo")],
            vis_from="character",
        ),
    )
    seen, _ = _advance(saga, (0, 0, 0), {"answer_0": warping_response.ENTER})
    [form] = _asked(seen)
    assert "from a botch (" in " ".join(str(f.value) for f in form.fields())
    assert "The magus chooses to enter Twilight." in _twilight_notes(magus)


def test_stabilizing_a_discovery_asks_too():
    saga = _saga()
    saga.season_plans.clear()
    magus = saga.characters[0]
    magus.breakthroughs = [
        Breakthrough(
            "Ignem",
            pending_magnitude=4,
            discovery_lab_total=30,
            discovery_technique="Creo",
            discovery_form="Ignem",
        )
    ]
    seasons.plan_lab_work(
        saga,
        SeasonPlan(
            "m", 1220, "Spring", experiment.STABILIZE, lab_id="lab", research="Ignem"
        ),
    )
    # Chart 3 + 0: nothing; Warping 4 - simple die 1 = 3 (DE p. 228).
    seen, _ = _advance(saga, (3, 1, 9, 0), {})
    [form] = _asked(seen)
    assert "from stabilizing a Discovery toward Ignem" in " ".join(
        str(f.value) for f in form.fields()
    )


def test_a_downtime_run_asks_and_runs_on_once_it_is_closed():
    saga = _saga()
    seen, end = _advance(saga, TWO_ZEROES, commands.CANCELLED, downtime_to="Autumn")
    assert len(_asked(seen)) == 1
    assert (saga.current_season, saga.current_year) == ("Autumn", 1220)
    assert isinstance(end, list)
    assert "Downtime: 2 seasons played" in " ".join(str(line) for line in end)
    assert "Avoiding Twilight" in _twilight_notes(saga.characters[0])


def test_a_downtime_run_s_summary_tells_each_twilight_answer():
    saga = _saga()
    _, end = _advance(
        saga, TWO_ZEROES, {"answer_0": warping_response.ENTER}, downtime_to="Autumn"
    )
    assert isinstance(end, list)
    said = " ".join(str(line) for line in end)
    assert "Spring 1220: Tiberius: The magus chooses to enter Twilight." in said


def test_a_downtime_run_keeps_what_a_step_told():
    """A step's dice line or refusal (commands.Then's `told`) still shows
    when the step comes in a Downtime run."""
    saga = _saga()
    run = downtime.Run(saga, 0, advance.Deferring(lambda: random.Random(0)), {})
    step = commands.Form("Asked", list, lambda _values: [])
    wrapped = downtime._wrap(commands.Then(step, told=("Rolled 7.",)), run)
    assert isinstance(wrapped, commands.Then)
    assert wrapped.told == ("Rolled 7.",)


def test_one_zero_asks_nothing():
    saga = _saga()
    seen, end = _advance(saga, (1, 0, 5, 5))
    assert _asked(seen) == []
    assert isinstance(end, advance.Played)


#: Two zeroes in the lab, then, entering willingly at Warping Score 8, a
#: Twilight not comprehended (Intelligence 2 + 2 against 8 + 9) that
#: lasts as long as Warping Score 8 makes it (DE p. 229).
LONG_TWILIGHT = (1, 0, 0, 5, 3, 2, 9)


def _watching(monkeypatch: Any, name: str, look: Any) -> None:
    """Call `look` whenever the season's step `name` runs, then the step."""
    from ars_magica_manager.seasons import advance as season_advance

    step = getattr(season_advance, name)

    def watched(*args: Any, **kwargs: Any) -> Any:
        look()
        return step(*args, **kwargs)

    monkeypatch.setattr(season_advance, name, watched)


def test_the_rest_of_the_season_waits_for_the_answer(monkeypatch: Any):
    """A willing entrant's Twilight is set before the season's work is
    worked out again, and a resisted Disaster's wounds are dealt before
    the season's Recovery rolls: the rest of the season plays after the
    answer."""
    saga = _four_zeroes()
    magus = saga.characters[0]
    seen: dict[str, Any] = {}
    _watching(
        monkeypatch,
        "reforecast",
        lambda: seen.setdefault("twilight", magus.aging.twilight_until),
    )
    _watching(
        monkeypatch,
        "season_healing",
        lambda: seen.setdefault("heavy", magus.wounds.heavy),
    )
    _advance(saga, (1, 0, 0, 0, 0, 5), {})
    assert seen["heavy"] == 2  # resisted: the wounds, then Recovery


def test_a_willing_entrant_s_twilight_is_set_before_the_forecast(monkeypatch: Any):
    saga = _saga()
    magus = saga.characters[0]
    magus.aging.warping_score = 8
    seen: dict[str, Any] = {}
    _watching(
        monkeypatch,
        "reforecast",
        lambda: seen.setdefault("twilight", magus.aging.twilight_until),
    )
    _advance(saga, LONG_TWILIGHT, {"answer_0": warping_response.ENTER})
    assert magus.aging.twilight_until
    assert seen["twilight"] == magus.aging.twilight_until


def test_a_long_twilight_spares_that_winter_s_aging(monkeypatch: Any):
    """Aging is not rolled for a magus in Twilight through Winter (DE p.
    229): their answer comes before the year's aging."""
    saga = _saga()
    saga.current_season = "Winter"
    saga.season_plans[0].season = "Winter"
    magus = saga.characters[0]
    magus.aging.warping_score = 8
    seen: dict[str, Any] = {}
    _watching(
        monkeypatch,
        "year_end_aging",
        lambda: seen.setdefault("twilight", magus.aging.twilight_until),
    )
    _advance(saga, LONG_TWILIGHT, {"answer_0": warping_response.ENTER})
    assert seen["twilight"] == magus.aging.twilight_until != ""


def test_the_question_is_asked_before_anything_is_kept():
    """Closing the app at the question leaves the season unplayed: the
    question is a plain step, not one that keeps the saga first."""
    saga = _saga()
    steps: list[object] = []
    dice = _Dice(*TWO_ZEROES)

    def ask(question: commands.Question) -> Any:
        if isinstance(question, commands.Form) and question.title == TITLE:
            return commands.CANCELLED
        if isinstance(question, commands.Form):
            return {f.key: f.value for f in question.fields() if f.kind != "info"}
        return True

    outcome: object = commands.drive(
        advance.advance_season(saga, rng=lambda: dice), ask
    )
    while isinstance(outcome, commands.Then):
        steps.append(outcome.step)
        assert not (
            isinstance(outcome.step, commands.Form) and outcome.step.title == TITLE
        )
        outcome = commands.drive(outcome.step, ask)
    assert saga.current_season == "Summer"


def test_a_disasters_wounds_with_no_twilight_held_land_at_once():
    """Another answer held, or none, spares no wounds (DE p. 275)."""
    magus = Character(id="flavia", name="Flavia", type="magus")
    magus.wounds.heavy = 1
    twilight_held.wound(magus, None, heavy=2, incapacitated=True)
    assert (magus.wounds.heavy, magus.wounds.incapacitated) == (3, True)
