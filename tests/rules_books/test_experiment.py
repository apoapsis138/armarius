"""Experimentation, the Extraordinary Results Chart, lab accidents and
insight, against the books. Dice faces are scripted: a stress die's face
of 0 rolls the botch dice that follow it."""

from typing import Any

from ars_magica_manager.models import ArtScore
from ars_magica_manager.rules import experiment

from .cases import Case, Dice, magus, table


def chart(
    faces: list[int], risk: int = 0, aura: int = 0, **kw: Any
) -> experiment.Extraordinary:
    """The chart rolled with these faces, for a Creo experiment."""
    return experiment.chart(Dice(faces), risk, aura, "Creo", **kw)


RISK = [
    Case(f"Magic Theory {theory} allows a risk of {risk}", "DE p. 278", theory, risk)
    for theory, risk in ((4, 1), (5, 1), (6, 2), (11, 3), (20, 3))
]


@table(RISK)
def test_the_most_risk_seeking_a_discovery(case: Case) -> None:
    assert experiment.max_risk(case.inputs) == case.expected


def test_breakthrough_targets() -> None:
    """DE p. 277."""
    assert experiment.KINDS == {"Minor": 30, "Major": 45, "Hermetic": 60}


def test_the_experiment_is_a_stress_die_plus_risk() -> None:
    """DE p. 274: a die of 5 and risk 2 reads 7 on the chart."""
    result = chart([5], risk=2)
    assert (result.die, result.results[0][:2]) == (5, "7:")


def test_a_botch_is_a_disaster() -> None:
    """DE p. 275."""
    result = chart([0, 0])
    assert (result.wasted, result.zeroes) == (True, 1)


CHART = [
    Case(f"{roll} is {what}", "DE p. 275", (face, risk), f"{roll}: {what}")
    for face, risk, roll, what in (
        (4, 0, 4, "no extraordinary effects"),
        (5, 0, 5, "a side effect"),
        (6, 0, 6, "a side effect"),
        (7, 0, 7, "no benefit"),
        (8, 0, 8, "complete failure"),
        (9, 0, 9, "a special result or story event"),
        (9, 1, 10, "a Discovery"),
        (9, 2, 11, "a modified effect"),
        (9, 3, 12, "roll twice more"),
    )
]


@table(CHART)
def test_extraordinary_results_chart(case: Case) -> None:
    face, risk = case.inputs
    assert chart([face], risk=risk).results[0].startswith(case.expected)


FAILURE = [
    Case(
        "A complete failure's simple die of 0 destroys the item", "DE p. 276", 0, True
    ),
    Case("Another simple die leaves it", "DE p. 276", 3, False),
]


@table(FAILURE)
def test_complete_failure_destroys_on_a_zero(case: Case) -> None:
    assert experiment.destroys(chart([8, case.inputs])) == case.expected


SIDE_EFFECTS = [
    Case(f"Side effect {die} is a {what}", "DE p. 276", die, what)
    for die, what in (
        (1, "sigil greatly exaggerated"),
        (2, "minor flaw"),
        (3, "minor flaw"),
        (4, "minor side effect"),
        (5, "minor side effect"),
        (6, "minor side benefit"),
        (7, "major flaw"),
        (8, "major side effect"),
        (9, "major side benefit"),
        (10, "fatal flaw"),
    )
]


@table(SIDE_EFFECTS)
def test_side_effects(case: Case) -> None:
    result = chart([5, case.inputs % 10])
    assert result.effects[0].result == case.expected


MODIFIED = [
    Case(f"Modified effect {roll} is {what[:20]}", "DE p. 277", roll, what)
    for roll, what in (
        (3, experiment.MODIFIED[0][1]),
        (4, experiment.MODIFIED[1][1]),
        (6, experiment.MODIFIED[1][1]),
        (7, experiment.MODIFIED[2][1]),
        (8, experiment.MODIFIED[2][1]),
        (9, experiment.MODIFIED[3][1]),
        (10, experiment.MODIFIED[3][1]),
        (11, experiment.CHANGED_COMPLETELY),
    )
]


@table(MODIFIED)
def test_modified_effects(case: Case) -> None:
    assert experiment.modified_result(case.inputs) == case.expected


def test_the_modified_effect_die_adds_the_risk() -> None:
    """DE p. 277: risk 2, a die of 9 reads 11 on the chart, then a simple
    die of 7 + 2 reads 9."""
    result = chart([9, 7], risk=2)
    assert result.effects[0].result == "actual effect modified"


DISCOVERY = [
    Case(f"Discovery {roll} gives {gain}", "DE p. 276", roll, gain)
    for roll, gain in (
        (3, ("ability:Magic Theory", 15)),
        (4, ("ability:Magic Theory", 15)),
        (5, ("ability:Magic Theory", 15)),
        (6, ("ability:Magic Theory", 15)),
        (7, ("art:Creo", 3)),
        (8, ("art:Creo", 3)),
    )
]


@table(DISCOVERY)
def test_discovery_table(case: Case) -> None:
    gain, _ = experiment.discovery_gain(case.inputs, None, "Creo")
    assert gain == case.expected


def test_a_discovery_of_five_or_six_goes_to_an_ability() -> None:
    """DE p. 276: 15 xp in an Ability related to the experiment."""
    gain, _ = experiment.discovery_gain(5, None, "Creo", "Philosophiae")
    assert gain == ("ability:Philosophiae", 15)


