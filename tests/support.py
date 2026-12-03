"""Helpers shared by several test modules (fixtures live in conftest.py)."""

import re

from sagas import (  # noqa: F401  (re-exported for the tests)
    aeolus,
    everything_saga,
    falkenstein,
    first_vf,
    fray,
    literate,
    offer_only,
    quiet,
)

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


def strip_markup(markup: str) -> str:
    """`markup` with simple tags like [b], [dim], [$text-error], [i $label]
    and [/] removed -- enough to check the words and column alignment of a
    panel's text."""
    return re.sub(r"\[/?(?:[a-z]+ )*(?:\$[a-z-]+|[a-z]*)\]", "", markup)
