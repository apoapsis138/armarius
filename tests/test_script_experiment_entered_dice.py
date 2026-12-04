"""Experiment on a Script takes entered dice: the Extraordinary Results
chart's stress die + risk and the validity's simple die + risk +
Intelligence + Lore against 9 + the proposed bonus are rolled on the one
wrapper away from any scene; the storyguide's sympathy and a Disaster's
Major Flaws follow the roll as further steps (The Mysteries Revised
Edition pp. 18-19). The Errata has nothing on these pages. Entered faces
play as rolled ones, and stopping part way changes nothing
(test_entered_dice_forms)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import table_rules
from ars_magica_manager.commands import CANCELLED, Finished, Form, Question, drive
from ars_magica_manager.entered_dice import ENTER
from tests import test_entered_dice_forms as guard

MARK = guard.MARK


def _answering(values: dict[str, Any], faces: list[int], seen: list[Form]) -> Any:
    """I'll roll it, then `faces` in turn, one a box (its botch dice the
    same face), and no sympathy; asking past the last face fails; every
    form asked is kept in `seen`, and any other (a Disaster's) cancelled."""
    left = list(faces)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        seen.append(question)
        keys = [f.key for f in question.fields()]
        if "face" in keys:
            return dict.fromkeys(keys, left.pop(0))
        if "dice" in keys:
            return {**values, "dice": ENTER}
        if "sympathy" in keys:
            return {"sympathy": 0}
        return CANCELLED

    return ask


def test_the_experiment_asks_the_chart_s_die_then_the_validity_s() -> None:
    saga = guard._cult_saga()
    assert guard._asked(*guard._experiment(saga)) == [
        "Extraordinary Results",
        "The rite's validity",
    ]


def test_a_valid_rite_goes_on_to_the_sympathy_with_its_dice_marked() -> None:
    """Chart 7 + risk 0: no benefit; validity 7 + 0 + Int 3 + Lore 5 = 15
    against 9 + 6 (TMRE p. 18): the storyguide's sympathy follows."""
    saga = guard._cult_saga()
    command, values = guard._experiment(saga)
    values = {**values, "risk": 0}
    seen: list[Form] = []
    outcome = drive(command, _answering(values, [7, 7], seen))
    assert seen[-1].save_label == "Write the Script"
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert any("valid." in line for line in outcome.end)
    assert " ".join(outcome.end).count(MARK) == 1


def test_a_disaster_entered_goes_on_to_the_major_flaws() -> None:
    """A stress die of 0 with a 0 on its botch die: Disaster, and the
    Initiation fails (TMRE p. 18), so no validity die is asked for."""
    saga = guard._cult_saga()
    command, values = guard._experiment(saga)
    values = {**values, "risk": 0}
    seen: list[Form] = []
    drive(command, _answering(values, [0], seen))
    assert seen[-1].title.startswith("Disaster")


def test_a_disaster_among_the_rolls_twice_more_ends_the_chart() -> None:
    """Risk +3: a 9 is 12, roll twice more; the next a botch, a Disaster
    that ends the rite (TMRE p. 18): no further chart or validity die."""
    saga = guard._cult_saga()
    command, values = guard._experiment(saga)
    values = {**values, "risk": 3}
    seen: list[Form] = []
    drive(command, _answering(values, [9, 0], seen))
    assert seen[-1].title.startswith("Disaster")


def test_a_rite_with_no_virtue_asks_no_validity_die() -> None:
    """Chart 8 + risk 0: complete failure, no Virtue (TMRE p. 18), so
    the validity can't change it and isn't rolled."""
    saga = guard._cult_saga()
    command, values = guard._experiment(saga)
    values = {**values, "risk": 0}
    seen: list[Form] = []
    outcome = drive(command, _answering(values, [8], seen))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert not any("validity" in line for line in outcome.end)


def test_an_initiate_gone_while_the_dice_are_entered_changes_nothing() -> None:
    """Matthaios, the Initiate, deleted at the first box: the rite isn't
    turned on the Mystagogue herself; the roll says he is gone."""
    saga = guard._cult_saga()
    command, values = guard._experiment(saga)
    values = {**values, "mystagogue": "h", "initiate": "m"}
    matthaios = saga.characters[1]

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if matthaios in saga.characters:
                saga.characters.remove(matthaios)
            return {"face": 7}
        return {**values, "dice": ENTER}

    outcome = drive(command, ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)


def test_a_player_enters_no_dice_for_an_initiate_another_plays() -> None:
    """The rite's Ordeals and a Disaster's Flaw land on the Initiate's
    sheet, so whoever rolls must be one who may roll for them too."""
    saga = guard._cult_saga()
    ana = guard._at_a_session(saga, "h", "m")
    command, values = guard._experiment(saga)
    chosen = {**values, "mystagogue": "h", "initiate": "m"}
    outcome = guard._entered_by(saga, ana, command, chosen)
    assert isinstance(outcome, Finished)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]


def test_the_mark_naming_the_one_entering_is_shown_as_typed() -> None:
    """A player named "[Ana]": the mark on the failed rite's dice line
    keeps the brackets as text, not markup, and is said once (chart 7 +
    risk 1: complete failure, TMRE p. 18)."""
    saga = guard._cult_saga()
    ana = guard._at_a_session(saga, "h", "m")
    ana.name = "[Ana]"
    command, values = guard._experiment(saga)
    chosen = {**values, "mystagogue": "h", "risk": 1}
    outcome = guard._entered_by(saga, ana, command, chosen)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    said = " ".join(outcome.end)
    assert said.count("(entered by") == 1
    assert "(entered by \\[Ana])" in said


def test_a_player_enters_no_dice_for_a_mystagogue_another_plays() -> None:
    saga = guard._cult_saga()
    ana = guard._at_a_session(saga, "m", "h")
    command, values = guard._experiment(saga)
    outcome = guard._entered_by(saga, ana, command, {**values, "mystagogue": "h"})
    assert isinstance(outcome, Finished)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]
