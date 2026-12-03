"""The action card (forms/action_card.py): a turn's form, drawn from the
turn's own entry (what the unit may do, the foes it sees, its spells and
devices), sending the turn through the Table; and which turn of a fight is
still to be taken (fight_turns.live_turns)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import chronicle, fight_turns
from ars_magica_manager.forms import action_card
from ars_magica_manager.rules import fight as rules


def _entry(
    number: int, kind: str, fight_id: str = "f1", **body: Any
) -> chronicle.Entry:
    return chronicle.Entry(
        number, "", kind, "host", chronicle.table(), {"fight_id": fight_id, **body}
    )


def _turn(number: int = 5, fight_id: str = "f1", **more: Any) -> chronicle.Entry:
    return _entry(
        number,
        chronicle.TURN,
        fight_id,
        fight="At the ford",
        round=1,
        unit_id="c-a",
        unit="Aelfric",
        controller="ana",
        actions=[rules.ATTACK, rules.CAST],
        foes=[["Grey Wolf", "c-wolf"], ["a creature", "c-x"]],
        spells=[["Pilum of Fire", "Pilum of Fire"]],
        effects=[],
        **more,
    )


def _numbers(live: dict[str, chronicle.Entry]) -> dict[str, int]:
    return {fight_id: e.number for fight_id, e in live.items()}


def test_the_latest_turn_of_a_fight_is_live_until_something_follows_it() -> None:
    begun = _entry(1, chronicle.FIGHT_BEGUN)
    other = _turn(4, "f2")
    live = fight_turns.live_turns
    assert _numbers(live([begun, _turn(2)])) == {"f1": 2}
    assert live([begun, _turn(2), _entry(3, chronicle.BLOW)]) == {}
    assert _numbers(live([_turn(2), _turn(3), other])) == {"f1": 3, "f2": 4}
    assert live([_turn(2), _entry(3, chronicle.FIGHT_ENDED)]) == {}


def test_the_card_offers_what_the_turn_names() -> None:
    form = action_card.action_form(_turn(), lambda _call: None)
    fields = {f.key: f for f in form.fields()}

    assert [value for _label, value in fields["action"].options] == [
        rules.ATTACK,
        rules.CAST,
    ]
    assert fields["target"].options == [("Grey Wolf", "c-wolf"), ("a creature", "c-x")]
    assert ("Pilum of Fire", "Pilum of Fire") in fields["spell"].options
    assert "effect" not in fields  # no device, so not asked
    assert "Aelfric" in form.title
    # The card has no inspector, so its hint names none.
    assert "inspector" not in fields["action"].hint
    # Only the storyguide is asked who sees the blow.
    assert "blind" not in fields


def test_the_card_starts_on_the_turns_own_target() -> None:
    form = action_card.action_form(_turn(target="c-x"), lambda _call: None)
    fields = {f.key: f for f in form.fields()}

    assert fields["target"].value == "c-x"


def test_the_storyguide_may_strike_blind_from_the_card() -> None:
    sent: list[fight_turns.ActCall] = []

    def act(call: fight_turns.ActCall) -> str | None:
        sent.append(call)
        return None

    form = action_card.action_form(_turn(), act, storyguide=True)
    assert "blind" in {f.key for f in form.fields()}
    form.apply({"action": rules.ATTACK, "target": "c-wolf", "blind": True})

    assert sent[0].blind


def test_acting_sends_the_turn_and_shows_a_refusal() -> None:
    sent: list[fight_turns.ActCall] = []

    def act(call: fight_turns.ActCall) -> str | None:
        sent.append(call)
        return "That turn has passed."

    form = action_card.action_form(_turn(), act)
    said = form.apply({"action": rules.ATTACK, "target": "c-wolf"})

    assert sent == [
        fight_turns.ActCall("f1", "c-a", rules.Blow(rules.ATTACK, "c-wolf"))
    ]
    assert said == ["That turn has passed."]
