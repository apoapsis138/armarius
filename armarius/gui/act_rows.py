"""A list whose rows each have a button of their own for what settles them."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QTableView, QWidget

from ..port import Act, SectionView
from .acts import act_button, wire_row_actions
from .places import at
from .style.tokens import M, S
from .themes import Palette
from .widgets.ledgers import rows_model, rows_view

#: How high a row with a button in it is, and the least its button is wide.
HIGH, _BUTTON = 40, 150
#: The least each column but the last is wide, so lists one over another line up.
_LEAST = 120


def in_cell(*buttons: QWidget) -> QWidget:
    """Those buttons side by side, in the middle of their row's height."""
    cell = QWidget()
    inside = QHBoxLayout(cell)
    inside.setContentsMargins(0, 0, 0, 0)
    inside.setSpacing(S)
    for each in buttons:
        inside.addWidget(each, 1, Qt.AlignmentFlag.AlignVCenter)
    return cell


def act_rows(
    listed: SectionView,
    p: Palette,
    ask: Callable[[Act], object],
    also: Sequence[tuple[str, Callable[[str], object]]] = (),
) -> QTableView:
    """Its entries as rows, each ending in a button for each of its acts.
    A row's menu has its acts and then `also`, each told the row's key."""
    chosen = ""

    def choose(key: str) -> None:
        nonlocal chosen
        chosen = key

    last = len(listed.columns)
    rows = [(each.key, (*each.cells, "")) for each in listed.entries]
    model = rows_model((*listed.columns, ""), rows, ())
    view = rows_view(model, p, choose, stretch=last - 1, high=HIGH)
    view.setAccessibleName(listed.title)
    for column in range(last - 1):
        view.setColumnWidth(column, max(_LEAST, view.columnWidth(column) + M))
    wide = _BUTTON
    for place, entry in enumerate(listed.entries):
        buttons = [
            act_button(act.label, p, partial(ask, act), listed.key, act.in_full)
            for act in entry.acts
        ]
        if buttons:
            cell = in_cell(*buttons)
            view.setIndexWidget(model.index(place, last), cell)
            wide = max(wide, cell.sizeHint().width())
    view.setColumnWidth(last, wide)
    view.verticalHeader().setMinimumSectionSize(HIGH)
    view.horizontalHeader().sectionResized.connect(
        view.resizeRowsToContents, Qt.ConnectionType.QueuedConnection
    )
    wire_row_actions(
        view,
        {each.key: each.acts for each in listed.entries},
        [(label, lambda does=does: does(chosen)) for label, does in also],
        ask,
        choose,
    )
    return at(view, listed.key)
