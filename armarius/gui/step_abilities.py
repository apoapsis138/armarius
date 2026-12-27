"""The Abilities table on a Creation Worksheet step: each Ability's xp from the
steps so far, this step's in a box, the score as it was and as it would be, and
its Specialty. The scores and points left move as you type; Save keeps every
row at once, Undo changes drops what was typed, and Add an Ability… adds a row.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..markup import escape
from ..port import (
    Act,
    Budget,
    Entry,
    Picked,
    StepView,
    Typed,
    XpRow,
    XpRows,
    XpTableView,
)
from .eval_seam import DEFAULT_TIMEOUT_MS, Coalescer
from .markup_html import to_html
from .picks import Pick, Picks
from .places import at
from .plain_text import set_plain_tooltip
from .sheet_parts import TextBlock
from .style.pieces import serif, text
from .style.tokens import LABEL, XS, S
from .themes import Palette
from .widgets.ledgers import mark_key, rows_model, rows_view

#: The most xp one box takes.
MOST_XP = 999
#: The narrowest an xp box's column is, so three figures and the arrows fit.
BOX_WIDTH = 80
#: The table's own label, under the step's meters.
LABEL_WORDS = "Abilities: experience so far"
#: Between a changing Score's old and new figures ("1 → 2").
CHANGE_ARROW = " → "


@dataclass(frozen=True, slots=True, kw_only=True)
class Drafts:
    """What was typed on one Worksheet's tables and not yet saved, which
    outlives the page, and what its tables ask of the window."""

    #: By the table's `stage_id`.
    typed: dict[str, Typed]
    #: Evaluates what was typed on `stage_id`, delivering updated rows via
    #: callback (synchronously at the desk, or asynchronously over the wire).
    evaluate: Callable[[str, Typed, Callable[[XpRows | None], None]], None]
    #: Asks which Ability to add to `stage_id`; delivers None if cancelled.
    add: Callable[[str, Typed, Callable[[Picked | None], None]], None]
    #: Saves what was typed on `stage_id` against `version`; whether applied.
    save: Callable[[str, int, Typed], bool]
    #: Draws the page again, for rows added or taken away.
    redraw: Callable[[], None]
    #: Evaluated rows for each step, read in the same snapshot as the view.
    initial: Mapping[str, XpRows] = field(default_factory=dict[str, XpRows])
    #: Debounce window in ms for keystroke-driven table evaluation; 0 at desk.
    delay_ms: int = 0
    #: Deadline in ms before an unanswered async evaluation expires.
    timeout_ms: int | None = DEFAULT_TIMEOUT_MS

    def of(self, stage_id: str) -> Typed:
        return self.typed.get(stage_id, Typed())


def xp_entries(step: str, rows: tuple[XpRow, ...]) -> dict[Pick, Entry]:
    """Each row of a step's table, as the Inspector shows it."""
    return {
        Pick(step, row.key): Entry(
            key=row.key, cells=(row.name,), details=row.details, acts=row.acts
        )
        for row in rows
    }


def points_line(budget: Budget) -> str:
    """The points spent and left, in markup: what is left in bold, one that is
    over marked, and each budget named where there is more than one."""
    said: list[str] = []
    for meter in budget.meters:
        named = f"{escape(meter.label)} " if len(budget.meters) > 1 else ""
        words = (
            f"{named}{meter.spent} of {meter.total} {meter.unit}, "
            f"[b]{meter.left_words}[/]"
        )
        said.append(f"[$text-error]✘ {words}[/]" if meter.over else words)
    return f"[b]Points:[/] {' · '.join(said)}"


def _button(words: str, on_click: Callable[[], None], step: str) -> QPushButton:
    """A plain button, as a dialog's are."""
    button = at(QPushButton(words), step, words)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda _checked=False: on_click())
    return button


