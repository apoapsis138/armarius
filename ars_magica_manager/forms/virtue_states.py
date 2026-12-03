"""Enter or Leave a State, beside Health's buttons: the character enters or
leaves the state a Virtue of theirs gives (rules.virtue_states), held on the
sheet as a Condition."""

from __future__ import annotations

from typing import Any

from ..commands import Command, Confirm, Form, Refuse
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, Saga
from ..rules import virtue_states as states

TITLE = "Enter or Leave a State"


def _verb(state: states.State) -> str:
    return "Leave" if state.held else "Enter"


def offers_state(character: Character) -> bool:
    """Whether the character has a state to enter or leave."""
    return bool(states.offered(character))


def state_step(saga: Saga, character: Character) -> Command:
    """A yes for the character's one state, or a choice among several, each
    entered or left as it stands."""
    del saga  # every More step is given the saga; this one needs only the sheet
    offered = states.offered(character)
    if not offered:
        return Refuse(TITLE, "No Virtue of theirs has a state to enter.")
    if len(offered) == 1:
        [state] = offered
        verb = _verb(state)
        return Confirm(
            f"{verb} {escape(state.name)}?",
            lambda: states.toggle(character, state.vf_id),
            yes_label=verb,
        )

    def fields() -> list[DialogField]:
        options = [(f"{_verb(s)} {escape(s.name)}", s.vf_id) for s in offered]
        return [
            DialogField("state", "State", "select", offered[0].vf_id, options=options)
        ]

    def apply(values: dict[str, Any]) -> None:
        states.toggle(character, values["state"])

    return Form(
        f"{TITLE}: {escape(character.name)}",
        fields,
        apply,
        save_label="Go",
        help_id="virtue-states",
    )
