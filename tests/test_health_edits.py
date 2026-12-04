"""Direct edits to a record's health, as core commands: what clicking a
Fatigue chip does to a character, a familiar or a creature (Fatigue
levels, DE p. 403)."""

from __future__ import annotations

import pytest

from ars_magica_manager import health_edits
from ars_magica_manager.commands import Act, Finished, drive
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.models import (
    FATIGUE_LEVELS,
    Character,
    Creature,
    Familiar,
    FatigueLevel,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import battle_transformation, derived, virtue_states


def _records() -> list[Character | Familiar | Creature]:
    return [
        Character(id="c", name="Grog", type="grog", covenant_id="cov"),
        Familiar(id="f", name="Raven", character_id="c"),
        Creature(id="b", name="Boar"),
    ]


def _never_asked(question: object) -> object:
    raise AssertionError(f"a Direct edit asked {question!r}")


@pytest.mark.parametrize("level", FATIGUE_LEVELS)
def test_setting_the_fatigue_level_changes_it_and_its_penalty(
    level: FatigueLevel,
) -> None:
    for record in _records():
        # Start one level away, so Fresh is set from Winded and the rest
        # from Fresh.
        record.fatigue_level = "winded" if level == "fresh" else "fresh"
        step = health_edits.set_fatigue(record, level)
        assert isinstance(step, Act)
        assert isinstance(drive(step, _never_asked), Finished)
        assert record.fatigue_level == level
        assert (
            derived.fatigue_penalty(record.fatigue_level, record.virtues_flaws)
            == derived.FATIGUE_PENALTIES[level]
        )


def test_setting_the_level_it_is_at_already_is_no_command() -> None:
    for record in _records():
        record.fatigue_level = "tired"
        assert health_edits.set_fatigue(record, "tired") is None
        assert record.fatigue_level == "tired"


def test_setting_the_fatigue_level_leaves_wounds_and_long_term_fatigue() -> None:
    grog = Character(id="c", name="Grog", type="grog", covenant_id="cov")
    grog.wounds.light = 2
    grog.long_term_fatigue = 1
    step = health_edits.set_fatigue(grog, "dazed")
    assert step is not None
    drive(step, _never_asked)
    assert (grog.wounds.light, grog.long_term_fatigue) == (2, 1)
    assert grog.diary == []


def _raging() -> Character:
    conall = Character(id="c", name="Conall", type="companion")
    conall.virtues_flaws = [VirtueFlawInstance(battle_transformation.RIASTRADH)]
    virtue_states.enter(conall, battle_transformation.RIASTRADH)
    return conall


def test_setting_unconscious_ends_the_riastradh_and_says_so() -> None:
    conall = _raging()
    step = health_edits.set_fatigue(conall, "unconscious")
    assert step is not None
    done = drive(step, _never_asked)
    assert done == Finished(["Conall's Ríastradh ends (Unconscious)."])
    assert conall.conditions == []
    # Set back by hand, it doesn't come back.
    again = health_edits.set_fatigue(conall, "dazed")
    assert again is not None
    drive(again, _never_asked)
    assert conall.conditions == []


def test_setting_a_level_short_of_unconscious_keeps_the_riastradh() -> None:
    conall = _raging()
    step = health_edits.set_fatigue(conall, "dazed")
    assert step is not None
    assert drive(step, _never_asked) == Finished(None)
    assert len(conall.conditions) == 1


def test_the_edit_fatigue_form_set_to_unconscious_ends_the_riastradh() -> None:
    conall = _raging()
    saga = Saga("s", "Saga", characters=[conall])
    edit = character_forms.description_edits(saga, conall)["Fatigue"]
    assert edit.apply({"level": "unconscious"}) == [
        "Conall's Ríastradh ends (Unconscious)."
    ]
    assert conall.conditions == []
