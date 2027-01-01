"""The Character sheet's Planning chapter: the season under way, those ahead, and
a calendar of every one that is planned or over."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from .acts import table_section
from .description_chapter import On, Sections
from .row_tables import row_table

#: Every section of the chapter, in the order they are shown.
PLANNING = ("this_season", "seasons_ahead", "seasons")


def planning_parts(sections: Sections, on: On) -> list[QWidget]:
    shown = [sections[key] for key in PLANNING if key in sections]
    return [
        table_section(
            each, on.p, on.picks, on.ask, row_table(each, on.p, on.picks, on.ask)
        )
        for each in shown
    ]
