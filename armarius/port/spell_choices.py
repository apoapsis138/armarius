"""Shared spell filter facets for every spell list."""

from __future__ import annotations

from typing import Final

from ..catalog import Catalog, Spell
from .sheet import Fact

SPELL_FILTERS: Final = ("Technique", "Form", "Type", "Book")


def spell_facets(spell: Spell, catalog: Catalog) -> tuple[Fact, ...]:
    """The filter facets shared by every spell list: Technique, Form, Type
    (Ritual or Formulaic) and Book."""
    return (
        Fact(label="Technique", value=spell.technique.capitalize()),
        Fact(label="Form", value=spell.form.capitalize()),
        Fact(label="Type", value="Ritual" if spell.ritual else "Formulaic"),
        Fact(label="Book", value=catalog.book_code(spell.citation)),
    )
