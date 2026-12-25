"""The Saga list, and an open saga's covenants and characters. Each draws
what it is given and calls back to the window."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QHBoxLayout, QScrollArea

from .. import artwork
from ..records import Character, Covenant, SagaInfo
from ..saga_list import ListedSaga
from ..settings import JoinedSaga
from .cards import (
    ClickableCard,
    card_facts,
    card_title,
    edit_button,
    page_header,
    symbol_label,
)
from .style.pieces import Card, card_grid, chapter_title, scrolling_page, serif, text
from .style.tokens import VALUE, S
from .themes import Palette
from .widgets import button_row


@dataclass(frozen=True, slots=True)
class HostedShelfActions:
    """Callbacks for Join a Saga and Hosted elsewhere cards on the Sagas page."""

    join_saga: Callable[[], None]
    rejoin: Callable[[JoinedSaga], None]
    change_passcode: Callable[[JoinedSaga], None]
    leave_saga: Callable[[JoinedSaga], None]


def saga_list_page(
    sagas: Sequence[ListedSaga],
    folder: Path,
    p: Palette,
    open_saga: Callable[[Path], None],
    choose_file: Callable[[], None],
    hosted: Sequence[JoinedSaga] = (),
    hosted_actions: HostedShelfActions | None = None,
) -> QScrollArea:
    """The Saga list: a card for each saga in `folder`, Hosted elsewhere
    cards for joined sagas, and buttons to open a file or join a hosted saga."""
    header = page_header(
        "Sagas", f"Choose a saga to open · the saves are in {folder}", p, "saga"
    )
    row_buttons = [edit_button("Open a Saga File", p, choose_file, "saga")]
    if hosted_actions is not None:
        row_buttons.append(
            edit_button("Join a Saga", p, hosted_actions.join_saga, "join")
        )
    buttons = button_row(*row_buttons)
    cards: list[Card] = [_saga_card(saga, p, open_saga) for saga in sagas]
    if hosted_actions is not None:
        cards += [_hosted_card(item, p, hosted_actions) for item in hosted]
    if cards:
        found = card_grid(cards)
    else:
        found = text(
            "No sagas here yet. Open a Saga File opens one saved elsewhere, "
            "or Join a Saga joins a hosted one.",
            p["dim"],
            serif(VALUE, italic=True),
        )
    return scrolling_page(p, header, buttons, found)


def _hosted_card(
    saga: JoinedSaga, p: Palette, actions: HostedShelfActions
) -> ClickableCard:
    card = ClickableCard(p, pad=16)
    card.setAccessibleName(saga.display_name)
    card_title(
        card,
        saga.display_name,
        "Hosted elsewhere · join with your passcode",
        p,
        symbol_label(artwork.icon("saga"), p),
    )
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(S)
    row.addStretch(1)
    row.addWidget(
        edit_button(
            "Change Passcode",
            p,
            partial(actions.change_passcode, saga),
            "edit",
        )
    )
    row.addWidget(
        edit_button("Leave Saga", p, partial(actions.leave_saga, saga), "delete")
    )
    card.column.addLayout(row)
    card.clicked = partial(actions.rejoin, saga)
    return card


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
        played.append(
            _record_card(card, character.name, character.concept, "character", p)
        )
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
