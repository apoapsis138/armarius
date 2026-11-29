"""Direct edits to a record's health: what clicking a value on its Health
section does, as a core command (ADR 0034). Each takes the record (a
character, a familiar or a creature: anything holding wounds and a
Fatigue Level) and returns the step a front-end runs, as an Edit form's
Save is run, or None when the click would change nothing. A click
changes only the value it names: no Diary entry, nothing else on the
sheet."""

from __future__ import annotations

from typing import Protocol

from .commands import Act
from .models import FatigueLevel

SOURCE = "Ars Magica Definitive Edition, Fatigue, p. 403"

# -- Fatigue (DE p. 403) --


class Tiring(Protocol):
    """Anything with a Fatigue Level to set."""

    fatigue_level: FatigueLevel


def set_fatigue(record: Tiring, level: FatigueLevel) -> Act | None:
    """Set `record`'s Fatigue Level to `level`; None if it is there
    already, so clicking the lit chip changes and saves nothing."""
    if record.fatigue_level == level:
        return None

    def apply() -> None:
        record.fatigue_level = level

    return Act(apply)
