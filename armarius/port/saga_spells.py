"""The spells available in a saga: catalog spells and the saga's own in-play
spells, their shared filter facets, and their details.

Pattern: Read Model, as the page they are on is (`saga_content.py`).
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Final

from ..catalog import Catalog, Spell
from ..records import SagaSource
from ..rules import short_arts
from .forms import Act
from .house_rules import AddHouseRuleForm, DeleteHouseRuleForm, EditHouseRuleForm
from .sheet import Entry, Fact, SectionView, Summary, with_text

SPELLS: Final = "spells"

#: Short forms of the longer Range, Duration and Target words in a table cell.
_SHORT_RDT: Final[Mapping[str, str]] = {
    "Arcane Connection": "Arc",
    "Momentary": "Mom",
    "Concentration": "Conc",
    "Diameter": "Diam",
    "Individual": "Ind",
    "Structure": "Str",
}


def spell_facets(spell: Spell, catalog: Catalog) -> tuple[Fact, ...]:
    """The filter facets shared by every spell list: Technique, Form, Type
    (Ritual or Formulaic) and Book, with no Level."""
    return (
        Fact(label="Technique", value=spell.technique.capitalize()),
        Fact(label="Form", value=spell.form.capitalize()),
        Fact(label="Type", value="Ritual" if spell.ritual else "Formulaic"),
        Fact(label="Book", value=catalog.book_code(spell.citation)),
    )


def rdt_short(spell: Spell) -> str:
    """Range/Duration/Target in short for a table cell, as 'Voice/Mom/Ind'."""
    return "/".join(
        _SHORT_RDT.get(part, part)
        for part in (spell.range, spell.duration, spell.target)
    )


def spell_details(spell: Spell, catalog: Catalog) -> Summary:
    """A spell's full details: its Arts and level, parameters, source code and
    description (or summary with the whole text kept for reading in full)."""
    subtitle = f"{spell.technique.capitalize()} {spell.form.capitalize()} {spell.level}"
    facts = [
        Fact(label="Range", value=spell.range),
        Fact(label="Duration", value=spell.duration),
        Fact(label="Target", value=spell.target),
    ]
    if spell.requisites:
        reqs = ", ".join(art.capitalize() for art in spell.requisites)
        facts.append(Fact(label="Requisites", value=reqs))
    if spell.ritual:
        facts.append(Fact(label="Ritual", value="Yes"))
    facts.append(Fact(label="Source", value=catalog.book_code(spell.citation)))
    return with_text(
        Summary(title=spell.label(), subtitle=subtitle, facts=tuple(facts)),
        spell,
    )


def saga_spells(
    sources: Collection[SagaSource], catalog: Catalog, runs: bool
) -> SectionView:
    """Every spell in play in the saga (shipped books and in-play Saga
    sources), sorted by name. Only in-play Saga spells carry Edit and Delete,
    and only for a storyguide."""
    own_source_by_id = {
        kept.id: source.id
        for source in sources
        if source.prefix in catalog.packs
        for kept in source.entries
    }
    entries: list[Entry] = []
    for entry in catalog.entries.values():
        if not isinstance(entry, Spell):
            continue
        source_id = own_source_by_id.get(entry.id)
        acts: tuple[Act, ...] = ()
        if runs and source_id is not None:
            ref = {"source_id": source_id, "entry_id": entry.id}
            acts = (
                Act(label="Edit", form=EditHouseRuleForm(**ref)),
                Act(label="Delete", form=DeleteHouseRuleForm(**ref), intent="take_off"),
            )
        entries.append(
            Entry(
                key=entry.id,
                cells=(
                    entry.label(),
                    short_arts(entry.technique, entry.form, entry.requisites),
                    str(entry.level),
                    rdt_short(entry),
                ),
                art=entry.form,
                facets=spell_facets(entry, catalog),
                citation=entry.citation,
                details=spell_details(entry, catalog),
                acts=acts,
            )
        )
    entries.sort(key=lambda each: (each.cells[0].casefold(), each.key))
    return SectionView(
        key=SPELLS,
        title=f"Spells ({len(entries)})",
        columns=("Spell", "Arts", "Level", "Range/Duration/Target"),
        entries=tuple(entries),
        empty="No spells in play.",
        acts=(Act(label="Add", form=AddHouseRuleForm(kind="spell")),) if runs else (),
        entry_acts=("Edit", "Delete") if runs else (),
    )
