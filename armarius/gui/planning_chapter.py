"""The Character sheet's Planning chapter: the season under way, those ahead, and
a calendar of every one that is planned or over."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..port import Fact, PageView, SectionView
from .act_rows import act_rows
from .acts import table_section
from .description_chapter import On, Sections
from .medallions import Medallion
from .row_tables import row_table
from .season_calendar import season_calendar, season_key
from .sections import dim_line, fact_rows, section
from .style.tokens import L

#: Every section of the chapter.
PLANNING = ("this_season", "teaching_requests", "seasons_ahead", "seasons")
_MEDALLION = 25


def planning_parts(sections: Sections, view: PageView, on: On) -> list[QWidget]:
    p, picks, ask = on.p, on.picks, on.ask
    parts: list[QWidget] = []
    if (this := sections.get("this_season")) is not None:
        parts.append(table_section(this, p, picks, ask, _this_season(this, view, on)))
    if (asked := sections.get("teaching_requests")) is not None:
        title = f"{asked.title} ({len(asked.entries)})"
        parts.append(section(title, p, act_rows(asked, p, ask)))
    if (ahead := sections.get("seasons_ahead")) is not None:
        wide = ahead.columns.index("Subject")
        rows = row_table(ahead, p, picks, ask, stretch=wide)
        parts.append(table_section(ahead, p, picks, ask, rows))
    if (every := sections.get("seasons")) is not None:
        shown = (
            (season_key(p), season_calendar(every, view, p, picks))
            if every.entries
            else (dim_line(every.empty, p),)
        )
        parts.append(table_section(every, p, picks, ask, *shown))
    return parts


def _this_season(listed: SectionView, view: PageView, on: On) -> QWidget:
    """What is done with it, beside its medallion once that is planned."""
    facts = [Fact(label=each.cells[0], value=each.cells[1]) for each in listed.entries]
    rows = fact_rows(facts, on.p)
    mark = next((each.season for each in listed.entries if each.season), None)
    if mark is None:
        return rows
    box = QWidget()
    across = QHBoxLayout(box)
    across.setContentsMargins(0, 0, 0, 0)
    across.setSpacing(L)
    medallion = Medallion(
        mark.season,
        mark.year,
        on.p,
        radius=_MEDALLION,
        now=True,
        drawn_as=view.medallions,
    )
    across.addWidget(medallion, 0, Qt.AlignmentFlag.AlignVCenter)
    across.addWidget(rows, 1)
    return box
