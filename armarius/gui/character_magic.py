"""The Character sheet's Hermetic Magic chapter: the Arts, the Casting
Scores and the spells known."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial

from PySide6.QtWidgets import QWidget

from ..markup import escape
from ..port import Act, SectionView
from .acts import table_section, wire_listed_view
from .picks import Picks
from .places import at
from .sheet_parts import TextBlock, side_by_side
from .spell_table import SpellsListing, SpellTable
from .style.pieces import chapter_title, data_font, text
from .style.tokens import DATA
from .themes import Palette
from .widgets.ledgers import arts_heat_grid, mark_key
from .xp_table import art_view

__all__ = ["SpellsListing", "magic_parts"]


def magic_parts(
    sections: Mapping[str, SectionView],
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    memory: str,
    listing: SpellsListing,
) -> list[QWidget]:
    """The chapter's parts, for those of its `sections` handed over."""
    parts: list[QWidget] = []
    if (arts := sections.get("arts")) is not None:
        tables: list[QWidget] = []
        for group in arts.groups:
            table = art_view(
                arts, group, p, picks.chooser(arts.key), f"{memory}:{group.title}"
            )
            picks.listed(arts.key, partial(mark_key, table))
            tables.append(at(table, arts.key, group.key))
        both = side_by_side(*tables, spacing=14)
        parts.append(table_section(arts, p, picks, ask, both))
    if (scores := sections.get("casting_scores")) is not None:
        grid = arts_heat_grid(scores, p, picks.chooser(scores.key))
        picks.listed(scores.key, partial(mark_key, grid))
        parts += [chapter_title(scores.title, p), at(grid, scores.key)]
        if scores.notes:
            said = "\n".join(scores.notes)
            parts.append(text(said, p["foreground"], data_font(DATA), wrap=True))
    if (spells := sections.get("spells")) is not None:
        title = f"{spells.title} ({len(spells.entries)})"
        known = SpellTable(spells, p, picks, listing, kept_as="character_spells")
        wire_listed_view(known.view, spells, picks, ask)
        parts.append(table_section(spells, p, picks, ask, known, title=title))
        parts += [TextBlock(escape(note), p) for note in spells.notes]
    return parts
