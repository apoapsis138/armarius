"""The parts every total shares, as the Definitive Edition states them:
where a roll is made (its aura and regio, DE pp. 410-411, 421-422), a
Virtue's bonus to the totals it names (DE p. 79), and the stages a total
runs after its sum (DE pp. 69, 125, 214)."""

from __future__ import annotations

from fractions import Fraction

from ars_magica_manager.models import (
    Ability,
    Character,
    Covenant,
    Neighbour,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import roll_engine, scores, stages
from ars_magica_manager.rules.breakdown import Line

from .cases import Case, table


def _at_home(level: int | None) -> tuple[Saga, Character]:
    magus = Character(id="m", name="M", type="magus", covenant_id="c")
    covenant = Covenant(id="c", saga_id="s", name="Keep", aura=3, aura_realm="Faerie")
    saga = Saga(id="s", name="S", covenants=[covenant], characters=[magus])
    if level is not None:
        saga.neighbours.append(Neighbour(id="hill", name="The hill", kind="place"))
        covenant.place_id, covenant.place_level = "hill", level
    return saga, magus


WHERE_A_ROLL_IS_MADE = [
    Case(
        "the aura of the place, with its realm",
        "DE p. 411",
        None,
        (3, "Faerie", False),
    ),
    Case("on the ground is no regio", "DE p. 421", 0, (3, "Faerie", False)),
    Case("a regio's first level is a regio", "DE p. 422", 1, (3, "Faerie", True)),
    Case("a higher level is a regio", "DE p. 422", 2, (3, "Faerie", True)),
]


@table(WHERE_A_ROLL_IS_MADE)
def test_where_a_roll_is_made(case: Case) -> None:
    saga, magus = _at_home(case.inputs)
    context = roll_engine.present_context(saga, magus)
    assert (context.aura, context.aura_realm, context.in_regio) == case.expected


def _of_faerie_blood(blood: str) -> Character:
    return Character(
        id="f",
        name="F",
        type="companion",
        abilities=[Ability("Craft: Smith"), Ability("Charm"), Ability("Stealth")],
        virtues_flaws=[VirtueFlawInstance("vf_faerie_blood", {"blood": blood})],
    )


FAERIE_BLOOD = [
    Case("Dwarf Blood adds 1 to a Craft", "DE p. 79", ("dwarf", "Craft: Smith"), 1),
    Case("Dwarf Blood adds nothing to Charm", "DE p. 79", ("dwarf", "Charm"), 0),
    Case("Dwarf Blood adds nothing to stealth", "DE p. 79", ("dwarf", "Stealth"), 0),
    Case("Goblin Blood adds 1 to stealth", "DE p. 79", ("goblin", "Stealth"), 1),
    Case(
        "Goblin Blood adds nothing to a Craft",
        "DE p. 79",
        ("goblin", "Craft: Smith"),
        0,
    ),
]


@table(FAERIE_BLOOD)
def test_a_faerie_bloods_bonus(case: Case) -> None:
    blood, ability = case.inputs
    assert scores.ability_bonus(_of_faerie_blood(blood), ability)[0] == case.expected


def _halved(label: str) -> Line:
    return Line(label, multiplier=0.5)


FACTORS = [
    Case(
        "an amount added to the whole total multiplies by nothing",
        "DE p. 214",
        [stages.add(Line("Life Boost", amount=3)), stages.halve(_halved("Deficiency"))],
        (Fraction(1, 2),),
    ),
    Case(
        "a ceiling multiplies by nothing",
        "DE p. 125",
        [stages.halve(_halved("Deficiency")), stages.cap("Ceiling", 4)],
        (Fraction(1, 2),),
    ),
]


@table(FACTORS)
def test_what_a_totals_stages_multiplied_by(case: Case) -> None:
    assert stages.finish(15, case.inputs).factors() == case.expected


SHOWN_TOTALS = [
    Case(
        "a halved total is rounded down to a whole number",
        "DE pp. 6, 125",
        [stages.halve(_halved("Deficiency"))],
        "7",
    ),
    Case(
        "an increased total is rounded up to a whole number",
        "DE pp. 6, 69",
        [stages.increase(Line("Affinity", multiplier=1.5))],
        "23",
    ),
    Case("a total with no stages is its sum", "DE p. 6", [], "15"),
]


@table(SHOWN_TOTALS)
def test_how_a_finished_total_is_shown(case: Case) -> None:
    assert str(stages.finish(15, case.inputs).total) == case.expected


MULTIPLIER_LINES = [
    Case("below one halves", "DE p. 125", 0.5, [stages.HALVE]),
    Case("above one increases", "DE p. 69", 1.5, [stages.INCREASE]),
    Case("one neither halves nor increases", "DE pp. 69, 125", 1, []),
]


def test_a_cap_with_no_ceiling_leaves_the_total() -> None:
    assert stages.finish(15, [stages.Stage(stages.CAP, ())]).total == 15


@table(MULTIPLIER_LINES)
def test_the_stage_a_multiplier_line_makes(case: Case) -> None:
    found = stages.from_lines([Line("x", multiplier=case.inputs)])
    assert [stage.name for stage in found] == case.expected
