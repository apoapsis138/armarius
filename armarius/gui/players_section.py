"""The Players section of the saga page (in Saga Management, or in the
Chronicle chapter with the Virtual Tabletop on): everyone who may sign
in, their role, whom they play and whether they can join from a Remote
seat, with Add, Edit and Delete (the core's SectionOps), Issue Invite on
the chosen row (it opens Host for Players to show the Invite) and, while
the Virtual Tabletop is on, Handouts: that Player's Handouts
(forms/player_handouts.py).
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QWidget

from .. import players as pl
from .. import section_verbs
from ..forms import player_handouts
from ..models import Saga
from ..sections import PLAYERS_SECTION
from ..sheets import saga_content as scs
from .cards import edit_button
from .editing import (
    Chooser,
    RowVerb,
    Run,
    choose_rows,
    empty_line,
    section,
    verb_buttons,
)
from .themes import Palette
from .widgets.tables import cells_table

Inspect = Callable[[str, str, str], None]


def players_section(
    saga: Saga,
    p: Palette,
    run: Run,
    inspect: Inspect,
    invite: Callable[[str], None],
) -> QWidget:
    """The Players list and its buttons; choosing a row shows them in the
    inspector. `invite` issues an Invite to the player of that id."""
    chooser = Chooser()
    table = scs.players_table(saga, seats=True)
    rows = cells_table(
        table.columns,
        table.rows,
        p,
        lambda row: inspect(
            saga.players[row].name,
            pl.ROLE_LABELS.get(saga.players[row].role, ""),
            pl.detail_text(saga, saga.players[row]),
        ),
    )
    choose_rows(rows, chooser)

    def issue() -> None:
        row = chooser.row(len(saga.players))
        if row is not None:
            invite(saga.players[row].id)

    # A chosen Player's Handouts: greyed until a row is chosen, and not
    # offered at all where the core says not.
    handouts: RowVerb = (
        "Handouts",
        "open",
        lambda row: player_handouts.of_player(saga, row),
        lambda _row: player_handouts.offered_in_players(),
    )
    ops = section_verbs.ops_of(saga, saga)[PLAYERS_SECTION]
    buttons = verb_buttons(ops, chooser, run, p, more=[handouts])
    if buttons and saga.players:  # not on a copy that may not change them
        buttons.append(edit_button("Issue Invite", p, issue, "players"))
    return section(
        f"Players ({len(saga.players)})",
        p,
        rows if saga.players else empty_line(ops, p),
        buttons=buttons,
    )
