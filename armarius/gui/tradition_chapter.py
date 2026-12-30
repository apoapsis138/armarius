"""The Character sheet's chapter for the magical tradition they belong to: what
the book says of it, and the Abilities it brings."""

from __future__ import annotations

from functools import partial

from PySide6.QtWidgets import QWidget

from ..port import Entry, SectionView
from .acts import table_section, wire_listed_view
from .cards import edit_button
from .description_chapter import On
from .places import at
from .sections import dim_line, prose, section
from .widgets.ledgers import mark_key
from .widgets.reading import READ_IN_FULL, Reading
from .xp_table import ability_view


def tradition_parts(
    line: Entry, listed: SectionView, on: On, widths: str
) -> list[QWidget]:
    """What is said of the tradition on `line`, over its Abilities, whose
    columns are kept as wide as they were under the name `widths`."""
    parts = [_about(line, listed.title, on)]
    if not listed.entries:
        return parts
    table = ability_view(listed, on.p, on.picks.chooser(listed.key), widths)
    on.picks.listed(listed.key, partial(mark_key, table))
    wire_listed_view(table, listed, on.picks, on.ask)
    title, shown = f"Abilities ({len(listed.entries)})", at(table, listed.key)
    parts.append(table_section(listed, on.p, on.picks, on.ask, shown, title=title))
    return parts


def _about(line: Entry, title: str, on: On) -> QWidget:
    p, details = on.p, line.details
    if details is None:
        return section(title, p, dim_line(line.note, p))
    buttons: list[QWidget] = []
    if details.abridged:
        reading = Reading()
        button = edit_button(
            READ_IN_FULL,
            p,
            lambda: reading.open(button.window(), p, details, line.citation),
            "open",
        )
        buttons.append(button)
    said = prose(details.description, p)
    return section(title, p, said, buttons=buttons)
