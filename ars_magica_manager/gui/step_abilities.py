"""The Abilities table on a desktop worksheet xp step (step_abilities):
each Ability's xp from the stages so far, this step's xp in a box, the
score as it was and as it would be, and its Specialty. The step's meters
and the points line under the table move as you type; Save keeps every
row at once (one command, run through the window), Undo changes drops
what was typed, and Add an Ability… adds a row.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Protocol

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .. import seat
from .. import step_abilities as sa
from .. import worksheet as ws
from .. import worksheet_feedback as feedback
from ..commands import Command
from ..markup import escape
from ..models import Character, Saga
from ..tables import Table
from .character_sheet import TextBlock
from .editing import Run, hint_line
from .markup_html import to_html
from .style.tokens import XS, S
from .themes import Palette
from .widgets import table_view

#: The most pool xp one box takes.
MOST_XP = 999
#: The narrowest an xp box's column is, so three figures and the arrows fit.
BOX_WIDTH = 80

HINT = (
    "Type this step's xp beside each Ability; the scores and points left "
    "change as you go. Earlier steps' xp is changed on their own steps. "
    "Save keeps them all at once."
)

#: Runs a step that saves nothing and gives what it picked (None: nothing).
Pick = Callable[[Command], object]


def _button(words: str, on_click: Callable[[], None]) -> QPushButton:
    """A plain button, as a dialog's are."""
    button = QPushButton(words)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda _checked=False: on_click())
    return button


class ShowsMeter(Protocol):
    """A step's meter bar (gui.worksheet.MeterBar), moved as you type."""

    def show_meter(self, meter: feedback.Meter) -> None: ...


