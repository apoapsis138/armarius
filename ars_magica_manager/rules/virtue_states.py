"""Virtues whose holder enters and leaves a state (ADR 0002): the virtue
catalog gives each a Condition (`VirtueFlawDef.state`), which the character
is in while the state holds, so its Modifiers count only then.

- Ríastradh: immune to Fatigue penalties while the battle frenzy lasts,
  which ends when the character falls Unconscious (`end_at_unconscious`).
- Dream Magic: a spirit in a dream ignores Fatigue loss and its penalties;
  the body's wounds stay with the body, and only dream wounds hurt it
  (tmre_dreams counts those).
- Living Ghost: a ghostly body ignores wound and Fatigue penalties.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .. import catalog
from ..models import Character, Combatant, Condition, VirtueFlawDef, VirtueFlawInstance
from .battle_transformation import RIASTRADH

SOURCE = (
    "The Contested Isle, Chapter Seven: Gaelic Heroes, Ríastradh, p. 121; "
    "The Mysteries Revised Edition, Chapter Five: Living Ghost, p. 74, and "
    "Chapter Six: Dream Magic, p. 106"
)


@dataclass(frozen=True)
class State:
    """A state the character may enter or leave: its Virtue's id, the
    Condition's name, whether they are in it, and any custom button words."""

    vf_id: str
    name: str
    held: bool
    enter_label: str = ""
    leave_label: str = ""


def virtue_name(vf_id: str) -> str:
    """The Virtue's name in the catalog, or its id when the catalog lacks it."""
    entry = catalog.load_virtue_flaw_catalog_by_id().get(vf_id)
    return entry.name if entry else vf_id


def leave_label_for(vf_id: str) -> str:
    """The catalog's custom leave-button word for `vf_id`, or "" for Leave."""
    entry = catalog.load_virtue_flaw_catalog_by_id().get(vf_id)
    return entry.state_leave_label if entry else ""


def states(character: Character) -> list[VirtueFlawDef]:
    """The character's Virtues that carry a state, in sheet order, once each."""
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    found: dict[str, VirtueFlawDef] = {}
    for vf in character.virtues_flaws:
        entry = by_id.get(vf.vf_id)
        if entry is not None and entry.state is not None:
            found.setdefault(entry.id, entry)
    return list(found.values())


def offered(character: Character) -> list[State]:
    """The states the character may enter or leave: their Virtues' states,
    then any they are still in whose Virtue has gone from the sheet, which
    they may only leave."""
    found = [
        State(
            v.id,
            v.state.condition,
            holding(character, v.id) is not None,
            v.state_enter_label,
            v.state_leave_label,
        )
        for v in states(character)
        if v.state is not None
    ]
    kept = {s.vf_id for s in found}
    found += [
        State(c.virtue_id, c.name, True)
        for c in character.conditions
        if c.virtue_id and c.virtue_id not in kept
    ]
    return found


def holding(character: Character | Combatant, vf_id: str) -> Condition | None:
    """The Condition of the Virtue `vf_id`'s state, while the character is in it."""
    return next((c for c in character.conditions if c.virtue_id == vf_id), None)


def enter(character: Character, vf_id: str) -> Condition:
    """Put the character in the state of their Virtue `vf_id` (no change if
    they are in it already); the Condition it holds."""
    entry = next((v for v in states(character) if v.id == vf_id), None)
    if entry is None or entry.state is None:
        raise ValueError(f"{character.name} has no {virtue_name(vf_id)} to enter.")
    held = holding(character, vf_id)
    if held is not None:
        return held
    condition = Condition(
        name=entry.state.condition,
        # Copies: the catalog's own stay as they are.
        modifiers=[replace(m) for m in entry.state.modifiers],
        virtue_id=entry.id,
    )
    character.conditions.append(condition)
    return condition


def leave(character: Character | Combatant, vf_id: str) -> Condition | None:
    """Take the character out of the state of their Virtue `vf_id`; the
    Condition that ended, or None when they weren't in it."""
    held = holding(character, vf_id)
    if held is not None:
        character.conditions.remove(held)
    return held


def end_at_unconscious(
    holder: Character | Combatant, *, knocked_out: bool = False
) -> list[str]:
    """End the Ríastradh of a character fallen Unconscious: it lasts until
    they lose consciousness (The Contested Isle p. 121), so wounds alone,
    even Incapacitating, keep it. Called wherever Fatigue rises, and after
    a Fight's blow, `knocked_out` by an Incapacitating or Fatal Bruise
    (Lords of Men p. 131); the line it ends with, or none. Undoing the
    Fatigue doesn't enter it again."""
    if holder.fatigue_level != "unconscious" and not knocked_out:
        return []
    ended = leave(holder, RIASTRADH)
    return [f"{holder.name}'s {ended.name} ends (Unconscious)."] if ended else []


def toggle(character: Character, vf_id: str) -> None:
    """Enter the state, or leave it when the character is in it."""
    if leave(character, vf_id) is None:
        enter(character, vf_id)


def on_virtue_added(character: Character, vf_id: str) -> Condition | None:
    """Enter the state of `vf_id` when it begins held (Guardian Angel)."""
    entry = catalog.load_virtue_flaw_catalog_by_id().get(vf_id)
    if entry is None or entry.state is None or not entry.state_starts_held:
        return None
    return enter(character, vf_id)


def on_virtue_removed(
    character: Character,
    vf_id: str,
    instance: VirtueFlawInstance,
) -> Condition | None:
    """Leave a starts-held Virtue's state when its last copy is removed."""
    entry = catalog.load_virtue_flaw_catalog_by_id().get(vf_id)
    if entry is None or not entry.state_starts_held:
        return None
    if any(vf is not instance and vf.vf_id == vf_id for vf in character.virtues_flaws):
        return None
    return leave(character, vf_id)


def seed_held(character: Character) -> None:
    """Enter every Virtue state that starts held on `character` (for saves
    made before those Virtues carried a state Condition)."""
    for entry in states(character):
        if entry.state_starts_held:
            enter(character, entry.id)
