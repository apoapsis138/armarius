"""The Conditions on a character (models.Condition, ADR 0002): the
Conditions section's rows and details, and its one verb, End, which takes a
Condition off before its Duration runs out. The sheet draws them; a
Condition comes from a spell landing (rules.spell_effects), or from a
Virtue's state the player enters and leaves (forms.virtue_states).
"""

from __future__ import annotations

from .. import seat, viewing
from ..commands import Confirm, SectionOps
from ..markup import escape
from ..models import DIAMETER, Character, Condition
from ..rules import conditions
from ..rules import virtue_states as states
from ..tables import Table
from ..totals import describe_modifier
from . import virtue_states as state_forms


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
            f"{state_forms.TITLE}, beside Health's buttons."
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
    a spell, or a Virtue's state (forms.virtue_states)."""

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
