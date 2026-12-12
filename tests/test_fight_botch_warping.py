"""A spell botched in a fight warps its caster (DE pp. 228, 390): the botch's
zeros are Warping Points on the sheet that bears the fight's Fatigue and
wounds, said in the fight's line and kept in the Diary; Wizard's Twilight is
asked as at the table (DE pp. 148, 228). An aim botch and a spell that
doesn't botch warp nothing (DE pp. 122, 223)."""

import random
from typing import Any

import pytest

from ars_magica_manager import catalog, fights, warping_response
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.models import (
    ArtScore,
    Character,
    Combatant,
    Fight,
    FightSide,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import casting
from ars_magica_manager.rules import fight as rules


class Scripted(random.Random):
    """A d10 that throws the faces given, in order (then 5s)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *_args: Any, **_kwargs: Any) -> int:  # type: ignore[override]
        return self.faces.pop(0) if self.faces else 5


def _spell(name: str) -> str:
    found = catalog.find_spell_by_name(Saga(id="x", name="x"), name)
    assert found is not None
    return found.id


def _in_a_fight() -> tuple[Saga, Fight, Character]:
    """Marcus (Creo and Ignem 10) against a Giant, in no aura; Marcus acts
    first."""
    magus = Character(id="m", name="Marcus", type="magus")
    magus.arts = {"creo": ArtScore(xp=55), "ignem": ArtScore(xp=55)}
    fight = Fight(
        "Below the Mäuseturm",
        sides=[
            FightSide(
                "Ours", combatants=[Combatant("Marcus", "character", "m", id="marcus")]
            ),
            FightSide("Theirs", combatants=[Combatant("Giant", id="giant", init=-20)]),
        ],
    )
    saga = Saga(id="s", name="S", fights=[fight], characters=[magus])
    rules.roll_initiative(saga, fight, Scripted(5, 2))
    return saga, fight, magus


def _cast(saga: Saga, fight: Fight, spell: str, *faces: int) -> Any:
    form = fights.next_blow(saga, fight, Scripted(*faces))
    assert isinstance(form, Form)
    return form.apply({"action": rules.CAST, "target": "giant", "spell": spell})


def _said(told: Any) -> str:
    lines = told.told if isinstance(told, Then) else told
    return " ".join(str(line) for line in lines)


def test_a_botched_spell_warps_the_casters_sheet_a_point_a_zero() -> None:
    saga, fight, magus = _in_a_fight()

    told = _cast(saga, fight, _spell("Palm of Flame"), 0, 0)

    assert magus.aging.warping_points == 1
    assert magus.diary[-1].name == "Warping +1"
    assert "Marcus gains 1 Warping Point from the botch." in _said(told)
    # One point: no Twilight for a magus who isn't Twilight Prone.
    assert not isinstance(told, Then)


def test_the_warping_is_in_the_fights_own_line() -> None:
    saga, fight, _magus = _in_a_fight()

    _cast(saga, fight, _spell("Palm of Flame"), 0, 0)

    assert any(
        "Marcus gains 1 Warping Point from the botch." in line
        for entry in fight.log
        for line in entry.lines
    )


def test_two_zeros_ask_resist_or_enter_twilight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(casting, "botch_dice", lambda **_: 2)
    saga, fight, magus = _in_a_fight()

    told = _cast(saga, fight, _spell("Palm of Flame"), 0, 0, 0)

    assert magus.aging.warping_points == 2
    assert isinstance(told, Then)
    assert isinstance(told.step, Form)
    assert told.step.title == "Wizard's Twilight"
    assert "Marcus gains 2 Warping Points from the botch." in " ".join(told.told)
    values = {f.key: f.value for f in told.step.fields()}
    said = " ".join(told.step.apply(values | {"answer": warping_response.ENTER}))
    assert "chooses to enter Twilight" in said


def test_a_twilight_prone_magus_is_asked_on_one_zero() -> None:
    saga, fight, magus = _in_a_fight()
    magus.virtues_flaws = [VirtueFlawInstance("vf_twilight_prone")]

    told = _cast(saga, fight, _spell("Palm of Flame"), 0, 0)

    assert isinstance(told, Then)
    assert told.step.title == "Wizard's Twilight"


def test_a_spell_that_doesnt_botch_warps_nothing() -> None:
    saga, fight, magus = _in_a_fight()

    _cast(saga, fight, _spell("Palm of Flame"), 4)

    assert magus.aging.warping_points == 0
    assert not magus.diary


def test_a_caster_with_a_might_score_takes_no_warping() -> None:
    saga, fight, magus = _in_a_fight()
    magus.magic_might = 10

    told = _cast(saga, fight, _spell("Palm of Flame"), 0, 0)

    assert "Marcus is immune to Warping (a Might score)." in _said(told)
    assert magus.aging.warping_points == 0


def test_a_botched_aim_warps_nothing() -> None:
    saga, fight, magus = _in_a_fight()
    spell = _spell("Palm of Flame")
    form = fights.next_blow(saga, fight, Scripted(9, 0, 0))
    assert isinstance(form, Form)

    form.apply(
        {
            "action": rules.CAST,
            "target": "giant",
            "spell": spell,
            "indirect": True,
        }
    )

    assert magus.aging.warping_points == 0


def test_a_botched_cast_carries_its_zeros_in_the_play() -> None:
    saga, fight, _ = _in_a_fight()

    played = rules.play(
        saga,
        fight,
        rules.Blow(rules.CAST, "giant", spell=_spell("Palm of Flame")),
        Scripted(0, 0),
    )

    assert played.botch_zeros == 1


def test_a_combatant_without_a_sheet_has_the_points_said_in_the_line() -> None:
    saga, fight, _ = _in_a_fight()
    giant = rules.units(saga, fight)["giant"]
    played = rules.Played("Giant casts.", botch_zeros=2)

    warped = fights.botch_warped(saga, giant, played)

    assert warped is None
    assert played.lines == ["Giant gains 2 Warping Points from the botch."]
