"""Which spell a cast form opens on: the one chosen in the character's
Known Spells when it is of the kind the form casts, else the first."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..models import Spell
from .page import Page


def chosen_known_spell(page: Page) -> str | None:
    """The id of the spell chosen in the character's Known Spells, if any."""
    row = page.chosen_row("section-known-spells")
    character = page.character
    if character is None or row is None or not 0 <= row < len(character.spells_known):
        return None
    return character.spells_known[row].spell_id


def start_spell(
    known: Sequence[tuple[Any, Spell]], spell_id: str | None
) -> Spell | None:
    """The spell of `known` (a cast form's list) to open on: `spell_id`'s
    if it is there, else the first."""
    spells = [spell for _known, spell in known]
    chosen = next((spell for spell in spells if spell.id == spell_id), None)
    return chosen or (spells[0] if spells else None)
