"""Direct edits on a Health section: each click is a core command run by
the page, changing only the value it names (no Diary entry, no knock-on
to Fatigue). They work on anything holding Wounds: a character, a
familiar, a creature."""

from __future__ import annotations

from typing import Protocol

from .commands import Act
from .models import Wounds
from .rules import recovery

# -- wounds: add or heal one of a severity --


class Wounded(Protocol):
    """A record with Wounds: a character, a familiar or a creature."""

    wounds: Wounds


def add_wound(record: Wounded, severity: str) -> Act:
    """Add one plain wound of `severity` (light, medium or heavy): any
    number, with no cap."""
    return Act(lambda: recovery.add_wound(record.wounds, severity))


def heal_wound(record: Wounded, severity: str) -> Act:
    """Heal one wound of `severity`, its state with it (nothing if there is
    none)."""
    return Act(lambda: recovery.heal_wound(record.wounds, severity))
