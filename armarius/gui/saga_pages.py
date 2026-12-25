"""The Saga list: every saga in the save folder, and a way to open another."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QScrollArea

from .. import artwork
from ..saga_list import ListedSaga
from .cards import PageHeader, card_facts, edit_button, record_card, symbol_label
from .style.pieces import Card, card_grid, scrolling_page, serif, text
from .style.tokens import VALUE
from .themes import Palette
from .widgets import button_row


def saga_list_page(
    sagas: Sequence[ListedSaga],
    folder: Path,
    p: Palette,
    open_saga: Callable[[Path], None],
    choose_file: Callable[[], None],
) -> QScrollArea:
    """The Saga list: a card for each saga in `folder`, which opens it, and
    a button that opens a saga saved elsewhere."""
    header = PageHeader(
        "Sagas", f"Choose a saga to open · the saves are in {folder}", p, "saga"
    )
    buttons = button_row(edit_button("Open a Saga File", p, choose_file, "saga"))
    if sagas:
        found = card_grid([_saga_card(saga, p, open_saga) for saga in sagas])
    else:
        found = text(
            "No sagas here yet. Open a Saga File opens one saved elsewhere.",
            p["dim"],
            serif(VALUE, italic=True),
        )
    return scrolling_page(p, header, buttons, found)


def _saga_card(saga: ListedSaga, p: Palette, open_saga: Callable[[Path], None]) -> Card:
    symbol = symbol_label(artwork.icon("saga"), p)
    opens = partial(open_saga, saga.path)
    card = record_card(saga.name, saga.season, p, symbol, opens)
    if saga.counts is not None:
        covenants, characters = saga.counts
        facts = [("Covenants", str(covenants)), ("Characters", str(characters))]
        card_facts(card, facts, p)
    return card
