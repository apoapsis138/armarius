"""The boxes a Creation Worksheet step's experience is typed in, whichever of its
tables they stand in: the scores and points left move as you type, leaving a box
saves that one row, and Esc restores what was saved.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Literal

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent, QStandardItem
from PySide6.QtWidgets import QApplication, QLineEdit, QSpinBox, QWidget

from ..port import Budget, Edit, Picked, StepView, Typed, XpRow, XpRows
from .acts import ReleaseWatcher
from .eval_seam import DEFAULT_TIMEOUT_MS, Coalescer
from .places import Place, at
from .plain_text import set_plain_tooltip

#: The most xp one box takes.
MOST_XP = 999
#: Between a changing Score's old and new figures ("1 → 2").
CHANGE_ARROW = " → "

type FieldKind = Literal["xp", "specialty"]


@dataclass(frozen=True, slots=True)
class SaveOutcome:
    """Result of saving one row; refusal notices run outside eventFilter."""

    status: Literal["saved", "unchanged", "refused"]
    words: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class TableActions:
    """What a step's Arts and Abilities tables ask of the window."""

    evaluate: Callable[[str, Typed, Callable[[XpRows | None], None]], None]
    add: Callable[[str, Typed, Callable[[Picked | None], None]], None]
    on_added: Callable[[str, Picked], None]
    save_row: Callable[
        [str, str, Edit[int] | None, Edit[str] | None, tuple[Picked, ...]],
        SaveOutcome,
    ]
    on_refused: Callable[[str], None] = lambda _words: None
    choose_year: Callable[[str, int | None], bool] = lambda _stage, _age: True
    save_lab: Callable[[str, int, Edit[int]], SaveOutcome] = (
        lambda _stage, _age, _seasons: SaveOutcome("unchanged")
    )
    lab_drafts: Mapping[tuple[str, int], Edit[int]] = field(
        default_factory=dict[tuple[str, int], Edit[int]]
    )
    initial: Mapping[str, XpRows] = field(default_factory=dict[str, XpRows])
    delay_ms: int = 0
    timeout_ms: int | None = DEFAULT_TIMEOUT_MS


