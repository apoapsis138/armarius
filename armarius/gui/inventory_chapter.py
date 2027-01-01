"""The Character sheet's Inventory chapter: what they have with them, how much
it weighs them down, their raw vis and their books."""

from __future__ import annotations

from functools import partial

from PySide6.QtWidgets import QWidget

from ..port import SectionView
from .acts import act_button, acts_called, names_of, table_section, waiting_button
from .description_chapter import On, Sections, facts_of
from .row_tables import row_table
from .sections import dim_line, section
from .sheet_parts import subheading

#: The lists of the chapter, in the order they are shown.
LISTS = ("weapons", "armor", "other_items")


def inventory_parts(sections: Sections, on: On) -> list[QWidget]:
    """The chapter's sections, in the order they are drawn."""
    vis, books = (_counted(sections[key], on) for key in ("raw_vis", "books"))
    return [_gear(sections, on), vis, books]


def _counted(listed: SectionView, on: On) -> QWidget:
    """A table of its own, with how many rows it has in its title."""
    p, picks, ask = on.p, on.picks, on.ask
    table = row_table(listed, p, picks, ask)
    title = f"{listed.title} ({len(listed.entries)})"
    return table_section(listed, p, picks, ask, table, title=title)


def _gear(sections: Sections, on: On) -> QWidget:
    """What it all weighs, then a table of each kind they have any of. One row
    of buttons does for them all."""
    p, picks, gear = on.p, on.picks, sections["personal_gear"]
    lists = [sections[key] for key in LISTS]
    held = [entry for each in lists for entry in each.entries]
    named = names_of(held)
    buttons = [
        act_button(act.label, p, partial(on.ask, act), gear.key, act.in_full)
        for act in gear.acts
    ]
    buttons += [
        waiting_button(
            label,
            acts_called(label, held),
            named,
            p,
            picks,
            on.ask,
            gear.key,
            also=LISTS,
        )
        for label in lists[0].entry_acts
    ]
    shown: list[QWidget] = [
        facts_of(gear.entries, p, 4, choose=picks.chooser(gear.key)),
        *(dim_line(note, p) for note in gear.notes),
    ]
    for each in lists:
        if each.entries:
            shown.append(subheading(each.title, p))
            shown.append(row_table(each, p, picks, on.ask, gear.acts))
    if not held:
        shown.append(dim_line(gear.empty, p))
    return section(f"{gear.title} ({len(held)})", p, *shown, buttons=buttons)
