"""Cast from a Known Spells row: the spell's kind picks the form, Cast a
Ritual for a Ritual and Cast a Spell for any other, each with the caster
and the spell settled (their spell_form)."""

from __future__ import annotations

from collections.abc import Callable

from .. import catalog, seat
from ..commands import Command, Refuse
from ..models import Character, Saga
from . import cast_ritual, cast_spell

#: A spell's Ritual flag -> the form that casts it from its row.
FORMS: dict[bool, Callable[[Saga, Character, str], Command]] = {
    True: cast_ritual.spell_form,
    False: cast_spell.spell_form,
}


def casts_from_rows(saga: Saga, magus: Character) -> bool:
    """Whether the magus's Known Spells rows offer Cast here: they have
    Arts, and whoever sits here may act for them."""
    return bool(magus.arts) and not seat.read_only() and seat.may_change(saga, magus)


def row_cast(saga: Saga, magus: Character, spell_id: str) -> Command:
    """The magus casts `spell_id`, one of their Known Spells."""
    spell = catalog.find_spell(saga, spell_id)
    if spell is None:
        return Refuse(cast_spell.TITLE, "That spell is no longer in the saga.")
    return FORMS[spell.ritual](saga, magus, spell.id)
