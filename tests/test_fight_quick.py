"""Next Blow and the action card open in Quick (fights.turn_fields, a
FieldsDialog builder both share): Advanced holds the casting requisites,
Indirect and its Size steps, the Arcane Connection and its ticks, and
Standing off; a hidden row doesn't change the turn."""

from __future__ import annotations

from ars_magica_manager import chronicle, fight_turns, fights, form_spec
from ars_magica_manager.forms import action_card
from ars_magica_manager.rules import fight as rules
from ars_magica_manager.rules import penetration

#: Next Blow's and the action card's Advanced rows: the rest is Quick.
ADVANCED_ONLY = [
    "requisite_technique",
    "requisite_form",
    "standing_off",
    "indirect",
    "aim_steps",
    "arcane",
    "named",
    "symbol",
]


def _turn_fields() -> list[fights.DialogField]:
    return fights.turn_fields(
        [rules.ATTACK, rules.CAST, rules.DEVICE],
        [("Grey Wolf", "c-wolf")],
        "c-wolf",
        [("Pilum of Fire", "pilum")],
        [("Ring: Spark", "ring")],
        battle=True,
        bruise=True,
        focus=True,
    )


def _card_turn() -> chronicle.Entry:
    """A seat's turn entry: Aelfric amid a battle, who may attack or cast."""
    return chronicle.Entry(
        5,
        "",
        chronicle.TURN,
        "host",
        chronicle.table(),
        {
            "fight_id": "f1",
            "fight": "At the ford",
            "round": 1,
            "unit_id": "c-a",
            "unit": "Aelfric",
            "controller": "ana",
            "actions": [rules.ATTACK, rules.CAST],
            "foes": [["Grey Wolf", "c-wolf"]],
            "spells": [["Pilum of Fire", "Pilum of Fire"]],
            "effects": [],
            "battle": True,
        },
    )


def test_quick_holds_a_usual_turn_and_advanced_the_rest() -> None:
    assert [f.key for f in _turn_fields() if f.advanced] == ADVANCED_ONLY


def test_the_blow_leaves_out_exactly_the_advanced_rows() -> None:
    assert fights.TURN_ADVANCED_KEYS == {f.key for f in _turn_fields() if f.advanced}


def test_the_action_card_has_the_same_advanced_rows() -> None:
    form = action_card.action_form(_card_turn(), lambda _call: None)
    assert [f.key for f in form.fields() if f.advanced] == ADVANCED_ONLY


#: What a player might set in the Advanced rows before hiding them again.
SET_THEN_HIDDEN = {
    "requisite_technique": "Muto",
    "requisite_form": "Auram",
    "standing_off": True,
    "indirect": True,
    "aim_steps": 2,
    "arcane": next(iter(penetration.ARCANE_CONNECTIONS)),
    "named": True,
    "symbol": True,
}


def test_hidden_advanced_rows_don_t_change_the_blow() -> None:
    quick = {
        form_spec.ADVANCED: False,
        "action": rules.CAST,
        "target": "c-wolf",
        "spell": "pilum",
    }
    assert fights.blow_of(quick | SET_THEN_HIDDEN) == fights.blow_of(quick)
    assert fights.blow_of(quick) == rules.Blow(rules.CAST, "c-wolf", spell="pilum")


def test_a_seat_s_card_sends_no_hidden_row_s_value() -> None:
    sent: list[fight_turns.ActCall] = []

    def act(call: fight_turns.ActCall) -> str | None:
        sent.append(call)
        return None

    form = action_card.action_form(_card_turn(), act)
    fields = form_spec.with_advanced(form.fields(), "action card")
    typed = {
        form_spec.ADVANCED: False,
        "action": rules.CAST,
        "target": "c-wolf",
        "spell": "Pilum of Fire",
    } | SET_THEN_HIDDEN
    read = form_spec.result(fields, lambda spec: typed.get(spec.key, spec.value))
    assert not read.keys() & set(ADVANCED_ONLY)
    form.apply(read)

    body = fight_turns.body_of(sent[0])
    for key, value in SET_THEN_HIDDEN.items():
        assert body[key] != value, key


def test_advanced_rows_count_once_shown() -> None:
    shown = {
        form_spec.ADVANCED: True,
        "action": rules.CAST,
        "target": "c-wolf",
        "spell": "pilum",
    } | SET_THEN_HIDDEN
    blow = fights.blow_of(shown)
    assert blow.casting_requisites == ("Muto", "Auram")
    assert blow.indirect and blow.aim_steps == 2 and blow.standing_off
    assert blow.arcane and blow.named and blow.symbol
