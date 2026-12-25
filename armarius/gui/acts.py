"""The buttons over a list for what may be done there: with none of its entries
in particular, and with the one chosen in it."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial

from PySide6.QtWidgets import QPushButton, QWidget

from ..artwork import Concept
from ..port import Act, SectionView
from .cards import edit_button
from .picks import Picks
from .places import at
from .themes import Palette

#: The icon of a button, by the first word of its label.
_ICONS: Mapping[str, Concept] = {"Add": "add", "Delete": "delete"}


def act_button(
    label: str,
    p: Palette,
    on_click: Callable[[], object],
    section: str,
    in_full: str = "",
) -> QPushButton:
    """`in_full` is what a screen reader says in place of `label`."""
    icon = _ICONS.get(label.split()[0], "edit")
    button = at(edit_button(label, p, on_click, icon), section, in_full or label)
    if in_full:
        button.setAccessibleName(in_full)
    return button


def list_buttons(
    listed: SectionView,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    but: Callable[[Act], bool] = lambda _: False,
    labels: tuple[str, ...] = (),
    within: QWidget | None = None,
) -> list[QPushButton]:
    """A button for each act of `listed`, then one for each label its entries'
    own acts have, which waits for one of them to be chosen. An act `but` picks
    out has its button elsewhere. `within` is what the buttons are put in, if
    those that wait are to be hidden until then, and `labels` are those of
    buttons to have though no entry has such an act."""
    buttons = [
        act_button(act.label, p, partial(ask, act), listed.key, act.in_full)
        for act in listed.acts
    ]
    named = {entry.key: entry.cells[0] for entry in listed.entries}
    own = (act.label for entry in listed.entries for act in entry.acts if not but(act))
    for label in dict.fromkeys((*labels, *own)):
        acts = {
            entry.key: act
            for entry in listed.entries
            for act in entry.acts
            if act.label == label
        }
        buttons.append(_waiting(label, acts, named, p, picks, ask, listed.key, within))
    return buttons


def _waiting(
    label: str,
    acts: Mapping[str, Act],
    named: Mapping[str, str],
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    section: str,
    within: QWidget | None,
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
        if within is not None:
            button.setVisible(key in named)

    button = act_button(label, p, press, section)
    # One shown while it is in nothing would be a window of its own.
    button.setParent(within)
    choose("")
    picks.listed(section, choose)
    return button
