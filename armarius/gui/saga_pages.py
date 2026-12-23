"""The Saga list, and an open saga's covenants and characters. Each draws
what it is given and calls back to the window."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QWidget

from .. import artwork
from ..records import Character, Covenant, SagaInfo
from ..saga_list import ListedSaga
from .cards import (
    ClickableCard,
    card_facts,
    card_title,
    edit_button,
    page_header,
    symbol_label,
)
from .style.pieces import Card, card_grid, chapter_title, scrolling_page, serif, text
from .style.tokens import VALUE
from .themes import Palette


def saga_list_page(
    sagas: Sequence[ListedSaga],
    folder: Path,
    p: Palette,
    open_saga: Callable[[Path], None],
    choose_file: Callable[[], None],
) -> QScrollArea:
    """The Saga list: a card for each saga in `folder`, which opens it, and
    a button that opens a saga saved elsewhere."""
    header = page_header(
        "Sagas", f"Choose a saga to open · the saves are in {folder}", p, "saga"
    )
    buttons = QWidget()
    row = QHBoxLayout(buttons)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(edit_button("Open a Saga File", p, choose_file, "saga"))
    row.addStretch(1)
    if sagas:
        found = card_grid([_saga_card(saga, p, open_saga) for saga in sagas])
    else:
        found = text(
            "No sagas here yet. Open a Saga File opens one saved elsewhere.",
            p["dim"],
            serif(VALUE, italic=True),
        )
    return scrolling_page(p, header, buttons, found)


def _saga_card(
    saga: ListedSaga, p: Palette, open_saga: Callable[[Path], None]
) -> ClickableCard:
    card = ClickableCard(p, pad=16)
    card.setAccessibleName(saga.name)
    card_title(card, saga.name, saga.season, p, symbol_label(artwork.icon("saga"), p))
    if saga.counts is not None:
        covenants, characters = saga.counts
        facts = [("Covenants", str(covenants)), ("Characters", str(characters))]
        card_facts(card, facts, p)
    card.clicked = lambda: open_saga(saga.path)
    return card


def saga_page(
    info: SagaInfo,
    covenants: Sequence[Covenant],
    characters: Sequence[Character],
    p: Palette,
    open_character: Callable[[str], None],
) -> QScrollArea:
    """An open saga's covenants and characters, by name; a character's card
    opens their sheet."""
    held: list[Card] = []
    for covenant in sorted(covenants, key=lambda c: c.name):
        held.append(_record_card(Card(p, pad=16), covenant.name, "", "covenant", p))
    played: list[Card] = []
    for character in sorted(characters, key=lambda c: (c.name, c.concept)):
        card = ClickableCard(p, pad=16)
        card.setAccessibleName(character.name)
        card.clicked = partial(open_character, character.id)
        words = (character.name, character.concept)
        played.append(_record_card(card, *words, "character", p))
    parts = [page_header(info.name, f"{info.season} {info.year}", p, "saga")]
    for heading, cards in (("Covenants", held), ("Characters", played)):
        parts.append(chapter_title(f"{heading} ({len(cards)})", p))
        parts.append(card_grid(cards))
    return scrolling_page(p, *parts)


def _record_card(
    card: Card, name: str, subtitle: str, concept: artwork.Concept, p: Palette
) -> Card:
    card_title(card, name, subtitle, p, symbol_label(artwork.icon(concept), p))
    return card
