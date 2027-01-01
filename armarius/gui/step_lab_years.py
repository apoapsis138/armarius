"""Lab-seasons spinbox binding and the Lump-sum Lab years section on a
Creation Worksheet step (After Apprenticeship).

Pattern: Composite (the Lab years section assembles the vis line, inline
spinbox table, heading Delete button, and Add lab year… button) talking to
the window Mediator via `TableActions`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QFocusEvent, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..port import (
    Act,
    Edit,
    Entry,
    Fact,
    LabYearsView,
    SectionView,
    Summary,
    WorksheetView,
)
from .acts import list_buttons, wire_row_actions
from .picks import Picks
from .places import at
from .release_watcher import ReleaseWatcher
from .row_tables import under_table
from .sections import dim_line, section
from .sheet_parts import TextBlock
from .step_edits import SaveOutcome, TableActions
from .style.pieces import serif
from .style.tokens import VALUE, S
from .themes import Palette
from .widgets.ledgers import mark_key, rows_model, rows_view

#: Key prefix for a step's Lump-sum Lab years section.
LAB_KEY_PREFIX = "lab:"


def lab_section_key(stage_id: str) -> str:
    return f"{LAB_KEY_PREFIX}{stage_id}"


def remember_shown_years(
    chosen: dict[str, dict[str, int | None]], made: WorksheetView
) -> None:
    """Keep each yearly step's currently shown year across subsequent redraws."""
    for step in made.steps:
        if step.years is not None:
            chosen.setdefault(made.id, {})[step.years.stage_id] = (
                step.years.selected_age
            )


def reconcile_lab_drafts(
    made: WorksheetView, held: Mapping[tuple[str, int], Edit[int]]
) -> tuple[dict[tuple[str, int], Edit[int]], bool]:
    """Keep live lab-seasons drafts whose saved value still matches `edit.over`
    and whose typed value still fits `lab_max`; return `(surviving, superseded)`."""
    if not held:
        return {}, False
    saved_now: dict[tuple[str, int], tuple[int, int]] = {}
    for step in made.steps:
        if (
            step.years is not None
            and step.years.selected_age is not None
            and step.years.lab_editable
        ):
            saved_now[(step.years.stage_id, step.years.selected_age)] = (
                step.years.lab_seasons,
                step.years.lab_max,
            )
        if step.lab_years is not None:
            for row in step.lab_years.rows:
                saved_now[(step.lab_years.stage_id, row.age)] = (
                    row.seasons,
                    row.lab_max,
                )
    surviving: dict[tuple[str, int], Edit[int]] = {}
    superseded = False
    for key, edit in held.items():
        current = saved_now.get(key)
        if (
            current is not None
            and current[0] == edit.over
            and 0 <= edit.now <= current[1]
        ):
            surviving[key] = edit
        elif edit.now != edit.over:
            superseded = True
    return surviving, superseded


def lab_entries(view: LabYearsView) -> tuple[Entry, ...]:
    """Entries for `Picks` and heading buttons on `LabYearsSection`."""
    return tuple(
        Entry(
            key=str(row.age),
            cells=(
                row.year_label,
                str(row.age),
                str(row.seasons),
                str(row.points_taken),
            ),
            details=Summary(
                title=f"Age {row.age}",
                subtitle=row.year_label,
                facts=(
                    Fact(label="Lab seasons", value=str(row.seasons)),
                    Fact(label="Points taken", value=str(row.points_taken)),
                ),
            ),
            acts=(row.delete,),
        )
        for row in view.rows
    )