def test_a_discovery_of_ten_rolls_twice_more() -> None:
    """DE p. 276: risk 1, a die of 9 is a Discovery; its die of 9 + 1 rolls
    twice more, 2 + 1 and 3 + 1, each 15 xp in Magic Theory."""
    result = chart([9, 9, 2, 3], risk=1)
    assert result.xp == [("ability:Magic Theory", 15)] * 2


NEXT_SCORE = [
    Case("An Art is raised to its next score", "DE p. 276", 10, 5),
    Case("An Art 1 xp short gains 3 xp", "DE p. 276", 14, 3),
]


@table(NEXT_SCORE)
def test_an_art_to_its_next_score(case: Case) -> None:
    """Creo 4 is 10 xp, Creo 5 is 15."""
    worker = magus()
    worker.arts["creo"] = ArtScore(xp=case.inputs)
    gain, _ = experiment.discovery_gain(9, worker, "Creo")
    assert gain == ("art:Creo", case.expected)


DISASTER = [
    Case(f"A Disaster of {zeroes}: {what}", "DE p. 275", zeroes, expected)
    for zeroes, what, expected in (
        (1, "Warping, the season wasted", (False, "", False, False)),
        (2, "the creation destroyed", (True, "", False, False)),
        (3, "the lab Damaged", (True, "labvf_damaged", False, False)),
        (4, "an explosion wrecks the lab", (True, "labvf_wrecked", True, False)),
        (5, "the storyguide's choice", (True, "labvf_wrecked", True, True)),
    )
]


@table(DISASTER)
def test_disasters(case: Case) -> None:
    """Risk 3 and aura 1 give five botch dice."""
    zeroes = case.inputs
    result = chart([0, *[0] * zeroes, *[5] * (5 - zeroes)], risk=3, aura=1)
    text = " ".join(result.results)
    assert result.wasted and f"{zeroes} Warping Point" in text
    assert (
        experiment.destroys(result),
        result.lab_flaw,
        "two Heavy Wounds" in text,
        result.zeroes >= experiment.DISASTER_CHOICE,
    ) == case.expected


TWO_DICE = [
    Case(
        "Exciting Experimentation rolls twice",
        "DE p. 124",
        "vf_exciting_experimentation",
        True,
    ),
    Case("Creative Block rolls twice", "DE p. 127", "vf_creative_block", True),
]


@table(TWO_DICE)
def test_two_dice_on_the_chart(case: Case) -> None:
    result = chart([4, 4], character=magus(case.inputs))
    assert (result.other is not None) == case.expected


SEEKING = [
    Case("A roll within the risk may move to 10", "DE p. 278", 7, 1),
    Case("A roll beyond the risk may not", "DE p. 278", 5, None),
    Case("A complete failure gains nothing by moving", "DE p. 278", 6, None),
]


@table(SEEKING)
def test_moving_onto_a_discovery(case: Case) -> None:
    """Risk 2 (Apoapsis 2026-12-09: no move from a Complete Failure)."""
    result = chart([case.inputs], risk=2, seeking=True)
    assert result.discovery_shift == case.expected


ACCIDENT_DICE = [
    Case("Safety -3 gives 3 accident dice", "DE p. 288", -3, 3),
    Case("Accident dice are at least 1", "DE p. 288", 0, 1),
]


@table(ACCIDENT_DICE)
def test_accident_dice(case: Case) -> None:
    assert experiment.accident_dice(None, case.inputs) == case.expected


UNSAFE = [
    Case(
        "A die at most the negative Safety, and a zero: an accident",
        "DE p. 288",
        [2, 0, 5],
        1,
    ),
    Case("A die above it: no accident", "DE p. 288", [3], 0),
    Case("No zero on the botch dice: no accident", "DE p. 288", [2, 5, 5], 0),
]


@table(UNSAFE)
def test_an_unsafe_laboratory(case: Case) -> None:
    found = experiment.lab_hazards(Dice(case.inputs), None, -2, 0)
    assert (found.zeroes if found else 0) == case.expected


WARPING = [
    Case(
        "An even die under Warping: a modified effect", "DE p. 289", [2, 5], "modified"
    ),
    Case("An odd die under Warping: a side effect", "DE p. 289", [1, 5], "side"),
    Case("A die above Warping: nothing", "DE p. 289", [4], None),
]


@table(WARPING)
def test_a_warping_laboratory(case: Case) -> None:
    found = experiment.lab_hazards(Dice(case.inputs), None, 0, 3)
    assert (found.effects[0].kind if found else None) == case.expected


INSIGHT = [
    Case(
        "Intelligence + Magic Theory + die of 18 is an insight",
        "DE p. 280",
        ([9], ()),
        True,
    ),
    Case("17 is not", "DE p. 280", ([8], ()), False),
    Case("Inventive Genius adds 3", "DE p. 280", ([6], ("vf_inventive_genius",)), True),
    Case("A botch is a false insight", "DE p. 280", ([0, 0], ()), False),
]


@table(INSIGHT)
def test_insight(case: Case) -> None:
    """Intelligence 3, Magic Theory 6."""
    faces, virtues = case.inputs
    found, _ = experiment.insight_roll(magus(*virtues, intelligence=3), Dice(faces), 6)
    assert found == case.expected
