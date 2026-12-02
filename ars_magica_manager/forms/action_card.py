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
from ..markup import escape

#: Hands a turn to the host; the reason it was refused, or None.
Act = Callable[[fight_turns.ActCall], str | None]


def _pairs(listed: object) -> list[tuple[str, str]]:
    """A turn body's [label, value] lists as pairs."""
    if not isinstance(listed, list):
        return []
    return [(str(item[0]), str(item[1])) for item in listed if len(item) == 2]


def action_form(entry: chronicle.Entry, act: Act) -> Form:
    """Turn `entry`'s action card: choose the action, its foe and any
    spell or device, then Act."""
    body = entry.body
    fight_id, unit_id = str(body["fight_id"]), str(body["unit_id"])
    foes = _pairs(body.get("foes"))

    def apply(values: dict[str, Any]) -> list[str]:
        call = fight_turns.ActCall(fight_id, unit_id, fights.blow_of(values))
        refused = act(call)
        return notes(refused) if refused else []

    return Form(
        f"{escape(str(body.get('unit') or ''))}'s turn",
        lambda: fights.turn_fields(
            [str(a) for a in body.get("actions", [])],
            foes,
            foes[0][1] if foes else None,
            _pairs(body.get("spells")),
            _pairs(body.get("effects")),
            battle=body.get("battle") is True,
        ),
        apply,
        save_label="Act",
        help_id="fights",
    )
