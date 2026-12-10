"""Entered dice in fights (STORY-2459): with the saga's "Entered dice
allowed", Next Blow and Next Round offer "I'll roll it", then ask for each
d10 in turn, naming whose roll it is and why, and play the fight from the
faces entered (DE p. 7: a 1 is rolled again and doubled; p. 393: Initiative,
Attack and Defence each take a stress die)."""

from __future__ import annotations

import random
from typing import Any

import pytest
from blow_support import run

from ars_magica_manager import fights
from ars_magica_manager.commands import (
    CANCELLED,
    Act,
    Finished,
    Form,
    Question,
    Then,
    drive,
)
from ars_magica_manager.entered_dice import ALLOWED, APP_ROLLS, ENTER, EVERY_DIE
from ars_magica_manager.models import Combatant, Fight, FightSide, Saga
from ars_magica_manager.rules import fight as rules


def _fight() -> tuple[Saga, Fight]:
    quick = Combatant("Quick", id="quick", init=10, defence=3)
    slow = Combatant("Slow", id="slow", attack=2, soak=4)
    fight = Fight(
        "Test fray",
        sides=[
            FightSide("Ours", combatants=[quick]),
            FightSide("Theirs", combatants=[slow]),
        ],
    )
    saga = Saga(id="s", name="S", fights=[fight], who_rolls=ALLOWED)
    return saga, fight


class _Table:
    """A person at the table: chooses "I'll roll it", then answers each
    die prompt with the next face, keeping what each prompt asked."""

    def __init__(self, *faces: int, stop_after: int | None = None) -> None:
        self.faces = list(faces)
        self.asked: list[str] = []
        self.stop_after = stop_after

    def __call__(self, question: Question) -> Any:
        assert isinstance(question, Form)
        keys = [f.key for f in question.fields()]
        if keys == ["face"]:
            self.asked.append(question.title)
            if self.stop_after is not None and len(self.asked) > self.stop_after:
                return CANCELLED
            return {"face": str(self.faces.pop(0))}
        return {"dice": ENTER}


def test_next_blow_offers_the_choice_only_when_the_saga_allows_entered_dice() -> None:
    saga, fight = _fight()
    rules.roll_initiative(saga, fight, random.Random(3))
    form = fights.next_blow(saga, fight)
    assert isinstance(form, Form)
    shown = {f.key for f in form.fields()}
    assert "dice" in shown
    saga.who_rolls = APP_ROLLS
    form = fights.next_blow(saga, fight)
    assert isinstance(form, Form)
    assert "dice" not in {f.key for f in form.fields()}


def test_a_new_fights_initiative_asks_who_rolls_before_the_blow() -> None:
    """Initiative is rolled before anything is declared (DE p. 394), so
    in a new fight Next Blow asks who rolls it first, on its own."""
    saga, fight = _fight()
    step = fights.next_blow(saga, fight)
    assert isinstance(step, Form)
    assert (step.title, step.save_label) == ("Initiative: Test fray", "Roll Initiative")
    assert [f.key for f in step.fields()] == ["dice"]
    saga.who_rolls = APP_ROLLS
    assert isinstance(fights.next_blow(saga, fight), Act)


def _no_draw(*_args: object, **_kwargs: object) -> int:
    raise AssertionError("the app drew a die")


