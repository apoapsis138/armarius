"""The Virtues and Flaws chapter: the Virtues beside the Flaws as cards, and
the buttons for what may be done with them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..markup import markdown_text, plain
from ..port import Act, Entry, Group, SectionView, Summary
from .acts import list_buttons, wire_listed_widgets
from .cards import ClickableCard
from .picks import Picks, mark_among
from .places import at
from .sections import section
from .sheet_parts import side_by_side
from .style.opening import Opening
from .style.pieces import data_font, serif, text, tier_badge
from .style.tokens import DATA, HEADING, HINT, LABEL, VALUE, L
from .themes import Palette


def vf_card(
    entry: Entry, colour: str, p: Palette, on_click: Callable[[], None]
) -> ClickableCard:
    """A Virtue or Flaw as a card edged in `colour`: its name and tier, how
    its text opens, what is wrong with it or advised, and its category, or
    what is said of one with neither."""
    name, tier, category = (*entry.cells, "", "")[:3]
    card = ClickableCard(p, edge=colour, pad=10)
    card.setAccessibleName(name)
    top = QHBoxLayout()
    title = text(name, p["foreground"], serif(HEADING, bold=True), wrap=True)
    top.addWidget(title, 1)
    if tier:
        top.addWidget(tier_badge(tier, colour, p), 0, Qt.AlignmentFlag.AlignTop)
    card.column.addLayout(top)
    details = entry.details or Summary(title=name)
    if details.description:
        words = plain(markdown_text(details.description))
        card.column.addWidget(Opening(words, p["dim"], data_font(DATA)))
    for each in details.remarks:
        ink = p["text-error" if each.mark == "✘" else "foreground"]
        words = f"{each.mark} {each.words}"
        said = text(words, ink, serif(VALUE, symbols=True), wrap=True)
        card.column.addWidget(said)
    card.column.addWidget(
        text(category or entry.note, p["dim"], serif(LABEL, caps=True))
    )
    card.clicked = on_click
    return card


def virtue_parts(
    listed: SectionView, p: Palette, picks: Picks, ask: Callable[[Act], object]
) -> list[QWidget]:
    """The Virtues beside the Flaws, each side with its buttons, then what the
    catalog knows as neither under them both, and what may be done during the
    saga."""
    colours = {"virtue": p["text-success"], "flaw": p["text-error"]}
    choose = picks.chooser(listed.key)
    cards: dict[str, ClickableCard] = {}
    for entry in listed.entries:
        colour = colours.get(entry.group, p["dim"])
        card = vf_card(entry, colour, p, partial(choose, entry.key))
        cards[entry.key] = at(card, listed.key, entry.key)

    def side(group: Group) -> QWidget:
        held = tuple(entry for entry in listed.entries if entry.group == group.key)
        shown = [cards[entry.key] for entry in held]
        none = text(group.empty, p["dim"], serif(HINT, italic=True))
        column = QWidget()
        stack = QVBoxLayout(column)
        stack.setContentsMargins(0, 0, 0, 0)
        own = replace(listed, acts=group.acts, entries=held)
        buttons = list_buttons(
            own, p, picks, ask, labels=group.entry_acts, within=column
        )
        wire_listed_widgets(cards, own, picks, ask)
        stack.addWidget(
            section(
                group.title,
                p,
                *(shown or [none]),
                buttons=buttons,
                title_alone=True,
            )
        )
        stack.addStretch(1)
        return column

    parts = [side_by_side(*map(side, listed.groups), spacing=L)]
    neither = tuple(entry for entry in listed.entries if not entry.group)
    others = replace(listed, entries=neither, acts=())
    wire_listed_widgets(cards, others, picks, ask)
    parts += [cards[entry.key] for entry in neither]
    picks.listed(listed.key, mark_among(cards))
    if listed.acts:
        during = list_buttons(replace(listed, entries=()), p, picks, ask)
        parts.append(section("During the Saga", p, buttons=during))
    return parts
