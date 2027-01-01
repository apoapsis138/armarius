"""The part of the Character sheet's Description on how they fare in body: their
Health while they live, and their Death once they have died."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..port import SectionView
from .acts import act_buttons, table_section
from .description_chapter import On, Sections, facts_of
from .health_figures import fatigue_ladder, wound_track
from .quick_toggles import toggle_row
from .row_tables import row_table
from .sections import dim_line, hint_line, link_line
from .sheet_parts import subheading
from .style.pieces import Card, serif, text
from .style.tokens import VALUE, XS, M

#: Every section drawn here.
HEALTH = (
    "death",
    "wounds",
    "wound_track",
    "fatigue",
    "conditions",
    "toggles",
    "harm",
    "care",
)


def health_parts(sections: Sections, on: On) -> list[QWidget]:
    """Their Death, or else their Health, or neither for one still being made."""
    if (died := sections.get("death")) is not None:
        return [_death(died, sections.get("wound_track"), on)]
    wounds = sections.get("wounds")
    return [] if wounds is None else [_health(wounds, sections, on)]


def _death(died: SectionView, track: SectionView | None, on: On) -> QWidget:
    p = on.p
    said = {entry.key: entry.cells[1] for entry in died.entries}
    shown: list[QWidget] = []
    if words := said.get("Epitaph"):
        quoted = text(
            f"“{words}”", p["foreground"], serif(VALUE, italic=True), wrap=True
        )
        shown.append(quoted)
    facts = [entry for entry in died.entries if entry.key != "Epitaph"]
    shown.append(facts_of(facts, p, 3))
    if track is not None:
        shown += [subheading("Wounds at Death", p), wound_track(track, p, on.ask)]
    return table_section(died, p, on.picks, on.ask, *shown)


def _health(wounds: SectionView, sections: Sections, on: On) -> QWidget:
    p, picks, ask = on.p, on.picks, on.ask
    shown: list[QWidget] = []
    if (track := sections.get("wound_track")) is not None:
        shown.append(wound_track(track, p, ask))
    if wounds.entries:
        shown.append(row_table(wounds, p, picks, ask, spaced=M))
    if (fatigue := sections.get("fatigue")) is not None:
        notes = [hint_line(each, p) for each in fatigue.notes]
        shown += [_headed(fatigue, on), fatigue_ladder(fatigue, ask, *notes)]
    if (conditions := sections.get("conditions")) is not None:
        shown.append(_conditions(conditions, sections.get("toggles"), on))
    if (harm := sections.get("harm")) is not None:
        shown.append(facts_of(harm.entries, p, 4, picks.chooser(harm.key)))
    if (care := sections.get("care")) is not None:
        shown.append(_headed(care, on))
        shown.append(facts_of(care.entries, p, 3, picks.chooser(care.key)))
    return table_section(wounds, p, picks, ask, *shown)


def _headed(listed: SectionView, on: On) -> QWidget:
    """A part's heading, with its buttons at the right and why any that is used
    up can't be pressed beside them."""
    spent = [act.why_not for act in listed.acts if act.is_spent and act.why_not]
    buttons = act_buttons(listed, on.p, on.ask)
    return _across(
        subheading(listed.title, on.p), [*buttons, *(dim_line(w, on.p) for w in spent)]
    )


def _across(heading: QWidget, right: Sequence[QWidget]) -> QWidget:
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(XS)
    row.addWidget(heading, 1, Qt.AlignmentFlag.AlignBottom)
    for each in right:
        row.addWidget(each, 0, Qt.AlignmentFlag.AlignVCenter)
    return box


def _conditions(listed: SectionView, toggles: SectionView | None, on: On) -> QWidget:
    """A card of all that is so of them, each a link to what it does, over the
    switches chosen for it."""
    p = on.p
    card = Card(p)
    card.column.addWidget(_headed(listed, on))
    links = [(entry.key, entry.cells[0]) for entry in listed.entries]
    card.column.addWidget(
        link_line("", links, p["heading"], on.picks.chooser(listed.key), plain=True)
        if links
        else dim_line("—", p)
    )
    if toggles is not None and (switches := toggle_row(toggles, p, on.ask)):
        card.column.addWidget(switches)
    return card
