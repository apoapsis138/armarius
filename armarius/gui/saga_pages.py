"""The Saga list: every saga in the save folder and every joined one, with ways
to start, open or join another; and the page of a joined one."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QScrollArea

from .. import artwork
from ..calendarium import season_of
from ..records import Character, Covenant, SagaInfo
from ..saga_list import ListedSaga, listed_sagas
from ..settings import JoinedSaga
from .cards import PageHeader, card_facts, edit_button, record_card, symbol_label
from .style.pieces import Card, card_grid, chapter_title, scrolling_page, serif, text
from .style.tokens import VALUE, S
from .themes import Palette
from .widgets import button_row

if TYPE_CHECKING:
    from .window import MainWindow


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
    new_saga: Callable[[], None],
    choose_file: Callable[[], None],
    delete_saga: Callable[[ListedSaga], None],
    hosted: Sequence[JoinedSaga] = (),
    hosted_actions: HostedShelfActions | None = None,
) -> QScrollArea:
    """The Saga list: a card for each saga in `folder`, Hosted elsewhere
    cards for joined sagas, and buttons to start one, open a file or join a hosted saga."""
    header = PageHeader(
        "Sagas", f"Choose a saga to open · the saves are in {folder}", p, "saga"
    )
    row_buttons = [
        edit_button("New Saga", p, new_saga, "add"),
        edit_button("Open a Saga File", p, choose_file, "saga"),
    ]
    if hosted_actions is not None:
        row_buttons.append(
            edit_button("Join a Saga", p, hosted_actions.join_saga, "join")
        )
    buttons = button_row(*row_buttons)
    cards: list[Card] = [_saga_card(saga, p, open_saga, delete_saga) for saga in sagas]
    if hosted_actions is not None:
        cards += [_hosted_card(item, p, hosted_actions) for item in hosted]
    if cards:
        found = card_grid(cards)
    else:
        found = text(
            "No sagas here yet. New Saga starts one; Open a Saga File opens one "
            "saved elsewhere; Join a Saga joins a hosted one.",
            p["dim"],
            serif(VALUE, italic=True),
        )
    return scrolling_page(p, header, buttons, found)


def _hosted_card(saga: JoinedSaga, p: Palette, actions: HostedShelfActions) -> Card:
    card = record_card(
        saga.display_name,
        "Hosted elsewhere · join with your passcode",
        p,
        symbol_label(artwork.icon("saga"), p),
        partial(actions.rejoin, saga),
    )
    changing = partial(actions.change_passcode, saga)
    leaving = partial(actions.leave_saga, saga)
    _card_buttons(
        card,
        edit_button("Change Passcode", p, changing, "edit"),
        edit_button("Leave Saga", p, leaving, "delete"),
    )
    return card


def confirm_delete(window: MainWindow, saga: ListedSaga) -> None:
    """Ask whether to delete `saga` from the list."""
    # start-up: load the asking only when the user clicks Delete.
    from .delete_saga import ask_delete_saga

    ask_delete_saga(window, saga)


def sagas_on_shelf(window: MainWindow, folder: Path) -> list[ListedSaga]:
    """The sagas in `folder`. Once the page is on show, the host is told of
    each one that a delete that was cut short has left in the list."""
    sagas = listed_sagas(folder)
    if put_back := [saga.name for saga in sagas if saga.put_back]:
        QTimer.singleShot(0, window, partial(_tell_put_back, window, put_back))
    return sagas


def _tell_put_back(window: MainWindow, names: Sequence[str]) -> None:
    for name in names:
        window.tell(
            "Saga Not Deleted",
            f"Deleting {name} didn't finish, so it's still in your list. "
            "Delete it again if you still want it gone.",
        )


def _card_buttons(card: Card, *buttons: QPushButton) -> None:
    """Put `buttons` along the foot of a card, at its right."""
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(S)
    row.addStretch(1)
    for button in buttons:
        row.addWidget(button)
    card.column.addLayout(row)


def _saga_card(
    saga: ListedSaga,
    p: Palette,
    open_saga: Callable[[Path], None],
    delete_saga: Callable[[ListedSaga], None],
) -> Card:
    symbol = symbol_label(artwork.icon("saga"), p)
    opens = partial(open_saga, saga.path)
    card = record_card(saga.name, saga.byline, p, symbol, opens)
    if saga.counts is not None:
        covenants, characters = saga.counts
        facts = [("Covenants", str(covenants)), ("Characters", str(characters))]
        card_facts(card, facts, p)
    _card_buttons(card, edit_button("Delete", p, partial(delete_saga, saga), "delete"))
    return card


def joined_page(
    info: SagaInfo,
    covenants: Sequence[Covenant],
    characters: Sequence[Character],
    p: Palette,
) -> QScrollArea:
    """A joined saga's covenants and characters, by name. Nothing opens from
    it, since a seat can't read a sheet yet."""

    def cards(
        records: Sequence[Covenant | Character], concept: artwork.Concept
    ) -> list[Card]:
        return [
            record_card(
                each.name,
                each.concept if isinstance(each, Character) else "",
                p,
                symbol_label(artwork.icon(concept), p),
            )
            for each in sorted(records, key=lambda each: each.name)
        ]

    held, played = cards(covenants, "covenant"), cards(characters, "character")
    return scrolling_page(
        p,
        PageHeader(info.name, str(season_of(info.date)), p, "saga"),
        chapter_title(f"Covenants ({len(held)})", p),
        card_grid(held),
        chapter_title(f"Characters ({len(played)})", p),
        card_grid(played),
    )