class StepEdits(QWidget):
    """What is being typed on a step, over what is saved. `moved` is told how
    the step's points stand, now and as anything is typed. Each box saves its
    one row on leave."""

    def __init__(
        self,
        step: StepView,
        stage_id: str,
        initial: XpRows,
        actions: TableActions,
        moved: Callable[[Budget], None],
    ) -> None:
        super().__init__()
        self.step, self.stage_id = step, stage_id
        self._version = initial.version
        self._columns = initial.columns
        self.hooks, self.moved = actions, moved
        self.editing: Typed = initial.typed
        rows = (*initial.arts, *initial.rows)
        self._row_keys: tuple[str, ...] = tuple(r.key for r in rows)
        self._saved_xp: dict[str, int] = {r.key: r.saved_xp for r in rows}
        self._saved_specialty: dict[str, str] = {r.key: r.saved_specialty for r in rows}
        self._widgets: dict[QObject, tuple[str, FieldKind]] = {}
        self._deferred: list[tuple[str, FieldKind]] = []
        self._detached = False
        self._committing = False
        self._release = ReleaseWatcher(self, self._commit_deferred)
        self._eval = Coalescer[Typed, XpRows | None](
            self,
            evaluate=partial(actions.evaluate, stage_id),
            on_result=self._apply,
            delay_ms=actions.delay_ms,
            timeout_ms=actions.timeout_ms,
        )
        self.boxes: dict[str, QSpinBox] = {}
        self.specialties: dict[str, QLineEdit] = {}
        #: Each row's cells for its score and its total, if it says one.
        self._sums: dict[str, tuple[QStandardItem, QStandardItem | None]] = {}
        #: What chooses each row in the table it stands in.
        self._point_at: dict[str, Callable[[str], None]] = {}

    def stands_in(
        self,
        key: str,
        point_at: Callable[[str], None],
        score: QStandardItem,
        total: QStandardItem | None = None,
    ) -> None:
        """Keep a row's cells up to date, and choose it as one of its boxes is
        come to."""
        self._point_at[key], self._sums[key] = point_at, (score, total)

    def detach(self) -> None:
        """Stop listening for teardown focus changes before the page is replaced."""
        self._detached = True
        self._deferred.clear()
        self._release.disarm()
        self._eval.cancel()

    def hold_added(self, picked: Picked) -> None:
        """Add a 0-xp row to this step's transient state."""
        self.editing = replace(self.editing, added=(*self.editing.added, picked))

    def fallback_place(self, current: Place) -> Place | None:
        """Next (or previous) open xp box, whole value selected, when the
        focused row disappears."""
        keys = self._row_keys
        for i, key in enumerate(keys):
            if current.name in (
                repr((self.step.key, key, "xp")),
                repr((self.step.key, key, "specialty")),
            ):
                candidates = (*keys[i + 1 :], *reversed(keys[:i]))
                nxt = next((k for k in candidates if self.boxes[k].isEnabled()), "")
                if not nxt:
                    return Place(repr((self.step.key,)))
                width = len(self.boxes[nxt].lineEdit().text())
                return Place(repr((self.step.key, nxt, "xp")), width, -width)
        return None

    def _set_editing(self, typed: Typed) -> None:
        self.editing = typed
        self._eval.request(typed)

    def xp_box(self, row: XpRow) -> QSpinBox:
        """A box for this step's xp on `row`, shut if the step can't buy it
        and spent nothing on it."""
        spin = self.boxes[row.key] = at(QSpinBox(), self.step.key, row.key, "xp")
        spin.setRange(0, max(MOST_XP, row.xp))
        spin.setValue(row.xp)
        spin.setAccessibleName(f"{row.name}: {self.step.title} xp")
        if not row.is_open:
            spin.setEnabled(False)
            set_plain_tooltip(spin, f"{self.step.title} xp can't buy {row.name}.")

        def changed(xp: int) -> None:
            saved = self._saved_xp.get(row.key, row.saved_xp)
            if xp == saved:
                self._set_editing(self.editing.without_xp(row.key))
            else:
                self._set_editing(self.editing.with_xp(row.key, saved, xp))

        def text_changed(raw: str) -> None:
            if raw.strip() != "":
                return
            saved = self._saved_xp.get(row.key, row.saved_xp)
            if saved == 0:
                self._set_editing(self.editing.without_xp(row.key))
            else:
                self._set_editing(self.editing.with_xp(row.key, saved, 0))

        spin.valueChanged.connect(changed)
        line = spin.lineEdit()
        line.textChanged.connect(text_changed)
        self._watch(spin, row.key, "xp")
        self._watch(line, row.key, "xp")
        return spin

    def specialty_line(self, row: XpRow) -> QLineEdit:
        line = at(QLineEdit(row.specialty), self.step.key, row.key, "specialty")
        self.specialties[row.key] = line
        line.setPlaceholderText("(none)")
        line.setAccessibleName(f"{row.name}: Specialty")
        line.setEnabled(row.is_known)

        def edited(words: str) -> None:
            saved = self._saved_specialty.get(row.key, row.saved_specialty)
            if words.strip() == saved:
                self._set_editing(self.editing.without_specialty(row.key))
            else:
                self._set_editing(self.editing.with_specialty(row.key, saved, words))

        line.textEdited.connect(edited)
        self._watch(line, row.key, "specialty")
        return line

    def _watch(self, widget: QObject, key: str, kind: FieldKind) -> None:
        self._widgets[widget] = (key, kind)
        widget.installEventFilter(self)

    def _is_dirty(self, key: str, kind: FieldKind) -> bool:
        if kind == "xp":
            spin = self.boxes.get(key)
            blank = spin is not None and spin.lineEdit().text().strip() == ""
            return key in self.editing.xp or blank
        line = self.specialties.get(key)
        return key in self.editing.specialties or (
            line is not None and line.text() != self._saved_specialty.get(key, "")
        )

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if self._detached or watched not in self._widgets:
            return super().eventFilter(watched, event)
        key, kind = self._widgets[watched]
        etype = event.type()
        if (
            etype == QEvent.Type.ShortcutOverride
            and isinstance(event, QKeyEvent)
            and event.key() == Qt.Key.Key_Escape
            and self._is_dirty(key, kind)
        ):
            event.accept()
            return True
        if etype == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            if event.key() == Qt.Key.Key_Escape and self._is_dirty(key, kind):
                self._revert_field(key, kind)
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._commit_field(key, kind)
                return True
        if etype == QEvent.Type.FocusIn:
            self._point_at[key](key)
            return super().eventFilter(watched, event)
        if etype == QEvent.Type.FocusOut and isinstance(event, QFocusEvent):
            return self._on_focus_out(key, kind, event)
        return super().eventFilter(watched, event)

    def _on_focus_out(self, key: str, kind: FieldKind, event: QFocusEvent) -> bool:
        if self._committing or event.reason() in (
            Qt.FocusReason.PopupFocusReason,
            Qt.FocusReason.ActiveWindowFocusReason,
        ):
            return False
        if kind == "xp" and (spin := self.boxes.get(key)) is not None:
            now = QApplication.focusWidget()
            if now is spin or now is spin.lineEdit():
                return False
        if not self._is_dirty(key, kind):
            return False
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            if (key, kind) not in self._deferred:
                self._deferred.append((key, kind))
            self._release.arm()
            return False
        self._commit_field(key, kind)
        return False

    def _commit_deferred(self) -> None:
        if self._detached or not self._deferred:
            return
        pending = list(self._deferred)
        self._deferred.clear()
        for key, kind in pending:
            if not self._detached:
                self._commit_field(key, kind)

    def _sync_xp_widget(self, key: str) -> None:
        """Turn a blank or un-interpreted spinbox into a numeric edit."""
        spin = self.boxes.get(key)
        if spin is None:
            return
        saved = self._saved_xp.get(key, 0)
        if spin.lineEdit().text().strip() == "":
            spin.blockSignals(True)
            spin.setValue(0)
            spin.blockSignals(False)
            if saved == 0:
                self.editing = self.editing.without_xp(key)
            else:
                self.editing = self.editing.with_xp(key, saved, 0)
            return
        spin.interpretText()
        if spin.value() != saved and key not in self.editing.xp:
            self.editing = self.editing.with_xp(key, saved, spin.value())

    def _revert_field(self, key: str, kind: FieldKind) -> None:
        if kind == "xp":
            saved = self._saved_xp.get(key, 0)
            if (spin := self.boxes.get(key)) is not None:
                spin.blockSignals(True)
                spin.setValue(saved)
                spin.lineEdit().setText(str(saved))
                spin.blockSignals(False)
            self._set_editing(self.editing.without_xp(key))
            return
        saved_words = self._saved_specialty.get(key, "")
        if (line := self.specialties.get(key)) is not None:
            line.blockSignals(True)
            line.setText(saved_words)
            line.blockSignals(False)
        self._set_editing(self.editing.without_specialty(key))

    def _commit_field(self, key: str, kind: FieldKind) -> SaveOutcome:
        if self._detached or self._committing:
            return SaveOutcome("unchanged")
        if kind == "xp":
            self._sync_xp_widget(key)
        else:
            self._normalize_specialty(key)
        xp = self.editing.xp.get(key) if kind == "xp" else None
        spec = self.editing.specialties.get(key) if kind == "specialty" else None
        # A held 0-xp row can't persist a Specialty until it has xp.
        if (
            kind == "xp"
            and xp is not None
            and xp.now > 0
            and self._saved_xp.get(key, 0) == 0
            and key in self.editing.specialties
        ):
            spec = self.editing.specialties[key]
        if xp is None and spec is None:
            return SaveOutcome("unchanged")
        return self._run_save(key, xp, spec)

    def _normalize_specialty(self, key: str) -> None:
        line = self.specialties.get(key)
        saved = self._saved_specialty.get(key, "")
        if line is not None and line.text() != saved and line.text().strip() == saved:
            line.blockSignals(True)
            line.setText(saved)
            line.blockSignals(False)
            self.editing = self.editing.without_specialty(key)

    def _run_save(
        self, key: str, xp: Edit[int] | None, spec: Edit[str] | None
    ) -> SaveOutcome:
        self._committing = True
        try:
            outcome = self.hooks.save_row(
                self.stage_id, key, xp, spec, self.editing.added
            )
        finally:
            self._committing = False
        if outcome.status == "saved":
            self._eval.cancel()
            if xp is not None:
                self._saved_xp[key] = xp.now
                self.editing = self.editing.without_xp(key)
                if xp.now > 0:
                    self.editing = self.editing.without_added(key)
            if spec is not None:
                self._saved_specialty[key] = spec.now.strip()
                self.editing = self.editing.without_specialty(key)
        elif outcome.status == "refused":
            if xp is not None:
                self._revert_field(key, "xp")
            if spec is not None:
                self._revert_field(key, "specialty")
            self.hooks.on_refused(outcome.words)
        return outcome

    def flush_all(self) -> bool:
        """Commit any pending or dirty edits on this table; False if refused."""
        if self._detached:
            return True
        self._release.disarm()
        pending, self._deferred = list(self._deferred), []
        for key in list(self.boxes):
            self._sync_xp_widget(key)
        for key in list(self.specialties):
            self._normalize_specialty(key)
        keys = (*(k for k, _ in pending), *self.editing.xp, *self.editing.specialties)
        for key in dict.fromkeys(keys):
            xp, spec = self.editing.xp.get(key), self.editing.specialties.get(key)
            if (xp is not None or spec is not None) and (
                self._run_save(key, xp, spec).status == "refused"
            ):
                return False
        return True

    def _apply(self, shown: XpRows | None) -> None:
        if shown is None or (shown.version, shown.columns) != (
            self._version,
            self._columns,
        ):
            return
        for row in (*shown.arts, *shown.rows):
            if row.key not in self._sums:
                continue
            score, total = self._sums[row.key]
            if total is not None:
                total.setText(str(row.total))
            changed = row.score != row.was
            score.setText(
                f"{row.was}{CHANGE_ARROW}{row.score}" if changed else f"{row.was}"
            )
            font = score.font()
            font.setBold(changed)
            score.setFont(font)
        self.moved(shown.budget)


def dropped_live_edit(before: Typed, after: Typed) -> bool:
    """Whether any dirty xp or Specialty edit in `before` was dropped by a
    concurrent save to that same value."""
    if any(k not in after.xp and e.now != e.over for k, e in before.xp.items()):
        return True
    return any(
        k not in after.specialties and e.now.strip() != e.over
        for k, e in before.specialties.items()
    )
