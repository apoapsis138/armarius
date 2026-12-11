"""The covenant, manor and town rolls on the roll engine: the library
research roll and the Winter Roll count only the Conditions that last the
season, the Court Roll every one held, and a roll by someone with no
sheet takes the figures typed for them."""

from __future__ import annotations

from ars_magica_manager import manors, town_court
from ars_magica_manager.models import (
    Ability,
    Character,
    Condition,
    Modifier,
    Saga,
    SeasonPlan,
    XpAllocation,
)
from ars_magica_manager.rules import roll_engine
from ars_magica_manager.rules.roll_engine import NoSheet, RollContext
from ars_magica_manager.rules.season_work import covenants
from ars_magica_manager.rules.season_work.base import SupplementWork
from ars_magica_manager.rules.xp import ability_xp

MARSHAL = "Profession: Marshal"
LAW = "Civil and Canon Law"


def _skilled(ability: str, duration: str) -> Condition:
    return Condition(
        f"Skilled ({duration})",
        modifiers=[Modifier("ability_score_effective", amount=2, target=ability)],
        duration=duration,
    )


def _held(ability: str, *conditions: Condition) -> tuple[Saga, Character]:
    who = Character(id="u", name="Ulrich", type="grog", covenant_id="c")
    who.characteristics.intelligence = 1
    who.characteristics.communication = 2
    who.abilities = [Ability(ability, xp=ability_xp(3))]
    who.conditions = list(conditions)
    return Saga(id="s", name="S", characters=[who]), who


def test_the_winter_roll_counts_a_condition_lasting_the_season_only() -> None:
    entry: manors.Establishment = {"kind": "Stables", "quality": "Standard"}
    saga, _ = _held(MARSHAL, _skilled(MARSHAL, "Diameter"))
    assert manors.husbandry(saga, entry, {"who": "u"}).total == 1 + 3

    saga, who = _held(MARSHAL, _skilled(MARSHAL, "Year"))
    found = manors.husbandry(saga, entry, {"who": "u"})
    engine = roll_engine.run(
        manors.WINTER_SHEET, RollContext(roller=who), manors.WinterInputs(MARSHAL)
    )
    assert found.total == engine.total == 1 + 3 + 2
    assert [line.label for line in engine.lines] == ["Intelligence", MARSHAL]


def test_a_winter_roll_with_no_sheet_takes_the_specialists_figures() -> None:
    inputs = manors.WinterInputs("Profession: Falconer", intelligence=2, score=4)
    found = roll_engine.run(
        manors.WINTER_TYPED, RollContext[NoSheet](roller=NoSheet()), inputs
    )
    entry: manors.Establishment = {"kind": "Mews", "quality": "Standard"}
    shown = manors.husbandry(
        Saga(id="s", name="S"), entry, {"intelligence": 2, "score": 4}
    )
    assert found.total == shown.total == 6
    assert (shown.intelligence, shown.score, shown.bonus) == (2, 4, 0)


def test_the_court_roll_is_the_engines_and_counts_every_condition() -> None:
    saga, who = _held(LAW, _skilled(LAW, "Diameter"))
    pleaded = town_court.plea(saga, {"arguer": "u", "law": "civil", "social": 1})
    found = roll_engine.run(
        town_court.SHEET_COURT_ROLL,
        RollContext(roller=who),
        town_court.PleaInputs(LAW, social=1),
    )
    assert pleaded.total == found.total == 2 + 3 + 2 + 1
    assert pleaded.scored == roll_engine.to_terms(found)


def test_a_proxys_court_roll_takes_the_typed_figures() -> None:
    saga = Saga(id="s", name="S")
    pleaded = town_court.plea(
        saga, {"law": "civil", "communication": 1, "law_score": 4, "social": -1}
    )
    assert pleaded.arguer == "A proxy"
    assert pleaded.total == 1 + 4 - 1
    assert pleaded.scored == (
        ("Communication", 1),
        (LAW, 4),
        ("Social Virtues and Flaws", -1),
    )


def test_the_library_research_roll_counts_a_condition_lasting_the_season() -> None:
    lore = "Magic Lore"
    saga, who = _held(lore, _skilled(lore, "Diameter"), _skilled(lore, "Year"))
    plan = SeasonPlan(
        "u",
        1220,
        "Spring",
        "library_research",
        allocations=[XpAllocation(f"ability:{lore}", 0)],
    )
    result = SupplementWork()
    covenants._library_research(saga, who, plan, None, result)

    found = roll_engine.run(
        covenants.LIBRARY_RESEARCH,
        RollContext(roller=who),
        covenants.ResearchInputs(lore),
    )
    assert found.total == 1 + 3 + 2
    assert result.notes == [
        f"Research roll: Intelligence + {lore} (no library bonus) = 6 + a die, "
        "against the storyguide's Ease Factor."
    ]
