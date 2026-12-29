"""The saga page's Saga Management chapter: Host for Players, and the Players
who may sign in, with what may be done with the one chosen."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QWidget

from ..host_desk import DeskRefusal
from ..port import Entry
from ..port.players import NO_PLAYERS, PLAYER_COLUMNS, player_entries
from .acts import act_button, waiting_button
from .cards import edit_button
from .picks import Pick, Picks
from .places import at
from .sections import dim_line, section
from .style.pieces import chapter_title, scrolling_page, serif, text
from .style.tokens import VALUE, L, M
from .themes import Palette
from .widgets.ledgers import mark_key, rows_model, rows_view

if TYPE_CHECKING:
    from .hosting_session import HostSession
    from .saga_page import SagaPage

#: The Players' section of the page's picks, and the column that takes the
#: spare room.
PLAYERS = "players"
_PLAYS_COLUMN = PLAYER_COLUMNS.index("Plays")
_SEAT_COLUMN = PLAYER_COLUMNS.index("Remote seat")

NOT_HOSTED = (
    "Let the players join the saga with Armarius on their own computers, over the "
    "internet (Remote seats). Issue their invites and manage their seats there."
)


def management_page(
    session: HostSession, page: SagaPage, before: QWidget | None
) -> QWidget:
    """The chapter; the Player chosen `before` the page was drawn again stays
    chosen."""
    p, picks, desk = page.p, page.picks, session.desk
    button = edit_button("Host for Players", p, session.open, "players")
    button.setObjectName("hosting")
    about = NOT_HOSTED
    if desk.hosting:
        about = (
            f"Hosted now for Remote seats, through your tunnel at {desk.plan.address}. "
            "Stopping ends every player's connection."
        )
    reader = session.saga.reader
    try:
        with reader.snapshot():
            entries = player_entries(reader, desk.seats())
    except DeskRefusal as refused:
        listed: QWidget = dim_line(str(refused), p)
    else:
        picks.add({Pick(PLAYERS, each.key): each for each in entries})
        listed = _players(session, entries, p, picks)
        earlier = getattr(before, "picks", None)
        chosen = earlier.chosen if isinstance(earlier, Picks) else None
        if chosen is not None and chosen.section == PLAYERS:
            picks.choose(*chosen, quietly=True)
    return scrolling_page(
        p,
        chapter_title("Saga Management", p),
        _action_rows([(at(button, "Saga Management", "hosting"), about)], p),
        listed,
    )


def _action_rows(rows: Sequence[tuple[QWidget, str]], p: Palette) -> QWidget:
    """Each button beside a line on what it does."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(L)
    grid.setVerticalSpacing(M)
    grid.setColumnStretch(1, 1)
    for row, (button, detail) in enumerate(rows):
        grid.addWidget(button, row, 0, Qt.AlignmentFlag.AlignTop)
        said = text(detail, p["label"], serif(VALUE, italic=True), wrap=True)
        grid.addWidget(said, row, 1)
    return box


def _players(
    session: HostSession, entries: tuple[Entry, ...], p: Palette, picks: Picks
) -> QWidget:
    title = f"Players ({len(entries)})"
    add = act_button("Add", p, session.add_player, PLAYERS)
    if not entries:
        return section(title, p, dim_line(NO_PLAYERS, p), buttons=[add])
    rows = [(each.key, each.cells) for each in entries]
    model = rows_model(PLAYER_COLUMNS, rows, ())
    for row in range(model.rowCount()):
        model.item(row, _SEAT_COLUMN).setFont(serif(VALUE, symbols=True))
    view = rows_view(model, p, picks.chooser(PLAYERS), _PLAYS_COLUMN)
    view.setAccessibleName("Players")
    at(view, PLAYERS, "table")
    picks.listed(PLAYERS, partial(mark_key, view))
    named = {each.key: each.cells[0] for each in entries}

    def waits(label: str, does: Callable[[str], None]) -> QWidget:
        keys = {key: key for key in named}
        return waiting_button(label, keys, named, p, picks, does, PLAYERS)

    buttons = [
        add,
        waits("Edit", session.edit_player),
        waits("Delete", session.delete_player),
        waits("Issue Invite", session.invite),
    ]
    return section(title, p, view, buttons=buttons)
