"""The Abilities table on a desktop worksheet xp step (step_abilities):
each Ability's xp from the stages so far, this step's xp in a box, the
score as it was and as it would be, and its Specialty. The step's meters
and the points line under the table move as you type; Save keeps every
row at once (one command, run through the window), Undo changes drops
what was typed, and Add an Ability… adds a row.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .. import catalog, seat, spells
from .. import step_abilities as sa
from .. import worksheet as ws
from .. import worksheet_feedback as feedback
from ..commands import Command, Refuse
from ..forms import worksheet as wf
from ..markup import PROBLEM_GLYPH, TODO_GLYPH, escape
from ..models import Character, Saga, Spell
from ..rules import creation_access as access
from ..rules import creation_magus as magus
from ..tables import Table
from .character_sheet import TextBlock
from .editing import Run, hint_line
from .markup_html import to_html
from .style.pieces import serif, text
from .style.tokens import LABEL, XS, S
from .themes import Palette
from .widgets.rows import RuledRows
from .widgets.tables import table_view

#: The most pool xp one box takes.
MOST_XP = 999
#: The narrowest an xp box's column is, so three figures and the arrows fit.
BOX_WIDTH = 80
#: An Art's box: three groups share the row, so it is as narrow as three
#: figures and the arrows allow in the grid's own font.
ART_BOX_WIDTH = 64

HINT = (
    "Type this step's xp beside each Ability; the scores and points left "
    "change as you go. Earlier steps' xp is changed on their own steps."
)
#: The hint on a step with an Arts grid (Apprenticeship).
ARTS_HINT = (
    "Type this step's xp beside each Art and Ability; the scores and points "
    "left change as you go. Earlier steps' xp is changed on their own steps."
)
#: The hint on a step whose grid shows each Art's xp before it.
BEFORE_HINT = (
    "Type the xp these years gave under Add; Before is what the Art already "
    "had, changed on its own step."
)
SAVE_HINT = " Save keeps them all at once."
#: The table's own label, under the step's meters.
LABEL_WORDS = "Abilities: experience so far"
#: The Arts grid's label, above the Abilities.
ARTS_WORDS = "Arts"

#: Between a changing Score's old and new figures ("11 → 14").
CHANGE_ARROW = " → "


class NewScoreWhenNarrow(QStyledItemDelegate):
    """An Art's Score cell: a change ("11 → 14") too wide for its column
    is drawn as its new Score alone ("14"), still bold as a change."""

    def initStyleOption(
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> None:
        super().initStyleOption(option, index)
        words = option.text
        if CHANGE_ARROW not in words:
            return
        widget = option.widget
        style = widget.style() if widget is not None else QApplication.style()
        margin = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin) + 1
        if (
            option.fontMetrics.horizontalAdvance(words)
            > option.rect.width() - 2 * margin
        ):
            option.text = words.split(CHANGE_ARROW)[-1]


#: A stage column's heading, short so every stage fits beside the
#: Specialty; the heading's tooltip names it in full. Years past Gauntlet
#: is only ever this step's own box column, headed "Gauntlet".
SHORT_STAGES = {
    "childhood": "Child.",
    "later_life": "Later",
    "apprenticeship": "Appr.",
    "gauntlet": "Gauntlet",
}

#: Runs a step that saves nothing and gives what it picked (None: nothing).
Pick = Callable[[Command], object]


@dataclass
class Draft:
    """What was typed on a step's table and not yet saved: rows added, xp
    and Specialties by Ability. The window keeps them by saga, character
    and step (Drafts), so a page drawn again (another button's change, a
    step left and come back to) keeps them until Save or Undo changes."""

    spells: sa.SpellChanges = field(default_factory=sa.SpellChanges)
    added: list[str] = field(default_factory=list[str])
    typed: dict[str, int] = field(default_factory=dict[str, int])
    specialties: dict[str, str] = field(default_factory=dict[str, str])


#: The drafts a window keeps, by (saga id, character id, step).
Drafts = dict[tuple[str, str, str], Draft]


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
    bars, in feedback.meters' order; `budget` is given the character as
    the typing would leave it, to show the step's budget lines so;
    `inspect` shows a clicked row (its name and details)."""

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
        spell_bar: QWidget | None = None,
        budget: Callable[[Character], None] = lambda _after: None,
        drafts: Drafts | None = None,
    ) -> None:
        super().__init__()
        self.saga, self.character, self.step, self.p = saga, character, step, p
        self.run, self.pick, self.inspect = run, pick, inspect
        self.meters = list(meters)
        self.spell_bar = spell_bar
        self.spell_budget: TextBlock | None = None
        self.budget = budget
        self.read_only = seat.read_only()
        #: Typed but not saved (Draft), shared with this step's next table.
        self._drafts = drafts if drafts is not None else {}
        self._key = (saga.id, character.id, step)
        draft = self._drafts.setdefault(self._key, Draft())
        self.spells = draft.spells
        self.added, self.typed, self.specialties = (
            draft.added,
            draft.typed,
            draft.specialties,
        )
        self._boxes: dict[str, QSpinBox] = {}
        self._specialty_boxes: dict[str, QLineEdit] = {}
        self._rows: list[str] = []
        self._saved: dict[str, int] = {}
        self._saved_specialty: dict[str, str] = {}
        self._box_column = self._score_column = self._total_column = 0
        #: The Arts grid (None: the step has no Arts), its boxes, and each
        #: Art's place in it (row, its group's first column).
        self.grid: QTableView | None = None
        self._art_boxes: dict[str, QSpinBox] = {}
        self._art_places: dict[str, tuple[int, int]] = {}
        self._art_width = 0
        self._lay_out(sa.art_grid(character, step))
        self._build()

    def _lay_out(self, arts: sa.ArtGrid | None) -> None:
        """The hint, the Arts grid's place (with `arts`), the Abilities
        table's, Add an Ability…, and the foot: points, Undo and Save."""
        p = self.p
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        hint = HINT if arts is None else BEFORE_HINT if arts.before else ARTS_HINT
        self.hint = hint_line(hint if self.read_only else hint + SAVE_HINT, p)
        column.addWidget(self.hint)
        self._grid_holder = QVBoxLayout()
        self._grid_holder.setContentsMargins(0, 0, 0, 0)
        if arts is not None:
            column.addWidget(text(ARTS_WORDS, p["label"], serif(LABEL, caps=True)))
            column.addLayout(self._grid_holder)
        column.addWidget(text(LABEL_WORDS, p["label"], serif(LABEL, caps=True)))
        self._holder = QVBoxLayout()
        self._holder.setContentsMargins(0, 0, 0, 0)
        column.addLayout(self._holder)
        self.view = QTableView()
        self._holder.addWidget(self.view)
        add_row = QHBoxLayout()
        add_row.addWidget(_button("Add an Ability…", self._add))
        add_row.addStretch(1)
        column.addLayout(add_row)
        self._spell_structure: tuple[tuple[str, str], ...] | None = None
        self.spell_view: QTableView | None = None
        if self.character.type == "magus" and self.step in sa.SPELL_STEPS:
            if self.spell_bar is not None:
                column.addWidget(self.spell_bar)
                self.spell_budget = TextBlock("", p)
                column.addWidget(self.spell_budget)
            column.addWidget(text("Spells", p["label"], serif(LABEL, caps=True)))
            self.spell_view = QTableView()
            self._spell_holder = QVBoxLayout()
            self._spell_holder.addWidget(self.spell_view)
            column.addLayout(self._spell_holder)
            add_spell = _button("Add a spell…", self._add_spell)
            column.addWidget(add_spell, alignment=Qt.AlignmentFlag.AlignLeft)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, XS, 0, 0)
        self.points = TextBlock("", p)
        foot.addWidget(self.points, 1)
        if self.spell_view is not None:
            self.points.hide()
            foot.addStretch(1)
        foot.addWidget(_button("Undo changes", self.undo))
        foot.addWidget(_button("Save", self.save))
        column.addLayout(foot)
        if self.read_only:
            for button in self.findChildren(QPushButton):
                button.hide()

    # What a test reads and types in.

    def columns(self) -> list[str]:
        return self._headings(Qt.ItemDataRole.DisplayRole)

    def column_tips(self) -> list[str]:
        return self._headings(Qt.ItemDataRole.ToolTipRole)

    def _headings(self, role: Qt.ItemDataRole) -> list[str]:
        model = self.view.model()
        return [
            str(model.headerData(c, Qt.Orientation.Horizontal, role) or "")
            for c in range(model.columnCount())
        ]

    def box(self, name: str) -> QSpinBox:
        return self._boxes[name]

    def specialty_box(self, name: str) -> QLineEdit:
        return self._specialty_boxes[name]

    def score_text(self, name: str) -> str:
        model = self.view.model()
        return str(model.index(self._rows.index(name), self._score_column).data())

    def grid_columns(self) -> list[str]:
        assert self.grid is not None
        model = self.grid.model()
        return [
            str(model.headerData(c, Qt.Orientation.Horizontal))
            for c in range(model.columnCount())
        ]

    def art_box(self, name: str) -> QSpinBox:
        return self._art_boxes[name]

    def _art_cell(self, name: str, offset: int) -> str:
        assert self.grid is not None
        row, first = self._art_places[name]
        return str(self.grid.model().index(row, first + offset).data() or "")

    def art_score_text(self, name: str) -> str:
        return self._art_cell(name, self._art_width - 1)

    def art_score_shown(self, name: str) -> tuple[str, bool]:
        """`name`'s Score as its cell draws it at its column's width, and
        whether it is bold."""
        option = self._art_score_option(name)
        return option.text, option.font.bold()

    def _art_score_option(self, name: str) -> QStyleOptionViewItem:
        assert self.grid is not None
        row, first = self._art_places[name]
        index = self.grid.model().index(row, first + self._art_width - 1)
        option = QStyleOptionViewItem()
        option.initFrom(self.grid)
        option.rect = self.grid.visualRect(index)
        ruled = self.grid.itemDelegateForIndex(index)
        assert isinstance(ruled, RuledRows)
        assert isinstance(ruled.inner, QStyledItemDelegate)
        ruled.inner.initStyleOption(option, index)
        return option

    def art_before_text(self, name: str) -> str:
        return self._art_cell(name, 1)

    # Building, and moving as you type.

    def _build_grid(self) -> dict[str, int]:
        """The Arts grid from the saved character and what was typed, in
        three groups side by side: an Art, on Years past Gauntlet what it
        had Before, its box, its Score. Gives each Art's saved xp."""
        arts = sa.art_grid(self.character, self.step)
        self._art_boxes.clear()
        self._art_places.clear()
        if arts is None:
            return {}

        def group_cells(name: str, before: str, box: str, score: str) -> list[str]:
            # Before only where the step shows it.
            return [name, before, box, score] if arts.before else [name, box, score]

        box_title = "Add" if arts.before else "Xp"
        columns = [
            words
            for group in arts.groups
            for words in group_cells(group.title, "Before", box_title, "Score")
        ]
        self._art_width = width = len(columns) // len(arts.groups)
        cells = [
            [
                cell
                for group in arts.groups
                for cell in group_cells(
                    escape(group.rows[r].name), str(group.rows[r].before or ""), "", ""
                )
            ]
            for r in range(len(arts.groups[0].rows))
        ]
        view = table_view(Table(columns, cells, markup=True), self.p, lambda _row: None)
        view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        header = view.horizontalHeader()
        model = view.model()
        ruled = view.itemDelegate()
        assert isinstance(ruled, RuledRows)
        for g, group in enumerate(arts.groups):
            first = g * width
            # Each Art's name and Before whole; the groups share the room
            # left after their Scores, so they stand apart.
            for fitted in range(first, first + width - 2):
                header.setSectionResizeMode(
                    fitted, QHeaderView.ResizeMode.ResizeToContents
                )
            header.setSectionResizeMode(
                first + width - 1, QHeaderView.ResizeMode.Stretch
            )
            for r, row in enumerate(group.rows):
                self._art_places[row.name] = (r, first)
                spin = self._spin(row.name, row.xp, row.buys)
                view.setIndexWidget(model.index(r, first + width - 2), spin)
                self._art_boxes[row.name] = spin
            view.setColumnWidth(first + width - 2, ART_BOX_WIDTH)
            # Its Score ruled as the rest, but shortened when narrow.
            view.setItemDelegateForColumn(
                first + width - 1,
                RuledRows(
                    NewScoreWhenNarrow(view),
                    self.p,
                    view,
                    margin=False,
                    spread=ruled.spread,
                ),
            )
        view.selectionModel().currentChanged.connect(
            lambda index, _previous, groups=arts.groups: (
                self._inspect_target(
                    groups[index.column() // width].rows[index.row()].name
                )
                if index.isValid()
                else None
            )
        )
        if self.grid is None:
            self._grid_holder.addWidget(view)
        else:
            self._grid_holder.replaceWidget(self.grid, view)
            self.grid.deleteLater()
        self.grid = view
        return {row.name: row.xp for row in arts.rows()}

    def _spin(self, name: str, saved: int, buys: bool) -> QSpinBox:
        """A box for this step's xp on `name`: what was typed, else what is
        saved; shut if the step can't buy it and spent nothing on it."""
        title = ws.ENTRY_STEPS[self.step]
        spin = QSpinBox()
        value = self.typed.get(name, saved)
        spin.setRange(0, max(MOST_XP, value))
        spin.setValue(value)
        spin.setAccessibleName(f"{name}: {title} xp")
        spin.setReadOnly(self.read_only)
        if not buys and not saved:
            # Nothing this step can buy, nothing to take back.
            spin.setEnabled(False)
            spin.setToolTip(f"{title} xp can't buy {name}.")
        spin.valueChanged.connect(lambda value, name=name: self._typed(name, value))
        return spin

    def _build(self) -> None:
        """The table from the saved character, `added` and what was typed."""
        saved_arts = self._build_grid()
        table = sa.ability_table(self.character, self.step, self.added)
        self._saved = {**saved_arts, **{row.name: row.xp for row in table.rows}}
        self._saved_specialty = {row.name: row.specialty for row in table.rows}
        self._rows = [row.name for row in table.rows]
        self._box_column = 1 + len(table.stages)
        self._total_column = self._box_column + 1
        self._score_column = self._box_column + 2
        specialty_column = self._box_column + 3
        # Each stage's whole name, the earlier ones then this step's box.
        stages = [sa.column_title(s) for s in table.stages]
        stages.append(ws.ENTRY_STEPS[self.step])
        columns = [
            "Ability",
            *(
                SHORT_STAGES.get(key, whole)
                for key, whole in zip([*table.stages, self.step], stages)
            ),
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
        for c, whole in enumerate(stages, start=1):
            if columns[c] != whole:
                model.setHeaderData(
                    c, Qt.Orientation.Horizontal, whole, Qt.ItemDataRole.ToolTipRole
                )
        for r, row in enumerate(table.rows):
            spin = self._spin(row.name, row.xp, row.buys)
            view.setIndexWidget(model.index(r, self._box_column), spin)
            self._boxes[row.name] = spin
            line = QLineEdit(self.specialties.get(row.name, row.specialty))
            line.setPlaceholderText("(none)")
            line.setReadOnly(self.read_only)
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
        if self.spell_view is not None:
            self._moved()

    def _changes(self) -> tuple[dict[str, int], dict[str, str]]:
        """What was typed that differs from what is saved."""
        typed = {n: v for n, v in self.typed.items() if v != self._saved.get(n, 0)}
        specialties = {
            n: s
            for n, s in self.specialties.items()
            if s != self._saved_specialty.get(n, "")
        }
        return typed, specialties

    def _moved(self) -> None:
        """The totals, scores, meters and points line as they would be."""
        typed, specialties = self._changes()
        after = sa.preview(self.character, self.step, typed, specialties)
        model = self.view.model()
        assert isinstance(model, QStandardItemModel)
        for r, name in enumerate(self._rows):
            now = self._score(model.item(r, self._score_column), name, after)
            model.item(r, self._total_column).setText(str(now))
        if self.grid is not None:
            grid = self.grid.model()
            assert isinstance(grid, QStandardItemModel)
            for name, (r, first) in self._art_places.items():
                self._score(grid.item(r, first + self._art_width - 1), name, after)
        if self.spell_view is not None:
            draft_saga = replace(
                self.saga,
                characters=[
                    after if c.id == after.id else c for c in self.saga.characters
                ],
            )
            self.spells.apply(draft_saga, after, self.step)
            self._spell_saga, self._spell_character = draft_saga, after
            self._show_spells()
        meters = feedback.meters(self.saga, after, self.step)
        for bar, meter in zip(self.meters, meters, strict=False):
            bar.show_meter(meter)
        if self.spell_view is None:
            self.points.setText(to_html(sa.points_line(meters), self.p))
        if self.spell_budget is not None:
            self.spell_budget.setText(
                to_html(ws.apprenticeship_spell_budget(self.saga, after), self.p)
            )
        self.budget(after)

    def _show_spells(self) -> None:
        saga, character = self._spell_saga, self._spell_character
        ledger = sa.SPELL_STEPS[self.step]
        entries = magus.spell_entries(character, ledger)
        saved = {
            x.target for x in magus.spell_entries(self.character, ledger)
        } - self.spells.removed
        gild = access.GILD_POOL in access.virtue_xp(character)
        headers = ["Spell", "Arts", "Level"]
        if gild:
            headers.append("Gild points")
        if not self.read_only:
            headers.append("Remove")
        bindings = tuple((entry.target, entry.note) for entry in entries)
        rows: list[list[str]] = []
        self._spell_details: list[tuple[str, Spell | None, str]] = []
        for entry in entries:
            spell = catalog.find_spell(saga, entry.target)
            name = spell.name if spell else entry.target
            status, detail = (
                magus.spell_assessment(saga, character, spell, entry.xp)
                if spell
                else ("warn", "Missing spell")
            )
            mark = {"warn": PROBLEM_GLYPH, "advice": TODO_GLYPH}.get(status, "")
            rows.append(
                [
                    escape(name),
                    spells.arts(spell) if spell else "",
                    f"{mark} {entry.xp}".strip(),
                    *([""] if gild else []),
                    *([""] if not self.read_only else []),
                ]
            )
            self._spell_details.append((name, spell, detail))
        if self._spell_structure == bindings and self.spell_view is not None:
            model = self.spell_view.model()
            assert isinstance(model, QStandardItemModel)
            for row, cells in enumerate(rows):
                model.item(row, 2).setText(cells[2])
            return
        self._spell_structure = bindings
        view = table_view(
            Table(headers, rows, markup=True), self.p, self._inspect_spell
        )
        assert self.spell_view is not None
        self._spell_holder.replaceWidget(self.spell_view, view)
        self.spell_view.setParent(None)
        self.spell_view.deleteLater()
        self.spell_view = view
        added_index = 0
        for row, entry in enumerate(entries):
            index = None if entry.target in saved else added_index
            if index is not None:
                added_index += 1
            if gild:
                tick = QCheckBox("Use gild")
                tick.setAccessibleName(
                    f"Use gild points for {self._spell_details[row][0]}"
                )
                tick.setChecked(entry.note == access.GILD_POOL)
                tick.setEnabled(not self.read_only)
                tick.toggled.connect(
                    lambda on, target=entry.target, i=index: self._fund_spell(
                        target, i, on
                    )
                )
                view.setIndexWidget(view.model().index(row, 3), tick)
                view.setColumnWidth(
                    3, max(view.columnWidth(3), tick.sizeHint().width())
                )
            if not self.read_only:
                remove = _button(
                    "×",
                    lambda target=entry.target, i=index: self._remove_spell(target, i),
                )
                remove.setAccessibleName(f"Remove {self._spell_details[row][0]}")
                view.setIndexWidget(view.model().index(row, len(headers) - 1), remove)

    def _inspect_spell(self, row: int) -> None:
        name, spell, detail = self._spell_details[row]
        description = (
            spells.detail_text(self._spell_saga, spell) + "\n" if spell else ""
        )
        self.inspect(name, description + escape(detail))

    def _fund_spell(self, target: str, index: int | None, gild: bool) -> None:
        if index is None:
            self.spells.funding[target] = gild
        else:
            spell_id, level, _ = self.spells.added[index]
            self.spells.added[index] = (spell_id, level, gild)
        self._moved()

    def _remove_spell(self, target: str, index: int | None) -> None:
        if index is None:
            self.spells.removed.add(target)
        else:
            self.spells.added.pop(index)
        self._moved()

    def _add_spell(self) -> None:
        chosen = self.pick(
            wf.learn_spell(
                self._spell_saga,
                self._spell_character,
                sa.SPELL_STEPS[self.step],
                draft=True,
            )
        )
        if isinstance(chosen, tuple):
            spell_id, level = chosen
            self.spells.added.append((spell_id, level, False))
            self._moved()

    def _score(self, cell: QStandardItem, name: str, after: Character) -> int:
        """Set `cell` to `name`'s Score, "was → now" in bold if the typing
        changes it; gives its total xp as it would be."""
        was, _ = ws.target_score(self.character, name)
        now, _ = ws.target_score(after, name)
        changed = now.score != was.score
        cell.setText(
            f"{was.score}{CHANGE_ARROW}{now.score}" if changed else str(was.score)
        )
        font = cell.font()
        font.setBold(changed)
        cell.setFont(font)
        return now.total

    def _chosen(self, index: int) -> None:
        self._inspect_target(self._rows[index])

    def _inspect_target(self, name: str) -> None:
        self.inspect(name, ws.xp_details(self.saga, self.character, name))

    # The buttons.

    def save(self) -> None:
        """Save: the rows typed, as one command (nothing typed: nothing
        to do). Once it is sent the draft is done with; refused, it stays."""
        typed, specialties = self._changes()
        if (
            not typed
            and not specialties
            and not (self.spells.added or self.spells.removed or self.spells.funding)
        ):
            return
        command = sa.save_command(
            self.character,
            self.step,
            typed,
            specialties,
            saga=self.saga,
            spells=self.spells if self.spell_view is not None else None,
        )
        if not isinstance(command, Refuse):
            self._drafts.pop(self._key, None)
        self.run(command)

    def undo(self) -> None:
        """Undo changes: back to what is saved."""
        self.spells.added.clear()
        self.spells.removed.clear()
        self.spells.funding.clear()
        self.typed.clear()
        self.specialties.clear()
        self.added.clear()
        self._build()

    def _add(self) -> None:
        name = self.pick(sa.add_ability(self.character, self.step))
        if isinstance(name, str) and name and name not in self._rows:
            self.added.append(name)
            self._build()
