"""The buttons over a list for what may be done there: with none of its entries
in particular, and with the one chosen in it."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial

from PySide6.QtWidgets import QPushButton

from ..artwork import Concept
from ..port import Act, SectionView
from .cards import edit_button
from .picks import Picks
from .places import at
from .themes import Palette

#: The icon of a button, by the first word of its label.
_ICONS: Mapping[str, Concept] = {"Add": "add", "Delete": "delete"}


def act_button(
    label: str, p: Palette, on_click: Callable[[], None], section: str
) -> QPushButton:
    icon = _ICONS.get(label.split()[0], "edit")
    return at(edit_button(label, p, on_click, icon), section, label)


def list_buttons(
    listed: SectionView,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], None],
    but: Callable[[Act], bool] = lambda _: False,
) -> list[QPushButton]:
    """A button for each act of `listed`, then one for each label its entries'
    own acts have, which waits for one of them to be chosen. An act `but` picks
    out has its button elsewhere."""
    buttons = [act_button(a.label, p, partial(ask, a), listed.key) for a in listed.acts]
    named = {entry.key: entry.cells[0] for entry in listed.entries}
    labels = dict.fromkeys(
        act.label for entry in listed.entries for act in entry.acts if not but(act)
    )
    for label in labels:
        acts = {
            entry.key: act
            for entry in listed.entries
            for act in entry.acts
            if act.label == label
        }
        buttons.append(_waiting(label, acts, named, p, picks, ask, listed.key))
    return buttons


def _waiting(
    label: str,
    acts: Mapping[str, Act],
    named: Mapping[str, str],
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], None],
    section: str,
) -> QPushButton:
    chosen = ""

    def press() -> None:
        ask(acts[chosen])

    def choose(key: str) -> None:
        nonlocal chosen
        chosen = key
        button.setEnabled(key in acts)
        why = f"Not for {named[key]}." if key in named else "Choose a row first."
        button.setToolTip("" if key in acts else why)

    button = act_button(label, p, press, section)
    choose("")
    picks.listed(section, choose)
    return button
