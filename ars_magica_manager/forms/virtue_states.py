"""The states a Virtue of the character's gives (rules.virtue_states), held
on the sheet as a Condition: Health's button enters one, the state band
over the Characteristics names each held and leaves it, and More's Enter or
Leave a State does either."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any

from ..commands import Act, Command, Confirm, Form, Refuse
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, Modifier, Saga
from ..rules import bjornaer as bj
from ..rules import virtue_states as states
from ..totals import describe_modifier

TITLE = "Enter or Leave a State"
ENTER_A_STATE = "Enter a State"


@dataclass(frozen=True)
class Offer:
    """Health's button: its words, and the step it runs."""

    label: str
    step: Callable[[], Command]


@dataclass(frozen=True)
class Held:
    """A state the character is in, as its band shows it: the Condition's
    name, what its Modifiers do, and its button's words and step leaving
    it."""

    title: str
    note: str
    leave_label: str
    leave: Act


def _enter(character: Character, vf_id: str) -> Act:
    return Act(lambda: states.enter(character, vf_id), "")


def health_offer(character: Character) -> Offer | None:
    """Health's enter button: "Enter {state}" for the one state not held,
    "Enter a State" choosing among several, none when every state is held
    (each is left from the band)."""
    unheld = [s for s in states.offered(character) if not s.held]
    if not unheld:
        return None
    if len(unheld) == 1:
        [state] = unheld
        label = state.enter_label or f"Enter {state.name}"
        return Offer(label, partial(_enter, character, state.vf_id))
    return Offer(
        ENTER_A_STATE,
        lambda: _choose(
            character,
            ENTER_A_STATE,
            [(escape(s.name), s.vf_id) for s in unheld],
            states.enter,
            "Enter",
        ),
    )


def _choose(
    character: Character,
    title: str,
    options: list[tuple[str, str]],
    act: Callable[[Character, str], object],
    save_label: str,
) -> Form:
    """A choice among the character's states, `act` run on the one chosen."""

    def fields() -> list[DialogField]:
        return [DialogField("state", "State", "select", options[0][1], options=options)]

    def apply(values: dict[str, Any]) -> None:
        act(character, values["state"])

    return Form(
        f"{title}: {escape(character.name)}",
        fields,
        apply,
        save_label=save_label,
        help_id="virtue-states",
    )


def _leave_label(vf_id: str, name: str, *, alone: bool) -> str:
    verb = states.leave_label_for(vf_id) or "Leave"
    return verb if alone else f"{verb} {name}"


def _band_note(modifiers: Sequence[Modifier]) -> str:
    parts: list[str] = []
    for m in modifiers:
        text = describe_modifier(m.applies_to, m.activity, m.amount, m.multiplier)
        if m.applies_to == "soak":
            text = text.replace("Soak total", "Soak", 1)
        parts.append(text)
    return "; ".join(parts)


def held(character: Character) -> list[Held]:
    """The states the character is in, in the order entered. A state's
    button is its plain verb ("Leave" or "Withdraw") only when nothing else
    shares the band."""
    conditions = [c for c in character.conditions if c.virtue_id]
    alone = len(conditions) == 1 and not bj.in_shape(character)
    return [
        Held(
            c.name,
            _band_note(c.modifiers),
            _leave_label(c.virtue_id, c.name, alone=alone),
            Act(partial(states.leave, character, c.virtue_id), ""),
        )
        for c in conditions
    ]


def _verb(state: states.State) -> str:
    if state.held:
        return state.leave_label or "Leave"
    return state.enter_label or "Enter"


def _action_phrase(state: states.State) -> str:
    if not state.held and state.enter_label:
        return escape(state.enter_label)
    return f"{_verb(state)} {escape(state.name)}"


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
        return Confirm(
            f"{_action_phrase(state)}?",
            lambda: states.toggle(character, state.vf_id),
            yes_label=_verb(state),
        )
    return _choose(
        character,
        TITLE,
        [(_action_phrase(s), s.vf_id) for s in offered],
        states.toggle,
        "Go",
    )
