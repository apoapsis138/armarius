"""Helpers shared by several test modules (fixtures live in conftest.py)."""

import re
from pathlib import Path

from sagas import (  # noqa: F401  (re-exported for the tests)
    aeolus,
    everything_saga,
    literate,
    offer_only,
    quiet,
)

#: What the desktop's pages remember for the whole process, keyed by saga
#: (and Tribunal), by module: each name and what makes it empty again.
#: conftest starts every test with these empty, since every
#: everything_saga() has the same ids.
PAGE_MEMORY: dict[str, dict[str, type]] = {
    "ars_magica_manager.gui.hall": {"CHOSEN": dict, "SEEN": dict, "ROLLED": set},
    "ars_magica_manager.gui.tribunal": {"SHOWN": dict, "UNATTENDED": dict},
    "ars_magica_manager.gui.polemic": {"_CHOICES": dict},
    "ars_magica_manager.gui.mystery_cults": {"_CHOICES": dict},
    "ars_magica_manager.gui.character_sheet": {"_XP_DRAWN": dict},
}

#: What a character who falls Unconscious in the Ríastradh is told.
RIASTRADH_ENDS = "Ríastradh ends (Unconscious)."


def in_the_riastradh(character, level: str):
    """`character` in the warp-spasm at Fatigue `level`, the Virtue added."""
    from ars_magica_manager.models import VirtueFlawInstance
    from ars_magica_manager.rules import virtue_states

    character.virtues_flaws.append(VirtueFlawInstance("vf_r_astradh"))
    virtue_states.enter(character, "vf_r_astradh")
    character.fatigue_level = level
    return character


class Heard:
    """A sound player (gui/sounds.py) that writes down each cue it was
    asked to play."""

    def __init__(self) -> None:
        self.cues: list[str] = []

    def play(self, path: Path) -> None:
        self.cues.append(path.stem)


def strip_markup(markup: str) -> str:
    """`markup` with simple tags like [b], [dim], [$text-error], [i $label]
    and [/] removed -- enough to check the words and column alignment of a
    panel's text."""
    return re.sub(r"\[/?(?:[a-z]+ )*(?:\$[a-z-]+|[a-z]*)\]", "", markup)
