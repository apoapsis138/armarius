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
from .plain_text import set_plain_tooltip
from .sections import section
from .themes import Palette

#: The icon of a button, by its label or the first word of it.
_ICONS: Mapping[str, Concept] = {
    "Add": "add",
    "Delete": "delete",
    "Import Pack": "import",
    "New Source": "add",
    "Remove": "delete",
    "Reveal": "open",
    "Hide": "secrets",
}


def act_button(
    label: str,
    p: Palette,
    on_click: Callable[[], object],
    section: str,
    in_full: str = "",
    icon: Concept | None = None,
) -> QPushButton:
    """`in_full` is what a screen reader says in place of `label`."""
    icon = icon or _ICONS.get(label) or _ICONS.get(label.split()[0], "edit")
    button = at(edit_button(label, p, on_click, icon), section, in_full or label)
    if in_full:
        button.setAccessibleName(in_full)
    return button


def table_section(
    listed: SectionView,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
    *shown: QWidget,
    title: str = "",
    but: Callable[[Act], bool] = lambda _: False,
) -> QWidget:
    """A section of a page: its heading, in place of which `title` may be
    said, with the buttons for what may be done there, over what is `shown`
    of it."""
    buttons = list_buttons(listed, p, picks, ask, but, listed.entry_acts)
    return section(title or listed.title, p, *shown, buttons=buttons)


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
    own acts have, which waits for one of them to be chosen, then one for each
    of its `then`. An act `but` picks out has its button elsewhere. `within`
    is what the buttons are put in, if those that wait are to be hidden until
    then, and `labels` are those of buttons to have though no entry has such
    an act."""
    buttons = [
        act_button(act.label, p, partial(ask, act), listed.key, act.in_full)
        for act in listed.acts
    ]
    named = {entry.key: entry.cells[0] for entry in listed.entries}
    then = {act.label for act in listed.then}
    own = (act.label for entry in listed.entries for act in entry.acts if not but(act))
    for label in dict.fromkeys((*labels, *own)):
        if label not in then:
            acts = _own(listed, label)
            buttons.append(
                _waiting(label, acts, named, p, picks, ask, listed.key, within)
            )
    buttons += [_starting(act, listed, p, picks, ask) for act in listed.then]
    return buttons


def _own(listed: SectionView, label: str) -> dict[str, Act]:
    """The act of that label each entry has, by its key."""
    return {
        entry.key: act
        for entry in listed.entries
        for act in entry.acts
        if act.label == label
    }


def _starting(
    first: Act,
    listed: SectionView,
    p: Palette,
    picks: Picks,
    ask: Callable[[Act], object],
) -> QPushButton:
    """A button for `first`, or for what the chosen entry has in its place."""
    acts, chosen = _own(listed, first.label), ""

    def press() -> None:
        ask(acts.get(chosen, first))

    def choose(key: str) -> None:
        nonlocal chosen
        chosen = key

    picks.listed(listed.key, choose)
    return act_button(first.label, p, press, listed.key, first.in_full, "edit")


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
        set_plain_tooltip(button, "" if key in acts else why)
        if within is not None:
            button.setVisible(key in named)

    button = act_button(label, p, press, section)
    # One shown while it is in nothing would be a window of its own.
    button.setParent(within)
    choose("")
    picks.listed(section, choose)
    return button
