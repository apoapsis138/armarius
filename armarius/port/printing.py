"""A character's printed sheet, for paper or a Markdown file: read in one
snapshot as the copy's reader may have it, and laid out by `print_layout`."""

from __future__ import annotations

from ..catalog import Catalog, Spell
from ..print_layout import (
    STORYGUIDE_COPY,
    Document,
    KnownSpell,
    PrintedCharacter,
    PrintOptions,
    character_document,
)
from ..records import TakenEntry
from ..rules import casting_score, casting_total, short_arts, size_total, soak_total
from ..seats import Viewer
from ..store import SagaReads
from .creation import character_read
from .description import OUT_OF_PLAY
from .sheet import SeenContext
from .views import UNKNOWN, character_sheet


def printed_sheet(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    options: PrintOptions,
) -> Document | None:
    """The sheet of the character with that id, as `options` has it; None if
    there is none `viewer` may read. A Storyguide copy holds what `viewer`
    may read, so only the character's storyguide has more on it."""
    for_players = options.copy != STORYGUIDE_COPY
    with saga.snapshot():
        sheet = character_sheet(
            saga, viewer, character_id, catalog, for_players=for_players
        )
        found = character_read(
            saga, viewer, character_id, catalog, for_players=for_players
        )
    if sheet is None or found is None:
        return None
    context, _ = found
    rules = context.rules
    casts = any(section.key == "spells" for section in sheet.sections)
    known = context.character.spells if casts else ()
    printed = PrintedCharacter(
        sheet=sheet,
        spells=tuple(_known_spell(context, held) for held in known),
        size=size_total(rules).total,
        soak=soak_total(rules).total,
        encumbrance=context.character.encumbrance,
    )
    return character_document(printed, options)


def _known_spell(context: SeenContext, held: TakenEntry) -> KnownSpell:
    catalog, rules = context.catalog, context.rules
    spell, name = catalog.get(held.id), catalog.label(held)
    if not isinstance(spell, Spell):
        out = catalog.set_aside(held.id)
        return KnownSpell(name=name, note=OUT_OF_PLAY if out else UNKNOWN)
    # Printed as cast outside a focus, as the sheet shows it.
    score = casting_score(rules, spell, within_focus=False)
    return KnownSpell(
        name=name,
        form=spell.form,
        level=spell.level,
        arts=short_arts(spell.technique, spell.form, spell.requisites),
        ritual=spell.ritual,
        range=spell.range,
        duration=spell.duration,
        target=spell.target,
        casting_total=casting_total(rules, score).total,
        text=spell.text,
    )