class LabBoxBinder(QObject):
    """Save-on-leave, Enter, and Esc handling for lab-seasons spinboxes."""

    def __init__(
        self,
        parent: QObject,
        stage_id: str,
        save_lab: Callable[[str, int, Edit[int]], SaveOutcome],
        on_refused: Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self._stage_id = stage_id
        self._save_lab = save_lab
        self._on_refused = on_refused
        self._boxes: dict[int, QSpinBox] = {}
        self._saved: dict[int, int] = {}
        self._on_live: dict[int, Callable[[int], None]] = {}
        self._widgets: dict[QObject, int] = {}
        self._deferred: list[int] = []
        self._detached = False
        self._committing = False
        self._release = ReleaseWatcher(self, self._commit_deferred)

    def watch(
        self,
        spin: QSpinBox,
        age: int,
        saved: int,
        *,
        draft: Edit[int] | None = None,
        on_live: Callable[[int], None] | None = None,
    ) -> None:
        self._boxes[age] = spin
        self._saved[age] = saved
        if on_live is not None:
            self._on_live[age] = on_live
        if draft is not None and draft.over == saved:
            spin.blockSignals(True)
            spin.setValue(draft.now)
            spin.blockSignals(False)
        for widget in (spin, spin.lineEdit()):
            self._widgets[widget] = age
            widget.installEventFilter(self)
        if on_live is not None:
            spin.valueChanged.connect(on_live)

            def text_changed(
                raw: str, box: QSpinBox = spin, cb: Callable[[int], None] = on_live
            ) -> None:
                stripped = raw.strip()
                if stripped == "":
                    cb(0)
                elif stripped.isdigit():
                    cb(min(box.maximum(), max(box.minimum(), int(stripped))))

            spin.lineEdit().textChanged.connect(text_changed)

    def transient_edits(self) -> dict[tuple[str, int], Edit[int]]:
        """Unsaved lab-seasons edits to carry across an in-place redraw."""
        out: dict[tuple[str, int], Edit[int]] = {}
        for age, spin in self._boxes.items():
            if not self._is_dirty(age):
                continue
            raw = spin.lineEdit().text().strip()
            now = 0 if raw == "" else spin.value()
            saved = self._saved[age]
            if now != saved:
                out[(self._stage_id, age)] = Edit(over=saved, now=now)
        return out

    def detach(self) -> None:
        self._detached = True
        self._deferred.clear()
        self._release.disarm()

    def _is_dirty(self, age: int) -> bool:
        spin = self._boxes[age]
        raw = spin.lineEdit().text().strip()
        if raw == "":
            return True
        return spin.value() != self._saved[age] or raw != str(self._saved[age])

    def _revert(self, age: int) -> None:
        spin, saved = self._boxes[age], self._saved[age]
        spin.blockSignals(True)
        spin.setValue(saved)
        spin.lineEdit().setText(str(saved))
        spin.blockSignals(False)
        if (cb := self._on_live.get(age)) is not None:
            cb(saved)

    def _sync(self, age: int) -> int:
        spin = self._boxes[age]
        if spin.lineEdit().text().strip() == "":
            spin.blockSignals(True)
            spin.setValue(0)
            spin.blockSignals(False)
            return 0
        spin.interpretText()
        return spin.value()

    def _commit(self, age: int) -> SaveOutcome:
        if self._detached or self._committing:
            return SaveOutcome("unchanged")
        value = self._sync(age)
        saved = self._saved[age]
        if value == saved:
            return SaveOutcome("unchanged")
        self._committing = True
        try:
            outcome = self._save_lab(self._stage_id, age, Edit(over=saved, now=value))
        finally:
            self._committing = False
        if outcome.status in ("saved", "lost"):
            self._saved[age] = value
        elif outcome.status == "refused":
            self._revert(age)
            self._on_refused(outcome.words)
        return outcome

    def _commit_deferred(self) -> None:
        if self._detached or not self._deferred:
            return
        pending, self._deferred = list(self._deferred), []
        for age in pending:
            if not self._detached:
                self._commit(age)

    def flush_all(self) -> bool:
        if self._detached:
            return True
        self._release.disarm()
        pending, self._deferred = list(self._deferred), []
        for age in dict.fromkeys((*pending, *self._boxes)):
            if self._commit(age).status == "refused":
                return False
        return True

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if self._detached or watched not in self._widgets:
            return super().eventFilter(watched, event)
        age = self._widgets[watched]
        etype = event.type()
        if (
            etype == QEvent.Type.ShortcutOverride
            and isinstance(event, QKeyEvent)
            and event.key() == Qt.Key.Key_Escape
            and self._is_dirty(age)
        ):
            event.accept()
            return True
        if etype == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            if event.key() == Qt.Key.Key_Escape and self._is_dirty(age):
                self._revert(age)
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._commit(age)
                return True
        if etype == QEvent.Type.FocusOut and isinstance(event, QFocusEvent):
            if self._committing or event.reason() in (
                Qt.FocusReason.PopupFocusReason,
                Qt.FocusReason.ActiveWindowFocusReason,
            ):
                return False
            spin = self._boxes[age]
            now = QApplication.focusWidget()
            if now is spin or now is spin.lineEdit():
                return False
            if not self._is_dirty(age):
                return False
            if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
                if age not in self._deferred:
                    self._deferred.append(age)
                self._release.arm()
                return False
            self._commit(age)
        return super().eventFilter(watched, event)


class LabYearsSection(QWidget):
    """Lump-sum Lab years section: vis allowance, inline-editable lab table,
    heading Delete button, and Add lab year… button."""

    def __init__(
        self,
        view: LabYearsView,
        p: Palette,
        picks: Picks,
        ask: Callable[[Act], object],
        actions: TableActions,
    ) -> None:
        super().__init__()
        self.view = view
        self._binder = LabBoxBinder(
            self, view.stage_id, actions.save_lab, actions.on_refused
        )
        self.spinboxes: dict[int, QSpinBox] = {}
        key = lab_section_key(view.stage_id)
        entries = lab_entries(view)
        listed = SectionView(
            key=key,
            title="Lab years",
            columns=("Year", "Age", "Lab seasons", "Points taken"),
            entries=entries,
            entry_acts=("Delete",),
        )
        buttons = list_buttons(listed, p, picks, ask, listed.entry_acts)
        adds = (
            [(view.add.label, partial(ask, view.add))] if view.add is not None else []
        )

        body = QWidget()
        col = QVBoxLayout(body)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(S)
        vis = TextBlock(view.vis_line, p)
        vis.setFont(serif(VALUE))
        col.addWidget(vis)

        if view.rows:
            rows = [
                (
                    str(row.age),
                    (row.year_label, str(row.age), "", str(row.points_taken)),
                )
                for row in view.rows
            ]
            model = rows_model(listed.columns, rows, numeric={1, 2, 3})
            choose = picks.chooser(key)
            table = at(rows_view(model, p, choose, stretch=0), key)
            table.setAccessibleName("Lab years")
            picks.listed(key, partial(mark_key, table))
            spins_by_key: dict[str, QSpinBox] = {}
            for place, row in enumerate(view.rows):
                if not row.in_range:
                    model.item(place, 0).setForeground(QColor(p["text-error"]))
                spin = at(QSpinBox(), key, str(row.age), "seasons")
                spin.setRange(0, row.lab_max)
                spin.setValue(row.seasons)
                spin.setAccessibleName(f"Age {row.age}: Lab seasons")
                self._binder.watch(
                    spin,
                    row.age,
                    row.seasons,
                    draft=actions.lab_drafts.get((view.stage_id, row.age)),
                )
                self.spinboxes[row.age] = spin
                spins_by_key[str(row.age)] = spin
                table.setIndexWidget(model.index(place, 2), spin)
            table.setColumnWidth(2, max(table.columnWidth(2), 90))
            wire_row_actions(
                table,
                {entry.key: entry.acts for entry in entries},
                adds,
                ask,
                choose,
                boxes=spins_by_key,
            )
            col.addWidget(under_table(table, adds, key))
        else:
            col.addWidget(dim_line("No lab years declared.", p))
            if adds:
                row_layout = QHBoxLayout()
                for words, on_click in adds:
                    btn = at(QPushButton(words), key, words)
                    btn.setCursor(Qt.CursorShape.PointingHandCursor)
                    btn.clicked.connect(lambda _checked=False, fn=on_click: fn())
                    row_layout.addWidget(btn)
                row_layout.addStretch(1)
                col.addLayout(row_layout)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(section("Lab years", p, body, buttons=buttons))

    def transient_lab_edits(self) -> dict[tuple[str, int], Edit[int]]:
        return self._binder.transient_edits()

    def flush_lab(self) -> bool:
        return self._binder.flush_all()

    def detach(self) -> None:
        self._binder.detach()
