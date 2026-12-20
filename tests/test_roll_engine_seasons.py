"""The year's and the season's rolls on the roll engine: aging and study
count the Conditions that last the season, none shorter, a recovery roll
those that hold the wound's interval, and each shows the same total
wherever it is shown."""

from __future__ import annotations

import random

from ars_magica_manager.models import (
    Ability,
    Character,
    Condition,
    Modifier,
    Saga,
    Wounds,
    WoundState,
)
from ars_magica_manager.rules import aging, recovery, roll_engine, study
from ars_magica_manager.rules.roll_engine import RollContext
from ars_magica_manager.rules.xp import ability_xp


class Scripted(random.Random):
    """A d10 that throws the faces given, in order (then 5s)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def _wounded_with_a_medic(medic_condition: Condition) -> tuple[Saga, Character]:
    patient = Character(id="p", name="Ulrich", type="grog", covenant_id="c")
    patient.characteristics.stamina = 1
    patient.wounds = Wounds(medium=1)
    medic = Character(id="d", name="Agnes", type="companion", covenant_id="c")
    medic.abilities = [Ability("Medicine", xp=ability_xp(3))]
    medic.conditions.append(medic_condition)
    return Saga(id="s", name="S", characters=[patient, medic]), patient


def _skilled(duration: str) -> Condition:
    return Condition(
        f"Skilled ({duration})",
        modifiers=[
            Modifier("ability_score_effective", amount=2, target="Medicine"),
        ],
        duration=duration,
    )


def test_a_medics_year_condition_counts_in_recovery_and_a_diameter_not() -> None:
    sick = WoundState("medium", "disease")
    saga, patient = _wounded_with_a_medic(_skilled("Diameter"))
    assert recovery.total(saga, patient, sick).total == 1 + 3

    saga, patient = _wounded_with_a_medic(_skilled("Year"))
    found = recovery.total(saga, patient, sick)
    assert found.total == 1 + 3 + 2
    assert (
        found.total
        == roll_engine.run(
            recovery.RECOVERY,
            RollContext(roller=patient, saga=saga),
            recovery.RecoveryInputs(sick, recovery.interval_days("medium")),
        ).total
    )


def test_a_medics_condition_counts_when_it_holds_the_wounds_interval() -> None:
    # A Moon reaches past a Light Wound's week, as the patient's own
    # Conditions on the same roll do.
    light = WoundState("light", "disease")
    saga, patient = _wounded_with_a_medic(_skilled("Moon"))
    patient.wounds = Wounds(light=1)

    assert recovery.interval_days("light") <= 14
    assert recovery.total(saga, patient, light).total == 1 + 3 + 2

    medium = WoundState("medium", "disease")
    patient.wounds = Wounds(medium=1)
    assert recovery.total(saga, patient, medium).total == 1 + 3


def _studious(duration: str) -> Condition:
    return Condition(
        f"Studious ({duration})",
        modifiers=[Modifier("study_total", amount=2)],
        duration=duration,
    )


def test_a_seasons_source_quality_is_the_engines_and_counts_the_season() -> None:
    student = Character(id="s", name="Mira", type="magus")
    student.conditions = [_studious("Diameter"), _studious("Year")]
    inputs = study.StudyInputs("Creo", 10, True, (), "reading")

    found = roll_engine.run(study.SOURCE_QUALITY, RollContext(roller=student), inputs)
    season = study.season_of_study(student, "Creo", 10, activity="reading", is_art=True)

    assert found.total == season.source_quality == 12
    assert [line.label for line in found.lines] == ["Source Quality", "Studious (Year)"]


def _eased(duration: str) -> Condition:
    return Condition(
        f"Eased ({duration})",
        modifiers=[Modifier("aging_roll", amount=-2)],
        duration=duration,
    )


def _elder() -> Character:
    elder = Character(id="e", name="Gerlach", type="companion")
    elder.background.year_born = 1160
    return elder


def test_an_aging_roll_counts_a_condition_lasting_the_year_only() -> None:
    elder = _elder()
    plain = aging.roll(elder, 60, 1, 0, Scripted(8)).total

    elder.conditions.append(_eased("Diameter"))
    assert aging.roll(elder, 60, 1, 0, Scripted(8)).total == plain

    elder.conditions.append(_eased("Year"))
    rolled = aging.roll(elder, 60, 1, 0, Scripted(8))
    assert rolled.total == plain - 2
    assert "- Eased (Year) 2" in rolled.notes[0]


def test_only_the_aging_roll_drops_a_condition_shorter_than_the_season() -> None:
    # The sheet's aging rate and start age read every Condition held now.
    elder = _elder()
    elder.conditions.append(
        Condition(
            "Hastened (Moon)",
            modifiers=[Modifier("aging_rate", amount=2)],
            duration="Moon",
        )
    )

    assert aging.aging_rate(elder) == 2


def test_an_aging_total_is_the_engines_total() -> None:
    elder = _elder()
    elder.aging.longevity_modifier = 4
    inputs = aging.AgingInputs(age=6, living=1, longevity=4, bronze_cord=1)

    rolled = roll_engine.roll(
        aging.AGING, RollContext(roller=elder), inputs, Scripted(8)
    )

    # DE pp. 391-392: die 8 + age 6 - living 1 - longevity 4 - bronze cord 1 = 8.
    assert rolled.total == 8
    assert aging.roll(elder, 60, 1, 1, Scripted(8)).total == 8
    assert [line.label for line in rolled.lines] == [
        "age",
        "Living Conditions",
        "Longevity Ritual",
        "bronze cord",
    ]
