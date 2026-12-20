"""The Conditions on a character (models.Condition, ADR 0002): the
Conditions section's rows and details, and its verbs: End, which takes a
Condition off before its Duration runs out, and Edit, which keeps a
spell's aid to Recovery up past it. The sheet draws them; a
Condition comes from a spell landing (rules.spell_effects), or from a
Virtue's state the player enters and leaves (forms.virtue_states).
"""

from __future__ import annotations

from typing import Any

from .. import seat, viewing
from ..commands import Confirm, Form, Refuse, SectionOps
from ..form_spec import DialogField
from ..markup import escape
from ..models import DIAMETER, Character, Condition
from ..rules import conditions
from ..rules import virtue_states as states
from ..tables import Table
from ..totals import describe_modifier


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
        return f"{states.virtue_name(condition.virtue_id)} (Virtue)"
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
            "Leave, on the state band over the Characteristics."
        )
    elif c.spell_name:
        lines.append(f"Left by {escape(c.spell_name)}.")
    began = _began(c)
    if began:
        lines.append(f"Began: {escape(began)}.")
    lines += [escape(m) for m in _modifiers(c)]
    if c.kept_up:
        lines.append(
            "Kept up: its spell is cast again before it ends, so it holds "
            "until the storyguide ends it or unticks this with Edit."
        )
    elif c.seasons_held:
        held = "season" if c.seasons_held == 1 else "seasons"
        lines.append(f"Held {c.seasons_held} {held} of {conditions.YEAR_SEASONS}.")
    if c.duration == DIAMETER:
        lines.append(
            f"[dim]Ends by itself after {conditions.DIAMETER_ROUNDS} rounds "
            "of its fight, or when the fight ends (DE p. 304).[/]"
        )
    return "\n".join(lines)


KEPT_UP = "kept_up"
KEPT_UP_HINT = "Offered on a Condition from a Diameter, Sun, Moon or Year spell."


def ops(character: Character) -> SectionOps:
    """Edit and End on the Conditions section, for the storyguide alone; a
    row is the Condition's index. There is no Add: a Condition comes from
    a spell, or a Virtue's state (forms.virtue_states). Edit ticks Kept up
    on any Condition from a Diameter, Sun, Moon or Year spell, which a
    caster may recast before it ends (DE p. 304)."""

    def edit(index: int) -> Form | Refuse:
        held = character.conditions[index]
        if not conditions.can_keep_up(held) and not held.kept_up:
            return Refuse(
                "Edit a Condition",
                "Only a Condition from a Diameter, Sun, Moon or Year spell "
                "can be kept up; others hold until their Duration ends or "
                "they are ended.",
            )

        def apply(values: dict[str, Any]) -> None:
            held.kept_up = bool(values.get(KEPT_UP))

        return Form(
            escape(conditions.name(held)),
            lambda: [
                DialogField(
                    KEPT_UP,
                    "Kept up (its spell cast again before it ends)",
                    "check",
                    held.kept_up,
                    hint=KEPT_UP_HINT,
                )
            ],
            apply,
        )

    def end(index: int) -> Confirm:
        held = character.conditions[index]
        return Confirm(
            f"End {escape(conditions.name(held))}?",
            lambda: conditions.end(character, held.id),
            yes_label="End",
        )

    storyguide = seat.runs_the_saga(viewing.current().player)
    return SectionOps(
        edit=edit if storyguide else None,
        remove=end if storyguide else None,
        rows=lambda: [conditions.name(c) for c in character.conditions],
    )
