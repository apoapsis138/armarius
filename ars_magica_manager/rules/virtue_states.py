"""Virtues whose holder enters and leaves a state (ADR 0002): the virtue
catalog gives each a Condition (`VirtueFlawDef.state`), which the character
is in while the state holds, so its Modifiers count only then.

- Ríastradh: immune to Fatigue penalties while the battle frenzy lasts.
- Dream Magic: a spirit in a dream ignores Fatigue loss and its penalties,
  though wounds still hurt it.
- Living Ghost: a ghostly body ignores wound and Fatigue penalties.
"""

from __future__ import annotations

from .. import catalog
from ..models import Character, Condition, VirtueFlawDef

SOURCE = (
    "The Contested Isle, Chapter Seven: Gaelic Heroes, Ríastradh, p. 121; "
    "The Mysteries Revised Edition, Chapter Five: Living Ghost, p. 74, and "
    "Chapter Six: Dream Magic, p. 106"
)


def states(character: Character) -> list[VirtueFlawDef]:
    """The character's Virtues that carry a state, in sheet order, once each."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    found: dict[str, VirtueFlawDef] = {}
    for vf in character.virtues_flaws:
        entry = by_id.get(vf.vf_id)
        if entry is not None and entry.state is not None:
            found.setdefault(entry.id, entry)
    return list(found.values())


def holding(character: Character, vf_id: str) -> Condition | None:
    """The Condition of the Virtue `vf_id`'s state, while the character is in it."""
    return next((c for c in character.conditions if c.virtue_id == vf_id), None)


def enter(character: Character, vf_id: str) -> Condition:
    """Put the character in the state of their Virtue `vf_id` (no change if
    they are in it already); the Condition it holds."""
    entry = next((v for v in states(character) if v.id == vf_id), None)
    if entry is None or entry.state is None:
        wanted = catalog.load_virtue_flaw_catalog_by_id().get(vf_id)
        raise ValueError(
            f"{character.name} has no {wanted.name if wanted else vf_id} to enter."
        )
    held = holding(character, vf_id)
    if held is not None:
        return held
    condition = Condition(
        name=entry.state.condition,
        modifiers=list(entry.state.modifiers),
        virtue_id=entry.id,
    )
    character.conditions.append(condition)
    return condition


def leave(character: Character, vf_id: str) -> Condition | None:
    """Take the character out of the state of their Virtue `vf_id`; the
    Condition that ended, or None when they weren't in it."""
    held = holding(character, vf_id)
    if held is not None:
        character.conditions.remove(held)
    return held
