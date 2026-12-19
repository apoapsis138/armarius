"""Next Blow says whose blow it is: its title is "Next Blow:
<actor>", Initiative is rolled before the form opens on a new fight (DE
pp. 393-395: rolled once, with nothing declared first), and a turn the app
plays (its fighters all creatures or typed fighters, no character) asks no
Action or Against: one line says what it does."""

from __future__ import annotations

import copy
import random
from typing import Any

from blow_support import run as _run

from ars_magica_manager import fights
from ars_magica_manager.commands import CANCELLED, Act, Form, Question, Refuse
from ars_magica_manager.entered_dice import APP_ROLLS
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    Character,
    Combatant,
    Fight,
    FightSide,
    Grip,
    Saga,
)
from ars_magica_manager.rules import fight as rules


def _fight(foe_init: int) -> tuple[Saga, Fight]:
    """Murion (a character) against a Wyrm typed in, whose Initiative
    `foe_init` puts it first (high) or last (low)."""
    murion = Character(id="murion", name="Murion", type="magus")
    wyrm = Combatant("Wyrm of Hexham", id="wyrm", init=foe_init, attack=9)
    fight = Fight(
        "At the ford",
        sides=[
            FightSide(
                "Ours",
                combatants=[Combatant("Murion", CHARACTER_FIGHTER, "murion", id="m")],
            ),
            FightSide("Theirs", combatants=[wyrm]),
        ],
    )
    saga = Saga(
        id="s",
        name="S",
        characters=[murion],
        fights=[fight],
        who_rolls=APP_ROLLS,
        rule_options={"bruises": False},
    )
    return saga, fight


class _Opened:
    """Keeps each form's title and fields, then closes it."""

    def __init__(self) -> None:
        self.forms: list[Form] = []

    def __call__(self, question: Question) -> Any:
        assert isinstance(question, Form)
        self.forms.append(question)
        return CANCELLED


def test_the_first_blow_rolls_initiative_then_names_who_strikes() -> None:
    saga, fight = _fight(foe_init=-60)
    step = fights.next_blow(saga, fight, random.Random(3))
    assert isinstance(step, Act)
    opened = _Opened()
    _run(step, opened)
    assert [f.title for f in opened.forms] == ["Next Blow: Murion"]
    assert fight.round == 1
    assert fight.log[0].text == "Initiative is rolled."


def _strike(question: Question) -> Any:
    assert isinstance(question, Form)
    return {}


def test_rolling_initiative_first_rolls_the_same_dice_as_before() -> None:
    """The order and the blow come out as when one step rolled both."""
    saga, fight = _fight(foe_init=0)
    before = copy.deepcopy(saga)
    one_step = rules.play(before, before.fights[0], rules.Blow(), random.Random(7))
    _run(fights.next_blow(saga, fight, random.Random(7)), _strike)
    assert fight.order == before.fights[0].order
    assert fight.initiative == before.fights[0].initiative
    assert fight.log[-1].text == one_step.text


def _first_form(saga: Saga, fight: Fight) -> Form:
    opened = _Opened()
    _run(fights.next_blow(saga, fight, random.Random(3)), opened)
    return opened.forms[0]


def test_a_foe_the_app_plays_is_asked_nothing_and_says_whom_it_strikes() -> None:
    saga, fight = _fight(foe_init=60)
    form = _first_form(saga, fight)
    assert form.title == "Next Blow: Wyrm of Hexham"
    shown = {f.key: f for f in form.fields()}
    assert not {"action", "target"} & shown.keys()
    line = shown["_its_blow"]
    assert (line.label, line.kind, line.value) == (
        "Its blow",
        "info",
        "It strikes at Murion.",
    )


def test_strike_plays_the_app_s_turn_as_next_round_would() -> None:
    saga, fight = _fight(foe_init=60)
    before = copy.deepcopy(saga)
    as_next_round = rules.play(before, before.fights[0], rules.Blow(), random.Random(5))
    _run(fights.next_blow(saga, fight, random.Random(5)), _strike)
    assert fight.log[-1].text == as_next_round.text
    assert fight.log[-1].text.startswith("Wyrm of Hexham")


def test_the_inspector_shows_whom_the_app_s_turn_strikes() -> None:
    saga, fight = _fight(foe_init=60)
    _first_form(saga, fight)
    shown = fights.blow_live(saga, fight, {})
    assert "against[/] [b]Murion[/]" in shown


def test_the_inspector_shows_a_held_foe_the_app_plays_breaking_free() -> None:
    saga, fight = _fight(foe_init=60)
    _first_form(saga, fight)
    fight.grips = [Grip("wyrm", "m")]
    shown = fights.blow_live(saga, fight, {})
    assert fights.ACTION_WORDS[rules.BREAK_FREE] in shown


def test_a_character_s_turn_asks_action_and_against() -> None:
    saga, fight = _fight(foe_init=-60)
    keys = [f.key for f in _first_form(saga, fight).fields()]
    assert keys[:2] == ["action", "target"]
    assert "_its_blow" not in keys


def test_a_foe_who_is_a_character_is_played_by_hand() -> None:
    saga, fight = _fight(foe_init=-60)
    saga.characters.append(Character(id="hostile", name="Hostile Magus", type="magus"))
    fight.sides[1].combatants = [
        Combatant("Hostile Magus", CHARACTER_FIGHTER, "hostile", id="h")
    ]
    fight.sides[0].combatants[0] = Combatant("Grog", id="g", init=-60)
    form = _first_form(saga, fight)
    assert form.title == "Next Blow: Hostile Magus"
    assert [f.key for f in form.fields()][:2] == ["action", "target"]


def test_a_fight_with_no_player_side_asks_nothing_of_either() -> None:
    saga, fight = _fight(foe_init=-60)
    fight.sides[0].combatants = [Combatant("Grog", id="g", init=0)]
    form = _first_form(saga, fight)
    assert form.title == "Next Blow: Grog"
    assert [f.key for f in form.fields()] == ["_its_blow"]


def test_a_fight_already_under_way_opens_the_blow_without_initiative() -> None:
    """A fight saved mid-round, by this version or an older one."""
    saga, fight = _fight(foe_init=-60)
    fight.round, fight.order, fight.turn = 2, ["wyrm", "m"], 1
    step = fights.next_blow(saga, fight, random.Random(3))
    assert isinstance(step, Form)
    assert step.title == "Next Blow: Murion"
    assert fight.log == []


def test_strike_refuses_once_the_turn_has_passed() -> None:
    """Another blow played while the form was open (a player's, from
    their seat): Strike changes nothing rather than play the next turn
    with this one's choices."""
    saga, fight = _fight(foe_init=-60)
    fight.round, fight.order = 1, ["m", "wyrm"]
    form = fights.next_blow(saga, fight, random.Random(3))
    assert isinstance(form, Form)
    fight.turn = 1
    outcome = _run(form, lambda _: {"action": rules.ATTACK, "target": "wyrm"})
    assert isinstance(outcome, Refuse)
    assert fight.log == []


def test_a_held_foe_the_app_plays_tries_to_break_free() -> None:
    saga, fight = _fight(foe_init=60)
    _run(fights.next_blow(saga, fight, random.Random(3)), _Opened())
    fight.grips = [Grip("wyrm", "m")]
    form = fights.next_blow(saga, fight, random.Random(3))
    assert isinstance(form, Form)
    line = {f.key: f for f in form.fields()}["_its_blow"]
    assert line.value == "It tries to break free."