class AbilitiesTable(QWidget):
    """The step's Abilities as a table to type in. `meters` are the step's
    bars, in feedback.meters' order; `inspect` shows a clicked row (its
    name and details)."""

    def __init__(
        self,
        saga: Saga,
        character: Character,
        step: str,
        p: Palette,
        *,
        run: Run,
        pick: Pick,
        inspect: Callable[[str, str], None],
        meters: Sequence[ShowsMeter] = (),
    ) -> None:
        super().__init__()
        self.saga, self.character, self.step, self.p = saga, character, step, p
        self.run, self.pick, self.inspect = run, pick, inspect
        self.meters = list(meters)
        #: Typed but not saved: rows added, xp and Specialties by Ability.
        self.added: list[str] = []
        self.typed: dict[str, int] = {}
        self.specialties: dict[str, str] = {}
        self._boxes: dict[str, QSpinBox] = {}
        self._specialty_boxes: dict[str, QLineEdit] = {}
        self._rows: list[str] = []
        self._saved: dict[str, int] = {}
        self._saved_specialty: dict[str, str] = {}
        self._box_column = self._score_column = self._total_column = 0
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        column.addWidget(hint_line(HINT, p))
        self._holder = QVBoxLayout()
        self._holder.setContentsMargins(0, 0, 0, 0)
        column.addLayout(self._holder)
        self.view = QTableView()
        self._holder.addWidget(self.view)
        add_row = QHBoxLayout()
        add_row.addWidget(_button("Add an Ability…", self._add))
        add_row.addStretch(1)
        column.addLayout(add_row)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, XS, 0, 0)
        self.points = TextBlock("", p)
        foot.addWidget(self.points, 1)
        foot.addWidget(_button("Undo changes", self.undo))
        foot.addWidget(_button("Save", self.save))
        column.addLayout(foot)
        if seat.read_only():
            for button in self.findChildren(QPushButton):
                button.hide()
        self._build()

    # What a test reads and types in.

    def columns(self) -> list[str]:
        model = self.view.model()
        return [
            str(model.headerData(c, Qt.Orientation.Horizontal))
            for c in range(model.columnCount())
        ]

    def box(self, name: str) -> QSpinBox:
        return self._boxes[name]

    def specialty_box(self, name: str) -> QLineEdit:
        return self._specialty_boxes[name]

    def score_text(self, name: str) -> str:
        model = self.view.model()
        return str(model.index(self._rows.index(name), self._score_column).data())

    # Building, and moving as you type.

    def _build(self) -> None:
        """The table from the saved character, `added` and what was typed."""
        table = sa.ability_table(self.character, self.step, self.added)
        self._saved = {row.name: row.xp for row in table.rows}
        self._saved_specialty = {row.name: row.specialty for row in table.rows}
        self._rows = [row.name for row in table.rows]
        self._box_column = 1 + len(table.stages)
        self._total_column = self._box_column + 1
        self._score_column = self._box_column + 2
        specialty_column = self._box_column + 3
        columns = [
            "Ability",
            *map(sa.column_title, table.stages),
            ws.ENTRY_STEPS[self.step],
            "Total xp",
            "Score",
            "Specialty",
        ]
        cells = [
            [
                escape(row.name),
                *(str(row.earlier.get(s) or "") for s in table.stages),
                "",
                "",
                "",
                "",
            ]
            for row in table.rows
        ]
        view = table_view(
            Table(columns, cells, markup=True, stretch=specialty_column),
            self.p,
            self._chosen,
        )
        self._holder.replaceWidget(self.view, view)
        self.view.deleteLater()
        self.view = view
        self._boxes.clear()
        self._specialty_boxes.clear()
        model = view.model()
        for r, row in enumerate(table.rows):
            spin = QSpinBox()
            spin.setRange(0, MOST_XP)
            spin.setValue(self.typed.get(row.name, row.xp))
            spin.setAccessibleName(f"{row.name}: {ws.ENTRY_STEPS[self.step]} xp")
            spin.valueChanged.connect(
                lambda value, name=row.name: self._typed(name, value)
            )
            view.setIndexWidget(model.index(r, self._box_column), spin)
            self._boxes[row.name] = spin
            line = QLineEdit(self.specialties.get(row.name, row.specialty))
            line.setPlaceholderText("(none)")
            line.setAccessibleName(f"{row.name}: Specialty")
            line.textChanged.connect(
                lambda words, name=row.name: self._specialty(name, words)
            )
            view.setIndexWidget(model.index(r, specialty_column), line)
            self._specialty_boxes[row.name] = line
        view.setColumnWidth(
            self._box_column, max(view.columnWidth(self._box_column), BOX_WIDTH)
        )
        self._moved()

    def _typed(self, name: str, value: int) -> None:
        self.typed[name] = value
        self._moved()

    def _specialty(self, name: str, words: str) -> None:
        self.specialties[name] = words.strip()

    def _changes(self) -> tuple[dict[str, int], dict[str, str]]:
        """What was typed that differs from what is saved."""
        typed = {n: v for n, v in self.typed.items() if v != self._saved.get(n, 0)}
        specialties = {
            n: s
            for n, s in self.specialties.items()
            if s and s != self._saved_specialty.get(n, "")
        }
        return typed, specialties

    def _moved(self) -> None:
        """The totals, scores, meters and points line as they would be."""
        typed, specialties = self._changes()
        after = sa.preview(self.character, self.step, typed, specialties)
        model = self.view.model()
        assert isinstance(model, QStandardItemModel)
        for r, name in enumerate(self._rows):
            was, _ = ws.target_score(self.character, name)
            now, _ = ws.target_score(after, name)
            total = model.item(r, self._total_column)
            total.setText(str(now.total))
            score = model.item(r, self._score_column)
            changed = now.score != was.score
            score.setText(f"{was.score} → {now.score}" if changed else str(was.score))
            font = score.font()
            font.setBold(changed)
            score.setFont(font)
        meters = feedback.meters(self.saga, after, self.step)
        for bar, meter in zip(self.meters, meters, strict=False):
            bar.show_meter(meter)
        self.points.setText(to_html(sa.points_line(meters), self.p))

    def _chosen(self, index: int) -> None:
        name = self._rows[index]
        self.inspect(name, ws.xp_details(self.saga, self.character, name))

    # The buttons.

    def save(self) -> None:
        """Save: the rows typed, as one command."""
        typed, specialties = self._changes()
        self.run(sa.save_command(self.character, self.step, typed, specialties))

    def undo(self) -> None:
        """Undo changes: back to what is saved."""
        self.typed.clear()
        self.specialties.clear()
        self.added.clear()
        self._build()

    def _add(self) -> None:
        name = self.pick(sa.add_ability(self.character, self.step))
        if isinstance(name, str) and name and name not in self._rows:
            self.added.append(name)
            self._build()
