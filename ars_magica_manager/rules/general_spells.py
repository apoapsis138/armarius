"""General spells (DE pp. 313-314): a magus knows one at the level of the
version learned, any level though usually a multiple of 5, and can't cast
it above or below that level; two levels are two different spells.

A catalog General spell put straight on Known Spells has no level until
it is set (spells.set_known_level), and the rules that need its level
refuse until then rather than guess one.
"""

from __future__ import annotations

import re
from typing import TypeGuard

from .. import catalog
from ..models import Book, Saga, Spell

SOURCE = "Ars Magica Definitive Edition, Spells, General Spells, pp. 313-314"

#: How a known General spell with no level yet shows its level.
LEVEL_NOT_SET = "level not set"


def at_no_level(spell: Spell | None) -> TypeGuard[Spell]:
    """Whether `spell` is a General spell with no level: known so, it has
    none to cast, teach or write until one is set."""
    return spell is not None and spell.level is None


def text_at_no_level(book: Book, saga: Saga) -> bool:
    """Whether the Lab Text or Casting Tablet is of a General spell and has
    no level of its own to give it."""
    return at_no_level(catalog.find_spell(saga, book.spell_id)) and not book.level


def version_name(name: str, level: int) -> str:
    """A character's own version of a General spell: "Ward (15)"."""
    return f"{name} ({level})"


#: The level version_name puts at the end of a General spell's name.
_VERSION = re.compile(r"\s*\(\d+\)\s*$")


def base_name(name: str) -> str:
    """A spell's name without the level version_name gave it: "Ward" for
    "Ward (15)"; any other name as it is."""
    return _VERSION.sub("", name)


def general_of(saga: Saga, spell: Spell | None) -> Spell | None:
    """The General spell `spell` is a character's own version of, as
    version_name names one ("Ward (15)"); None for any other spell."""
    if spell is None or spell.level is None:
        return None
    name = base_name(spell.name)
    if name == spell.name:
        return None
    found = catalog.find_spell_by_name(saga, name)
    return found if at_no_level(found) else None


def not_set_reason(name: str, knower: str = "") -> str:
    """Why a General spell known at no level can't be used yet; `knower`
    names whose Known Spells it is on, when that isn't the user's own."""
    known = (
        f"{knower} knows {name}, a General spell, at no level"
        if knower
        else f"{name} is a General spell known at no level"
    )
    return f"{known}: set its level first (Known Spells, Edit)."


def text_not_set_reason(name: str) -> str:
    """Why a Lab Text or Casting Tablet of a General spell with no level of
    its own can't be copied or rewritten yet."""
    return f"{name} is of a General spell at no level: set its level first."
