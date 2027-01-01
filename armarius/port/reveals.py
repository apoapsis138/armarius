"""What a change would make known by name, as its form warns of it."""

from __future__ import annotations

from ..commands import Reveal
from ..records import TROUPE, UNNAMED


def reveal_told(told: Reveal, *, joining: bool = False) -> str:
    """The warning, where `joining` says that whoever comes to the lesson later
    will know them too."""
    name = told.hidden.name or UNNAMED
    sharer = told.shared_with
    whose = f"{sharer.name or UNNAMED}'s player"
    if sharer.owner == TROUPE:
        whose = "Every player"
    later = ", and so will anyone who joins this lesson" if joining else ""
    return (
        f"☞ {whose} will know {name} by name{later}. Nothing else of theirs is shown."
    )