class AbilitiesTable(QWidget):
    """The step's Abilities as a table to type in. `moved` is told how the
    step's points stand, now and as anything is typed. A row the step paid for
    ends in the button `remove` makes to take it off."""

    def __init__(
        self,
        step: StepView,
        table: XpTableView,
        initial: XpRows,
        p: Palette,
        drafts: Drafts,
        picks: Picks,
        moved: Callable[[Budget], None],
        remove: Callable[[Act], QPushButton],
    ) -> None:
        super().__init__()
        self.step, self.table, self.p = step, table, p
        self._version = initial.version
        self._columns = initial.columns
        self.drafts, self.moved, self.remove = drafts, moved, remove
        self._eval = Coalescer[Typed, XpRows | None](
            self,
            evaluate=partial(drafts.evaluate, table.stage_id),
            on_result=self._apply,
            delay_ms=drafts.delay_ms,
            timeout_ms=drafts.timeout_ms,
        )
        self.boxes: dict[str, QSpinBox] = {}
        self.specialties: dict[str, QLineEdit] = {}
        #: Each row's cells for its total and its score, by its key.
        self._sums: dict[str, tuple[QStandardItem, QStandardItem]] = {}
        self.view = self._rows(initial.rows, picks.chooser(step.key))
        picks.listed(step.key, partial(mark_key, self.view))
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(S)
        column.addWidget(text(LABEL_WORDS, p["label"], serif(LABEL, caps=True)))
        column.addWidget(self.view)
        adding = QHBoxLayout()
        adding.addWidget(_button("Add an Ability…", self._add, step.key))
        adding.addStretch(1)
        column.addLayout(adding)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, XS, 0, 0)
        self.points = TextBlock("", p)
        foot.addWidget(self.points, 1)
        foot.addWidget(_button("Undo changes", self.undo, step.key))
        foot.addWidget(_button("Save", self.save, step.key))
        column.addLayout(foot)
        self._apply(initial)

    @property
    def typed(self) -> Typed:
        return self.drafts.of(self.table.stage_id)

    def _type(self, typed: Typed) -> None:
        self.drafts.typed[self.table.stage_id] = typed
        self._eval.request(typed)

    def _rows(
        self, rows: tuple[XpRow, ...], choose: Callable[[str], None]
    ) -> QTableView:
        """The rows, from what is saved and what was typed."""
        steps = self._columns
        columns = [
            "Ability",
            *(each.short for each in steps),
            "Total xp",
            "Score",
            "Specialty",
        ]
        box, specialty = len(steps), len(columns) - 1
        removes = {
            place: act
            for place, row in enumerate(rows)
            for act in row.acts
            if act.intent == "take_off"
        }
        if removes:
            columns.append("")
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
        view.setAccessibleName(LABEL_WORDS)
        for place, row in enumerate(rows):
            self._sums[row.key] = (
                model.item(place, box + 1),
                model.item(place, box + 2),
            )
            spin = self.boxes[row.key] = self._box(row)
            view.setIndexWidget(model.index(place, box), spin)
            line = self.specialties[row.key] = self._specialty(row)
            view.setIndexWidget(model.index(place, specialty), line)
        for place, act in removes.items():
            view.setIndexWidget(model.index(place, specialty + 1), self.remove(act))
        view.setColumnWidth(box, max(view.columnWidth(box), BOX_WIDTH))
        return at(view, self.step.key)

    def _box(self, row: XpRow) -> QSpinBox:
        """A box for this step's xp on `row`, shut if the step can't buy it
        and spent nothing on it."""
        spin = at(QSpinBox(), self.step.key, row.key, "xp")
        spin.setRange(0, max(MOST_XP, row.xp))
        spin.setValue(row.xp)
        spin.setAccessibleName(f"{row.name}: {self.step.title} xp")
        if not row.is_open:
            spin.setEnabled(False)
            set_plain_tooltip(spin, f"{self.step.title} xp can't buy {row.name}.")

        def changed(xp: int) -> None:
            self._type(self.typed.with_xp(row.key, row.saved_xp, xp))

        spin.valueChanged.connect(changed)
        return spin

    def _specialty(self, row: XpRow) -> QLineEdit:
        line = at(QLineEdit(row.specialty), self.step.key, row.key, "specialty")
        line.setPlaceholderText("(none)")
        line.setAccessibleName(f"{row.name}: Specialty")
        line.setEnabled(row.is_known)

        def edited(words: str) -> None:
            self._type(self.typed.with_specialty(row.key, row.saved_specialty, words))

        line.textEdited.connect(edited)
        return line

    def _apply(self, shown: XpRows | None) -> None:
        """The totals, scores and points as they would be."""
        if shown is None or (shown.version, shown.columns) != (
            self._version,
            self._columns,
        ):
            return
        for row in shown.rows:
            if row.key not in self._sums:
                continue
            total, score = self._sums[row.key]
            total.setText(str(row.total))
            changed = row.score != row.was
            now = f"{CHANGE_ARROW}{row.score}" if changed else ""
            score.setText(f"{row.was}{now}")
            font = score.font()
            font.setBold(changed)
            score.setFont(font)
        self.points.setText(to_html(points_line(shown.budget), self.p))
        self.moved(shown.budget)

    def save(self) -> None:
        """Save every row typed, as one Command. Refused, it stays typed."""
        if self.drafts.save(self.table.stage_id, self._version, self.typed):
            self._eval.cancel()
            self.drafts.typed.pop(self.table.stage_id, None)

    def undo(self) -> None:
        """Back to what is saved."""
        if self.drafts.typed.pop(self.table.stage_id, None) is not None:
            self._eval.cancel()
            self.drafts.redraw()

    def _add(self) -> None:
        drafts, stage_id = self.drafts, self.table.stage_id

        def added(picked: Picked | None) -> None:
            if picked is None:
                return
            current = drafts.of(stage_id)
            drafts.typed[stage_id] = replace(current, added=(*current.added, picked))
            drafts.redraw()

        drafts.add(stage_id, self.typed, added)