def test_under_every_die_entered_next_blow_and_next_round_ask_each_die(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Any die the app drew would come from a random.Random; the entered
    # faces come from EnteringDice's own randrange.
    monkeypatch.setattr(random.Random, "randrange", _no_draw)
    monkeypatch.setattr(random.Random, "random", _no_draw)
    saga, fight = _fight()
    saga.who_rolls = EVERY_DIE
    table = _Table(5, 2, 5, 9, 3, 2)
    initiative = fights.next_blow(saga, fight)
    assert isinstance(initiative, Act)
    kept = drive(initiative, table)
    assert isinstance(kept, Then) and isinstance(kept.step, Form)
    assert "dice" not in {f.key for f in kept.step.fields()}
    step = fights.next_round(saga, fight)
    assert isinstance(step, Act)
    drive(step, table)
    assert len(table.asked) == 6
    assert fight.round == 2


def test_next_blow_asks_each_die_by_name_and_plays_the_faces_entered() -> None:
    saga, fight = _fight()
    table = _Table(5, 2, 1, 4, 6)
    outcome = run(fights.next_blow(saga, fight), table)
    assert table.asked == [
        "Quick's Initiative: stress die",
        "Slow's Initiative: stress die",
        "Quick's Attack: stress die",
        "Quick's Attack: a 1: roll again and double",
        "Slow's Defence: stress die",
    ]
    assert fight.initiative == {"quick": 15, "slow": 2}
    assert isinstance(outcome, Finished)
    told = outcome.end
    assert isinstance(told, list)
    # Both Initiatives, kept with Initiative's entry; then Attack 0 + 8
    # against Defence 0 + 6: a hit by 2.
    rolled = "Stress die 5; Stress die 2 (entered by the storyguide)"
    struck = "Stress die 1, 4 → 4 × 2 = 8; Stress die 6 (entered by the storyguide)"
    assert rolled in fight.log[0].lines
    assert "Attack: +0 + stress die 8 = 8" in told
    assert told.count(struck) == 1
    assert struck in fight.log[-1].lines


def test_a_name_that_is_itself_a_possessive_is_asked_for_plainly() -> None:
    saga, fight = _fight()
    fight.sides[1].combatants[0].name = "A knight of the Baron's"
    table = _Table(5, 2, 1, stop_after=1)
    run(fights.next_blow(saga, fight), table)
    assert table.asked == [
        "Quick's Initiative: stress die",
        "Initiative for A knight of the Baron's: stress die",
    ]


def test_a_blow_changes_nothing_until_its_last_die_is_entered() -> None:
    """Initiative, once its own dice are in, is kept: only the blow's
    dice are left unplayed."""
    saga, fight = _fight()
    table = _Table(5, 2, 1, stop_after=3)
    run(fights.next_blow(saga, fight), table)
    assert len(table.asked) == 4
    assert (fight.round, fight.order) == (1, ["quick", "slow"])
    assert [e.text for e in fight.log] == ["Initiative is rolled."]
    slow = fight.sides[1].combatants[0]
    assert slow.wounds.light + slow.wounds.medium + slow.wounds.heavy == 0


def test_initiative_changes_nothing_until_its_last_die_is_entered() -> None:
    saga, fight = _fight()
    table = _Table(5, stop_after=1)
    run(fights.next_blow(saga, fight), table)
    assert len(table.asked) == 2
    assert (fight.round, fight.log, fight.order, fight.initiative) == (0, [], [], {})


def test_next_round_asks_once_then_every_die_of_the_round() -> None:
    saga, fight = _fight()
    step = fights.next_round(saga, fight)
    assert isinstance(step, Form)
    table = _Table(5, 2, 5, 9, 3, 2)
    drive(step, table)
    assert table.asked == [
        "Quick's Initiative: stress die",
        "Slow's Initiative: stress die",
        "Quick's Attack: stress die",
        "Slow's Defence: stress die",
        "Slow's Attack: stress die",
        "Quick's Defence: stress die",
    ]
    assert fight.round == 2


def test_next_round_asks_nothing_when_the_app_rolls() -> None:
    saga, fight = _fight()
    saga.who_rolls = APP_ROLLS
    assert isinstance(fights.next_round(saga, fight), Act)


def _tied() -> tuple[Saga, Fight]:
    """The fight with Slow as quick as Quick: Initiatives can tie."""
    saga, fight = _fight()
    fight.sides[1].combatants[0].init = 10
    return saga, fight


def test_a_tied_initiatives_re_roll_is_asked_for_like_any_die() -> None:
    """The tied re-roll a fresh Initiative Total (DE p. 394)."""
    saga, fight = _tied()
    table = _Table(5, 5, 2, 7, 6, 3)
    run(fights.next_blow(saga, fight), table)
    assert table.asked == [
        "Quick's Initiative: stress die",
        "Slow's Initiative: stress die",
        "Quick's Initiative re-roll: stress die",
        "Slow's Initiative re-roll: stress die",
        "Slow's Attack: stress die",
        "Quick's Defence: stress die",
    ]
    assert fight.initiative == {"quick": 15, "slow": 15}
    assert fight.order == ["slow", "quick"]
    assert "Slow: re-roll 17" in fight.log[0].lines


def test_cancelling_a_tied_re_roll_leaves_initiative_unrolled() -> None:
    saga, fight = _tied()
    table = _Table(5, 5, 2, stop_after=3)
    run(fights.next_blow(saga, fight), table)
    assert len(table.asked) == 4
    assert (fight.round, fight.log, fight.order, fight.initiative) == (0, [], [], {})


def test_a_fight_is_found_again_when_the_list_changes_mid_entry() -> None:
    saga, fight = _fight()
    other = Fight("Earlier fray")
    saga.fights.insert(0, other)
    faces = [5, 2, 1, 4, 6]

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if [f.key for f in question.fields()] == ["face"]:
            if other in saga.fights:
                saga.fights.remove(other)  # deleted in another window
            return {"face": str(faces.pop(0))}
        return {"dice": ENTER}

    outcome = run(fights.next_blow(saga, fight), ask)
    assert isinstance(outcome, Finished)
    assert fight.initiative == {"quick": 15, "slow": 2}
