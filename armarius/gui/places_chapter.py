"""The chapter of the saga's Places: a table of them, each after the one it is
inside, whose chosen one the Inspector shows with what may be done to it."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..port import Act, Entry, PlacesView
from .acts import act_button
from .cards import edit_button
from .picks import Pick, Picks, Shown
from .row_tables import row_table
from .sections import section
from .style.tokens import S
from .themes import Palette

type Ask = Callable[[Act], object]


def place_entries(places: PlacesView) -> dict[Pick, Entry]:
    listed = places.listed
    return {Pick(listed.key, each.key): each for each in listed.entries}


def place_shown(p: Palette, ask: Ask) -> Shown:
    """How the Inspector shows a Place."""

    def buttons(entry: Entry) -> QWidget | None:
        if not entry.acts:
            return None
        box = QWidget()
        along = QHBoxLayout(box)
        along.setContentsMargins(0, 0, 0, 0)
        along.setSpacing(S)
        for act in entry.acts:
            deletes = act.intent == "take_off"
            icon = "delete" if deletes else "edit"
            does = partial(ask, act)
            button = edit_button(act.label, p, does, icon, danger=deletes)
            button.setAccessibleName(act.in_full)
            along.addWidget(button)
        along.addStretch(1)
        return box

    return Shown(extra=buttons)


def places_parts(places: PlacesView, p: Palette, picks: Picks, ask: Ask) -> QWidget:
    listed = places.listed
    return section(
        f"{listed.title} ({len(listed.entries)})",
        p,
        row_table(listed, p, picks, ask, depths=places.depths),
        buttons=[
            act_button(act.label, p, partial(ask, act), listed.key)
            for act in listed.acts
        ],
    )
