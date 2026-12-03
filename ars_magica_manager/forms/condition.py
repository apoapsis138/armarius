"""The Conditions on a character (models.Condition, ADR 0002): the
Conditions section's rows and details, and its one verb, End, which takes a
Condition off before its Duration runs out. The sheet draws them; a
Condition comes from a spell landing (rules.spell_effects), or from a
Virtue's state the player enters and leaves from More (rules.virtue_states).
"""

from __future__ import annotations

from typing import Any

from .. import catalog, seat, viewing
from ..commands import Command, Confirm, Form, Refuse, SectionOps
from ..form_spec import DialogField
from ..markup import escape
from ..models import DIAMETER, Character, Condition, Saga
from ..rules import conditions
from ..rules import virtue_states as states
from ..tables import Table
from ..totals import describe_modifier

STATE_TITLE = "Enter or Leave a State"


def title(character: Character) -> str:
    return f"Conditions ({len(character.conditions)})"


def _modifiers(condition: Condition) -> list[str]:
    return [
        describe_modifier(m.applies_to, m.activity, m.amount, m.multiplier)
        for m in condition.modifiers
    ]


def _origin(condition: Condition) -> str:
    """Where the Condition comes from: its spell, or its Virtue's state."""
    if condition.virtue_id:
        virtue = catalog.load_virtue_flaw_catalog_by_id().get(condition.virtue_id)
        return f"{virtue.name if virtue else condition.virtue_id} (Virtue)"
    return condition.spell_name


def table(character: Character) -> Table:
    """The section's rows: the Condition, the spell or Virtue it comes
    from, its Duration, and what its Modifiers do."""
    return Table(
        ["Condition", "From", "Duration", "Modifiers"],
        [
            [
                escape(conditions.name(c)),
                escape(_origin(c)),
                escape(c.duration),
                escape("; ".join(_modifiers(c))),
            ]
            for c in character.conditions
        ],
        markup=True,
    )


EMPTY = (
    "[dim]None: a spell that leaves a Condition puts it here until its "
    "Duration ends or the storyguide ends it.[/]"
)


def _began(condition: Condition) -> str:
    if condition.fight_id:
        return f"Round {condition.round} of a fight"
    return condition.date


def info(character: Character, index: int | None) -> str:
    """The details panel: the chosen Condition in full."""
    if index is None or not 0 <= index < len(character.conditions):
        return EMPTY
    c = character.conditions[index]
    lines = [f"[b]{escape(conditions.name(c))}[/]  [dim]{escape(c.duration)}[/]"]
    if c.virtue_id:
        lines.append(
            f"The state of {escape(_origin(c))}. Its player leaves it with "
            f"{STATE_TITLE}, beside Health's buttons."
        )
    elif c.spell_name:
        lines.append(f"Left by {escape(c.spell_name)}.")
    began = _began(c)
    if began:
        lines.append(f"Began: {escape(began)}.")
    lines += [escape(m) for m in _modifiers(c)]
    if c.duration == DIAMETER:
        lines.append(
            f"[dim]Ends by itself after {conditions.DIAMETER_ROUNDS} rounds "
            "of its fight, or when the fight ends (DE p. 304).[/]"
        )
    return "\n".join(lines)


def ops(character: Character) -> SectionOps:
    """End on the Conditions section, for the storyguide alone; a row is
    the Condition's index. There is no Add or Edit: a Condition comes from
    a spell, or a Virtue's state (state_step)."""

    def end(index: int) -> Confirm:
        held = character.conditions[index]
        return Confirm(
            f"End {escape(conditions.name(held))}?",
            lambda: conditions.end(character, held.id),
            yes_label="End",
        )

    storyguide = seat.runs_the_saga(viewing.current().player)
    return SectionOps(
        remove=end if storyguide else None,
        rows=lambda: [conditions.name(c) for c in character.conditions],
    )


def _verb(character: Character, vf_id: str) -> str:
    return "Leave" if states.holding(character, vf_id) else "Enter"


def _toggle(character: Character, vf_id: str) -> None:
    if states.holding(character, vf_id):
        states.leave(character, vf_id)
    else:
        states.enter(character, vf_id)


def offers_state(character: Character) -> bool:
    """Whether the character has a Virtue whose state they enter and leave."""
    return bool(states.states(character))


def state_step(saga: Saga, character: Character) -> Command:
    """More's Enter or Leave a State: a yes for the character's one state
    Virtue, or a choice among several, each entered or left as it stands."""
    del saga  # every More step is given the saga; this one needs only the sheet
    found = states.states(character)
    if not found:
        return Refuse(STATE_TITLE, "No Virtue of theirs has a state to enter.")
    if len(found) == 1:
        vf_id, state = found[0].id, found[0].state
        assert state is not None
        verb = _verb(character, vf_id)
        return Confirm(
            f"{verb} {escape(state.condition)}?",
            lambda: _toggle(character, vf_id),
            yes_label=verb,
        )

    def fields() -> list[DialogField]:
        options = [(f"{_verb(character, v.id)} {escape(v.name)}", v.id) for v in found]
        return [DialogField("state", "State", "select", found[0].id, options=options)]

    def apply(values: dict[str, Any]) -> None:
        _toggle(character, values["state"])

    return Form(
        f"{STATE_TITLE}: {escape(character.name)}",
        fields,
        apply,
        save_label="Go",
        help_id="virtue-states",
    )
