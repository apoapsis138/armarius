"""The action card: a fight's turn, taken from the Chronicle. It is drawn
from the turn's own entry (fight_posts.py), which names what the unit may
do, the foes it sees and its spells and devices, so a Remote seat needs
nothing of the fight but the entry. Saving hands the turn to `act`, which
plays it at the host (the Table's `act`) and says why if it can't.

Pattern: the core Form, its fields the ones Next Blow asks
(fights.turn_fields, a FieldsDialog builder shared by both), its apply
making a Command (fight_turns.ActCall) for the host to carry out once."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .. import chronicle, fight_turns, fights
from ..commands import Form, notes
from ..form_spec import DialogField
from ..markup import escape

#: Hands a turn to the host; the reason it was refused, or None.
Act = Callable[[fight_turns.ActCall], str | None]


def _pairs(listed: list[list[str]]) -> list[tuple[str, str]]:
    """A turn body's [label, value] lists as pairs."""
    return [(label, value) for label, value in listed]


def action_form(entry: chronicle.Entry, act: Act, *, storyguide: bool = False) -> Form:
    """Turn `entry`'s action card: choose the action, its foe and any
    spell or device, then Act; the `storyguide` may also make it Blind."""
    body = entry.body
    fight_id, unit_id = body["fight_id"], body["unit_id"]
    foes = _pairs(body["foes"])
    target = body.get("target") or (foes[0][1] if foes else None)

    def apply(values: dict[str, Any]) -> list[str]:
        call = fight_turns.ActCall(
            fight_id,
            unit_id,
            fights.blow_of(values),
            blind=storyguide and values.get("blind") is True,
        )
        refused = act(call)
        return notes(refused) if refused else []

    def fields() -> list[DialogField]:
        found = fights.turn_fields(
            body["actions"],
            foes,
            target,
            _pairs(body["spells"]),
            _pairs(body["effects"]),
            battle=body.get("battle") is True,
            action_hint="",
            damage=fights.damage_fills(body.get("damage", {})),
            caster=(body["unit"], unit_id),
            personal=body.get("personal", []),
            bruise=body.get("bruise") is True,
            focus=body.get("focus") is True,
        )
        if storyguide:
            found.append(
                DialogField(
                    "blind",
                    "Blind",
                    "check",
                    False,
                    hint="Keep the blow for the storyguide alone: no player "
                    "reads it in the Chronicle.",
                )
            )
        return found

    return Form(
        f"{escape(body['unit'])}'s turn",
        fields,
        apply,
        save_label="Act",
        help_id="fights",
        # Kept apart from Next Blow's, which shares the help page.
        advanced_id="action card",
    )
