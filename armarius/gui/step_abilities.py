"""The Abilities table on a Creation Worksheet step: each Ability's xp from the
steps so far, this step's in a box, the score as it was and as it would be, and
its Specialty. The scores and points left move as you type; leaving a box saves
that one row, Esc restores what was saved, and Add an Ability… holds a 0-xp row
until xp is typed.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..port import (
    Act,
    Budget,
    StepView,
    XpRow,
    XpRows,
    XpTableView,
)
from .acts import wire_row_actions
from .arts_grid import arts_grid
from .picks import Picks
from .places import at
from .plain_text import set_plain_tooltip
from .step_edits import StepEdits, TableActions
from .style.pieces import serif, text
from .style.tokens import LABEL, S
from .themes import Palette
from .widgets.ledgers import mark_key, rows_model, rows_view

#: The narrowest an xp box's column is, so three figures and the arrows fit.
BOX_WIDTH = 80
#: The table's own label, under the step's meters.
LABEL_WORDS = "Abilities: experience so far"


def under_table(
    view: QTableView, adds: Sequence[tuple[str, Callable[[], object]]], step: str
) -> QWidget:
    """A table with the buttons that add to it under it, plain as a dialog's."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(S)
    column.addWidget(view)
    adding = QHBoxLayout()
    for words, on_click in adds:
        button = at(QPushButton(words), step, words)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(partial(_run, on_click))
        adding.addWidget(button)
    adding.addStretch(1)
    column.addLayout(adding)
    return box


def _run(on_click: Callable[[], object], _checked: bool = False) -> None:
    on_click()


class AbilitiesTable(StepEdits):
    """The step's Abilities as a table to type in, and its Arts as another,
    if its points buy them, for the page to place."""

    def __init__(
        self,
        step: StepView,
        table: XpTableView,
        initial: XpRows,
        p: Palette,
        actions: TableActions,
        picks: Picks,
        moved: Callable[[Budget], None],
        ask: Callable[[Act], object],
    ) -> None:
        super().__init__(step, table.stage_id, initial, actions, moved)
        self.table, self.p, self.ask = table, p, ask
        self._choose = picks.chooser(step.key)
        self.arts = arts_grid(self, initial.arts, p, picks) if initial.arts else None
        add_act = ("Add an Ability…", self._add)
        self.view = self._rows(initial.rows, self._choose)
        picks.listed(step.key, partial(mark_key, self.view))
        wire_row_actions(
            self.view,
            {row.key: row.acts for row in initial.rows},
            [add_act],
            ask,
            self._choose,
            spinboxes={row.key: self.boxes[row.key] for row in initial.rows},
        )
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        # Beside an Arts grid it has a heading of its own.
        if self.arts is None:
            column.addWidget(text(LABEL_WORDS, p["label"], serif(LABEL, caps=True)))
        column.addWidget(under_table(self.view, [add_act], step.key))
        self._apply(initial)

    def _rows(
        self, rows: tuple[XpRow, ...], choose: Callable[[str], None]
    ) -> QTableView:
        """The rows, from what is saved and what is being typed."""
        steps = self._columns
        columns = [
            "Ability",
            *(each.short for each in steps),
            "Total xp",
            "Score",
            "Specialty",
        ]
        box, specialty = len(steps), len(columns) - 1
        blank = [""] * (len(columns) - box)
        cells = [
            (row.key, (row.name, *(str(xp or "") for xp in row.earlier), *blank))
            for row in rows
        ]
        model = rows_model(columns, cells, numeric=range(1, specialty))
        for place, each in enumerate(steps, start=1):
            if each.short != each.title:
                set_plain_tooltip(model.horizontalHeaderItem(place), each.title)
        view = rows_view(model, self.p, choose, stretch=specialty)
        view.setAccessibleName(LABEL_WORDS if self.arts is None else "Abilities")

        def come_to(key: str) -> None:
            mark_key(view, key)
            choose(key)

        for place, row in enumerate(rows):
            total, score = (model.item(place, box + each) for each in (1, 2))
            self.stands_in(row.key, come_to, score, total)
            spin = self.xp_box(row)
            view.setIndexWidget(model.index(place, box), spin)
            line = self.specialty_line(row)
            view.setIndexWidget(model.index(place, specialty), line)
        view.setColumnWidth(box, max(view.columnWidth(box), BOX_WIDTH))
        return at(view, self.step.key)

    def _add(self) -> None:
        if not self.flush_all():
            return
        hooks, stage_id = self.hooks, self.table.stage_id
        hooks.add(
            stage_id,
            self.editing,
            lambda picked: hooks.on_added(stage_id, picked) if picked else None,
        )
