"""Direct edits to a record's health: what clicking a value on its Health
section does, as a core command (ADR 0034). Each takes the record (a
character, a familiar or a creature: anything holding wounds and a
Fatigue Level) and returns the step the desktop runs, as an Edit form's
Save is run, or None when the click would change nothing. A click
changes only the value it names: no Diary entry, no knock-on between
Wounds and Fatigue, nothing else on the sheet, save that Unconscious ends
the Ríastradh (`set_fatigue`)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from .commands import Act, Confirm
from .markup import escape
from .models import Character, FatigueLevel, Wounds
from .models.character import WoundSeverity
from .rules import body, fatigue, virtue_states
from .rules.fatigue import HasFatigue

SOURCE = (
    "Ars Magica Definitive Edition, Fatigue and Wounds, pp. 403-405; "
    "The Contested Isle, the Ríastradh, p. 121"
)

# -- Fatigue (DE p. 403) --


def set_fatigue(record: HasFatigue, level: FatigueLevel) -> Act | None:
    """Set `record`'s Fatigue Level to `level`; None if it is there
    already, so clicking the lit chip changes and saves nothing. The one
    knock-on: a character set Unconscious leaves the Ríastradh, and its
    line is the note it ends with (The Contested Isle p. 121)."""
    if record.fatigue_level == level:
        return None
    return Act(lambda: fatigue_to(record, level))


def fatigue_to(record: HasFatigue, level: FatigueLevel) -> list[str] | None:
    """Put `record` at `level`, as Health's chip and the Edit Fatigue form
    do: the notes it ends with (a character's Ríastradh ended), or None."""
    fatigue.set_fatigue(record, level)
    if not isinstance(record, Character):
        return None
    return [escape(line) for line in virtue_states.end_at_unconscious(record)] or None


# -- wounds: add or heal one of a severity --


class HasWounds(Protocol):
    """A record with Wounds: a character, a familiar or a creature."""

    wounds: Wounds


def add_wound(record: HasWounds, severity: WoundSeverity) -> Act:
    """Add one plain wound of `severity` (light, medium or heavy): any
    number, with no cap."""
    return Act(lambda: _mark_by_hand(record, severity))


def heal_wound(record: HasWounds, severity: WoundSeverity) -> Act | None:
    """Heal one wound of `severity`, its state with it; None if there is
    none, so there is nothing to run or save."""
    if not getattr(record.wounds, severity):
        return None
    return Act(lambda: body.heal_wound(record.wounds, severity))


# -- Incapacitated and Dead: marked or not (DE pp. 404-405) --


def toggle_incapacitated(record: HasWounds) -> Act:
    """Mark `record` Incapacitated, or clear it: its one Incapacitating
    wound, with its state (clearing forgets its rolls' -1s, as the Wounds
    form does). Not Unconscious: Fatigue stays as it is (DE pp. 403-405)."""
    if record.wounds.incapacitated:
        return Act(lambda: body.heal_wound(record.wounds, "incapacitating"))
    return Act(lambda: _mark_by_hand(record, "incapacitating"))


def _mark_by_hand(record: HasWounds, severity: WoundSeverity) -> None:
    body.add_wound(record.wounds, body.Dealt(severity, body.INJURY, crushing=None))


class NamedWithWounds(HasWounds, Protocol):
    """A record with Wounds and a name for the question Dead asks."""

    name: str


def toggle_dead(record: NamedWithWounds) -> Confirm | Act:
    """Mark `record` Dead, asking first (in case of a misclick), or clear
    it without asking. Death comes from a Dead-column hit or a failed
    Incapacitation Recovery roll (DE pp. 404-405): the storyguide records
    it here; nothing works it out from the other wounds."""
    wounds = record.wounds
    if wounds.dead:
        return Act(lambda: body.clear_death(wounds))
    whom = f" {escape(record.name)}" if record.name else ""
    return Confirm(
        f"Mark{whom} as Dead?",
        lambda: body.die(wounds),
        yes_label="Mark as Dead",
        title="Mark as Dead",
    )


@dataclass(frozen=True)
class MarkedWound:
    """A wound on the Damage Table that is marked or not: the state it
    marks, and what a click on its box does."""

    state: str
    toggle: Callable[[NamedWithWounds], Act | Confirm]


#: The Damage Table's marked wounds (DE p. 404), by the name their box
#: shows; the others (sheets.character's COUNTED_WOUNDS) are counted.
MARKED_WOUNDS: dict[str, MarkedWound] = {
    "Incapacitating": MarkedWound("Incapacitated", toggle_incapacitated),
    "Dead": MarkedWound("Dead", toggle_dead),
}
