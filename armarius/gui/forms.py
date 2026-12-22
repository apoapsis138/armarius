"""The desktop's dialogs for the steps a sheet's buttons run
(commands.py): a form drawn from a list of form_spec.DialogFields and
checked with form_spec, so the core's own rules accept and refuse its
entries; a searchable list
to choose from; and a yes-or-no question.

A field's kind picks its widget: a line for text and numbers, a box for
multi-line text, a drop-down for a choice, a tick box for a check, and a
plain line for read-only information. A "picker" field is a button
showing its value that runs the field's chooser (its core steps, each as
a window over the form), or, holding a list, the list with Add, Edit and
Delete; one with neither is shown read-only.

`run_steps` runs a chain of steps as windows; the window runs a button's
steps the same way, in place.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import shiboken6
from PySide6.QtCore import QEvent, QObject, QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from .. import form_spec
from ..catalog_filters import nothing_listed
from ..catalog_filters import problem as filter_problem
from ..commands import (
    ALTERNATIVE,
    CANCELLED,
    RECENT,
    Cancelled,
    Choice,
    Choose,
    ChooseFile,
    Confirm,
    Empty,
    Finished,
    Form,
    FormCard,
    Other,
    Picked,
    PickerKind,
    Question,
    Read,
    Refuse,
    bar,
    counted,
    drive,
    has_words,
    heading,
    in_headings,
    name_first,
    search_prompt,
)
from ..filter_state import PickerMemory, passes, remembered, restored
from ..form_spec import DialogField, FieldError, ListEditor
from ..forms import printing
from ..handout_layout import FOLLOW, Preview, Reading
from ..markup import PROBLEM_GLYPH, escape
from ..shows import GONE_NOTE
from . import shields, sounds
from .choices import PickerButton
from .filter_bar import FilterBar
from .form_tiles import Tiles
from .handout_copy import copy_window
from .handout_page import HandoutWindow, preview_window
from .handout_print import print_handout
from .markup_html import plain, to_html
from .style.frame import CLOSE, keep_on_screen
from .style.ornaments import InspectorFrame
from .style.paper import lift
from .style.pieces import FILTER, light_chip, own_sheet, pill
from .style.pieces import heading as heading_font
from .style.tokens import (
    HINT,
    LABEL,
    MEDIUM,
    NARROW,
    PICKER_HEIGHT,
    PICKER_WIDTH,
    VALUE,
    WIDE,
    XS,
    L,
    M,
    S,
)
from .style.window_frame import Window
from .themes import Palette
from .widgets import (
    ANCHOR,
    ClickableCard,
    Inspector,
    TitledRows,
    ToggleSwitch,
    card_grid,
    edit_button,
    narrow_choice,
    rule,
    serif,
    table_style,
    text,
)

#: Shows a step's dialog and waits: Accepted or Rejected. The window's
#: `ask`, which tests replace to answer without showing anything.
Ask = Callable[[QDialog], int]

#: How many letters a form's drop-down shows before it cuts a choice short.
FORM_CHOICE_LETTERS = 16

#: Field kinds the dialog reads as typed text, parsed by form_spec.
_LINE_KINDS = {"text", "secret", "int", "optint", "optfloat"}


def _shown_text(value: object) -> str:
    return "" if value is None else str(value)


def mnemonic_labels(labels: list[str]) -> list[str]:
    """Each of a form's `labels` with its shortcut letter marked (&): the
    first letter of it no label before has taken, or none when every
    letter is taken. A label's own & is doubled, to show as itself."""
    taken: set[str] = set()
    marked: list[str] = []
    for label in labels:
        free = next(
            (
                at
                for at, letter in enumerate(label)
                if letter.isalpha() and letter.lower() not in taken
            ),
            None,
        )
        words = label.replace("&", "&&")
        if free is not None:
            taken.add(label[free].lower())
            at = free + label[:free].count("&")
            words = words[:at] + "&" + words[at:]
        marked.append(words)
    return marked


def _takes_focus(field: QWidget) -> QWidget | None:
    """The part of a form's `field` the keyboard goes to: a picker's
    button, a list's rows, or the field itself; None for one shown only."""
    if isinstance(field, _PickerField):
        return field.button
    if isinstance(field, _Grid):
        return field.focusProxy()
    if isinstance(field, _ListField):
        return field.list
    if isinstance(field, Tiles):
        return field  # its focus goes on to the chosen tile
    if field.focusPolicy() == Qt.FocusPolicy.NoFocus:
        return None
    return field


class FormWindow(Window):
    """A form as a window (style/window_frame.py): its title over a hedera
    rule, a body, an error line and its buttons (Cancel, then the
    action), asking before Cancel loses unsaved changes."""

    def __init__(
        self,
        title: str,
        p: Palette,
        action: str,
        parent: QWidget | None,
    ) -> None:
        super().__init__(title, p, parent)
        self.heading = self.add_heading(title)
        self.error = text("", p["text-error"], serif(VALUE, italic=True), wrap=True)
        self.error.hide()
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(self.reject)
        self.save = QPushButton(action)
        self.save.setDefault(True)
        self.ask: Ask = lambda dialog: dialog.exec()

    def unsaved(self) -> bool:
        """Whether leaving now would lose changes: a window that tracks
        them says so, and Cancel, the X and Esc then ask first."""
        return False

    def reject(self) -> None:
        if self.unsaved() and not self._discards():
            return
        super().reject()

    def _discards(self) -> bool:
        """Ask whether to leave without saving."""
        question = ConfirmDialog(
            "Leave without saving? Your changes won't be kept.",
            self.p,
            self,
            yes_label="Discard Changes",
            title="Unsaved Changes",
        )
        question.cancel.setText("Keep Editing")
        return self.ask(question) == QDialog.DialogCode.Accepted

    def finish(self) -> None:
        """Put the error line and the buttons under the body."""
        self.column.addWidget(self.error)
        buttons = self.buttons_row = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.cancel)
        buttons.addWidget(self.save)
        self.column.addLayout(buttons)

    def refuse(self, words: str) -> None:
        sounds.play("tock")
        self.error.setText(plain(words))
        self.error.show()


#: The widest a form opened as a window grows to fit its labels, and the
#: tallest it grows to fit its fields.
WIDEST_WINDOW, TALLEST_WINDOW = 1100, 820


class _FieldsBody(QWidget):
    """The fields' page inside their scrolling box. Resized by the box, it
    works its rows out again before they are drawn: Qt's form layout can
    reuse row heights it worked out for another width, and has already
    placed the rows with them by the time this runs."""

    def resizeEvent(self, event: QResizeEvent) -> None:
        if (layout := self.layout()) is not None:
            layout.invalidate()
            layout.activate()
        super().resizeEvent(event)


def _settle(widget: QWidget) -> None:
    """Lay out the boxes from `widget` up to its window, innermost first, so
    a size `widget` just changed counts at once. Left to Qt, the change
    climbs one box per trip through the event loop, after a form has
    measured its fields (_size_window)."""
    box: QWidget | None = widget
    while box is not None and not box.isWindow():
        if (layout := box.layout()) is not None:
            layout.activate()
        box = box.parentWidget()


class FieldsDialog(FormWindow):
    """A form from `fields`; `values` holds what it saved, after exec()
    returns Accepted. `validate` and `live` are commands.Form's."""

    #: commands.Form's hold_save; hold_save sets it.
    save_held = False
    alternative: QPushButton | None = None

    def __init__(
        self,
        title: str,
        fields: list[DialogField],
        p: Palette,
        parent: QWidget | None = None,
        *,
        validate: Callable[[dict[str, Any]], str | None] | None = None,
        live: Callable[[dict[str, Any]], str] | None = None,
        save_label: str = "Save",
        ask: Ask | None = None,
        picture: Callable[[dict[str, Any]], Any] | None = None,
        inspector: str = "",
        cancel_label: str = "Cancel",
        preview: Callable[[dict[str, Any]], Preview] | None = None,
    ) -> None:
        super().__init__(title, p, save_label, parent)
        self.cancel.setText(cancel_label)
        #: commands.Form's live_title; follow_title sets it.
        self.live_title: Callable[[dict[str, Any]], str] | None = None
        #: The main window's memory of pickers' filters (step_dialog sets
        #: it), handed on to the pickers this form's fields open.
        self.memory: PickerMemory | None = None
        self.picture, self.preview = picture, preview
        self.fields = fields
        if ask is not None:
            self.ask = ask
        self.validate, self.live = validate, live
        self.values: dict[str, Any] = {}
        self.inputs: dict[str, QWidget] = {}
        self.rows: dict[str, tuple[QLabel, QWidget]] = {}
        self._start_sections(fields)
        # refit's, made first: a field asks for it while it is built.
        self._refit = QTimer(self)
        self._refit.setSingleShot(True)
        self._refit.timeout.connect(lambda: self._size_window(grow=True))
        toggles = [spec for spec in fields if spec.kind == "toggle"]
        rows = [spec for spec in fields if spec.kind != "toggle"]
        area = self._fields_area(rows)
        if toggles:
            self.column.addLayout(self._toggles_row(toggles))
        self.column.addWidget(area, 1)
        self.live_line = QLabel()
        self.live_line.setTextFormat(Qt.TextFormat.RichText)
        self.live_line.setWordWrap(True)
        self.live_line.setVisible(live is not None)
        # The picture (a shield) sits left of the live line.
        self.picture_label = QLabel()
        self.picture_label.setVisible(False)
        under = QHBoxLayout()
        under.setSpacing(L)
        under.addWidget(self.picture_label)
        if inspector:
            under.addWidget(self._inspector(inspector), 1)
        else:
            under.addWidget(self.live_line, 1)
        self.column.addLayout(under)
        self.save.clicked.connect(self.try_save)
        self.finish()
        if preview is not None:
            self.preview_button = QPushButton("Preview")
            self.preview_button.setObjectName("preview")
            self.preview_button.setToolTip("Draw it as it stands, without saving.")
            self.preview_button.clicked.connect(
                lambda _checked=False: self.show_preview()
            )
            self.buttons_row.insertWidget(0, self.preview_button)
        if self.has_sections:
            self.buttons_row.insertWidget(0, self.add_section)
        self._update_shown()
        self._size_window()
        #: What a window that keeps something opened with; a calculator's
        #: Close (any other label) has nothing to lose.
        self.cancels = cancel_label == "Cancel"
        self.opened_with = self._as_typed()

    def _fields_area(self, fields: list[DialogField]) -> QScrollArea:
        """The fields, a labelled row each, in a box that scrolls once
        the window is as tall as it may be (_size_window)."""
        self.hints: dict[str, QLabel] = {}
        self.info: dict[str, QLabel] = {}
        body = _FieldsBody()
        self.form = QFormLayout(body)
        self.form.setContentsMargins(0, XS, S, XS)
        self.form.setHorizontalSpacing(L)
        self.form.setVerticalSpacing(S)
        for spec in fields:
            self._add_row(spec)
        self._tie_labels()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(body)
        area.setMinimumWidth(MEDIUM)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Tab goes to the fields, not the box round them; it scrolls to
        # the field Tab reaches.
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area, self.body = area, body
        return area

    def _toggles_row(self, toggles: list[DialogField]) -> QHBoxLayout:
        """The form's "toggle" fields as filter pills above its fields, at
        the right, in line with the fields' right edge (inside the
        scroll bar's room)."""
        row = QHBoxLayout()
        row.setSpacing(S)
        row.addStretch(1)
        for spec in toggles:
            button = self._input(spec)
            self.inputs[spec.key] = button
            row.addWidget(button)
        row.addSpacing(self.area.verticalScrollBar().sizeHint().width() + S)
        return row

    def refit(self) -> None:
        """Grow the window for a field that grew, once what is being laid out
        or shown now is done: measured before that, the sizes are old."""
        self._refit.start(0)

    def _size_window(self, *, grow: bool = False) -> None:
        """Wide enough for the longest label and its field
        beside it, and tall enough for every field and what is under
        them (a wrapped hint, the live line or gloss), up to TALLEST_WINDOW,
        past which the fields scroll. `grow`: never smaller than it is now,
        so a window widened by hand stays so, and kept on the screen."""
        area, body = self.area, self.body
        frame = 2 * area.frameWidth()
        scrollbar = area.verticalScrollBar().sizeHint().width()
        wide = body.sizeHint().width() + frame + scrollbar + 60
        width = min(max(WIDE, wide), WIDEST_WINDOW)
        if grow:
            width = max(width, self.width())
        self.resize(width, self.height())
        self.column.activate()
        viewport = width - self.column.contentsMargins().left() * 2 - frame - scrollbar
        fields = (
            body.heightForWidth(viewport)
            if body.hasHeightForWidth()
            else body.sizeHint().height()
        )
        under = self.sizeHint().height() - area.sizeHint().height()
        tall = min(TALLEST_WINDOW, under + fields + frame + 8)
        if not grow:
            self.resize(width, tall)
        elif tall > self.height():
            self.resize(width, tall)
            if self.isVisible():
                keep_on_screen(self)

    def _inspector(self, heading: str) -> InspectorFrame:
        """The live text boxed as a gloss at the foot of the page, under
        its heading."""
        panel = InspectorFrame(heading, self.p)
        box = QVBoxLayout(panel)
        box.setContentsMargins(InspectorFrame.MARGIN, InspectorFrame.TOP, L, L)
        self.live_line.setFont(serif(VALUE))
        box.addWidget(self.live_line)
        return panel

    # Drawing the fields

    def _add_row(self, spec: DialogField) -> None:
        widget = self._input(spec)
        if spec.kind == "roster":
            # The width of the form, under the rows before it.
            self.form.addRow(widget)
            self.rows[spec.key] = (QLabel(), widget)
            self.inputs[spec.key] = widget
            return
        label = QLabel(plain(spec.label))
        label.setFont(serif(LABEL))
        label.setStyleSheet(
            own_sheet(f"color:{self.p['label']}; background:transparent")
        )
        if plain(spec.label) != spec.label.replace("\\[", "["):
            # A label with its own emphasis (Advance Time's date) keeps it,
            # and so has no shortcut letter (_tie_labels).
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setText(to_html(spec.label, self.p))
        if spec.hint or spec.live_hint is not None:
            cell = QWidget()
            stack = QVBoxLayout(cell)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(XS)
            stack.addWidget(widget)
            hint = text(
                plain(spec.hint), self.p["dim"], serif(HINT, italic=True), wrap=True
            )
            stack.addWidget(hint)
            if spec.live_hint is not None:
                self.hints[spec.key] = hint
            shown: QWidget = cell
        else:
            shown = widget
        if spec.optional:
            shown = self._removable(spec, shown)
        self.form.addRow(label, shown)
        self.rows[spec.key] = (label, shown)
        if spec.kind != "info":
            self.inputs[spec.key] = widget

    def _start_sections(self, fields: list[DialogField]) -> None:
        self.added = form_spec.opened_sections(fields)
        self.has_sections = any(spec.optional for spec in fields)
        self.removers: dict[str, QPushButton] = {}
        self.section_menu = QMenu()
        self.add_section = QPushButton("Add a section…")
        self.add_section.setObjectName("add-section")
        self.add_section.setAutoDefault(False)
        self.add_section.clicked.connect(lambda _checked=False: self._offer_sections())

    def _removable(self, spec: DialogField, shown: QWidget) -> QWidget:
        cell = QWidget()
        row = QHBoxLayout(cell)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(S)
        row.addWidget(shown, 1)
        remove = QPushButton("×")
        remove.setObjectName("remove-section")
        remove.setAutoDefault(False)
        remove.setAccessibleName(f"Remove {plain(spec.label)}")
        remove.setToolTip("Remove this section: it is emptied and hidden.")
        remove.setFixedWidth(remove.fontMetrics().horizontalAdvance("×") + 2 * L)
        remove.clicked.connect(
            lambda _checked=False, key=spec.key: self.remove_section(key)
        )
        row.addWidget(remove, 0, Qt.AlignmentFlag.AlignTop)
        self.removers[spec.key] = remove
        return cell

    def _offer_sections(self) -> None:
        current = form_spec.current_values(self._readable(), self.read)
        self.section_menu.clear()
        for spec in form_spec.addable(self.fields, current, self.added):
            action = self.section_menu.addAction(plain(spec.label).replace("&", "&&"))
            action.triggered.connect(
                lambda _checked=False, key=spec.key: self.show_section(key)
            )
        button = self.add_section
        self.section_menu.popup(button.mapToGlobal(button.rect().bottomLeft()))

    def show_section(self, key: str) -> None:
        """Show the optional section `key` and put the keyboard in it."""
        self.added.add(key)
        self._update_shown()
        _settle(self.rows[key][1])
        self.area.ensureWidgetVisible(self.rows[key][1])
        if (target := _takes_focus(self.inputs[key])) is not None:
            target.setFocus()

    def remove_section(self, key: str) -> None:
        """Empty the optional section `key` and hide it again, without the
        suggestions or side effects a change of it makes, and give the
        keyboard to Add a section…."""
        self.added.discard(key)
        self._fill(key, None)
        self._update_shown()
        self.add_section.setFocus()

    def _tie_labels(self) -> None:
        """Make each label the buddy of the field it names, so a screen
        reader reads them together and Alt with the label's underlined
        letter (mnemonic_labels) jumps to the field."""
        #: Each label tied to a field, with its words before any letter
        #: was marked.
        self._tied: list[tuple[QLabel, str]] = []
        for key, (label, _shown) in self.rows.items():
            if (
                key in self.inputs
                and (target := _takes_focus(self.inputs[key])) is not None
            ):
                label.setBuddy(target)
                if label.textFormat() != Qt.TextFormat.RichText:
                    self._tied.append((label, label.text()))
        self._mark_letters()

    def _relabel(self, label: QLabel, words: str) -> None:
        """Give a tied label new words, its shortcut letter marked anew."""
        self._tied = [
            (tied, words if tied is label else was) for tied, was in self._tied
        ]

    def _mark_letters(self) -> None:
        """Give the shortcut letters (mnemonic_labels) to the rows shown
        only, so a hidden row takes no letter a shown one could have."""
        shown = [(label, words) for label, words in self._tied if not label.isHidden()]
        marked = mnemonic_labels([words for _, words in shown])
        for (label, _words), words in zip(shown, marked, strict=True):
            label.setText(words)
        for label, words in self._tied:
            if label.isHidden():
                label.setText(words.replace("&", "&&"))

    def _input(self, spec: DialogField) -> QWidget:
        changed = self._changed(spec)
        if spec.kind in _LINE_KINDS:
            line = QLineEdit(_shown_text(spec.value))
            line.setPlaceholderText(plain(spec.placeholder))
            if spec.kind == "secret":
                line.setEchoMode(QLineEdit.EchoMode.Password)
            line.textEdited.connect(changed)
            return line
        if spec.kind == "area":
            box = QPlainTextEdit(_shown_text(spec.value))
            box.setFixedHeight(120)
            # Tab leaves the box for the next field, as in every other.
            box.setTabChangesFocus(True)
            box.textChanged.connect(changed)
            return box
        if spec.kind == "select":
            combo = narrow_choice(FORM_CHOICE_LETTERS)
            options, chosen = form_spec.select_choices(spec)
            if spec.allow_blank:
                combo.addItem(plain(spec.placeholder) or "(none)", None)
            for label, value in options:
                combo.addItem(plain(label), value)
            combo.setCurrentIndex(max(0, combo.findData(chosen)))
            combo.currentIndexChanged.connect(changed)
            return combo
        if spec.kind == "grid":
            return _Grid(spec, self.p, changed)
        if spec.kind == "tiles":
            return Tiles(spec, self.p, changed)
        if spec.kind == "toggle":

            def flipped() -> None:
                changed()
                # Rows it hid give back their room; rows it showed take it.
                self._size_window()

            return _Toggle(spec, self.p, flipped)
        if spec.kind == "check":
            tick = QCheckBox()
            tick.setChecked(bool(spec.value))
            tick.toggled.connect(changed)
            return tick
        if spec.kind == "picker":
            if spec.items is not None:
                return _ListField(spec, spec.items, self)
            if spec.choose is not None:
                return _PickerField(spec, self)
            shown = spec.display(spec.value) if spec.display else spec.value
            return _Held(spec.value, plain(_shown_text(shown)), self.p)
        if spec.kind == "roster":
            return _Roster(spec, self.p, self.try_save)
        if spec.kind == "info":
            words = _shown_text(spec.value)
            shown = text(plain(words), self.p["foreground"], serif(VALUE), wrap=True)
            if spec.rich:
                shown.setTextFormat(Qt.TextFormat.RichText)
                shown.setText(to_html(words, self.p))
            if spec.live_info is not None:
                self.info[spec.key] = shown
            return shown
        raise ValueError(f"The desktop can't draw a {spec.kind!r} field yet.")

    # Reading them back

    def read(self, spec: DialogField) -> Any:
        """What a field's widget holds, as form_spec reads it."""
        widget = self.inputs[spec.key]
        if isinstance(widget, _Grid):
            return {key: box.text().strip() for key, box in widget.boxes.items()}
        if isinstance(widget, QLineEdit):
            return widget.text().strip()
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText().rstrip()
        if isinstance(widget, QComboBox):
            return widget.currentData()
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if isinstance(
            widget, _Held | _PickerField | _ListField | Tiles | _Toggle | _Roster
        ):
            return widget.value
        return None

    def set_value(self, key: str, value: Any) -> None:
        """Put `value` in a field's widget, as the user typing it would."""
        self._put(self.inputs[key], value)
        self._changed(next(s for s in self.fields if s.key == key))()

    def _put(self, widget: QWidget, value: Any) -> None:
        if isinstance(widget, _Grid):
            for key, box in widget.boxes.items():
                box.setText(_shown_text(value[key]))
        elif isinstance(widget, QLineEdit):
            widget.setText(_shown_text(value))
        elif isinstance(widget, QPlainTextEdit):
            widget.setPlainText(_shown_text(value))
        elif isinstance(widget, QComboBox):
            widget.setCurrentIndex(max(0, widget.findData(value)))
        elif isinstance(widget, QCheckBox):
            widget.setChecked(bool(value))
        elif isinstance(widget, _PickerField | _ListField | Tiles | _Toggle):
            widget.put(value)

    def pick(self, key: str) -> None:
        """Run a picker field's chooser, as clicking it does."""
        widget = self.inputs[key]
        assert isinstance(widget, _PickerField)
        widget.pick()

    def run(self, step: object) -> tuple[bool, object]:
        """Run a field's steps as windows over the form (run_steps); a
        refusal is shown as the form's error."""
        answered, result = run_steps(step, self.p, self, self.ask, memory=self.memory)
        if isinstance(result, Refuse):
            self.refuse(f"{result.title}: {result.why}")
            return False, None
        if answered and isinstance(result, Picked):
            self.error.hide()
        return answered, result

    def _changed(self, spec: DialogField) -> Callable[..., None]:
        def changed(*_args: object) -> None:
            if spec.on_change is not None:
                spec.on_change(self.read(spec))
            if spec.fills is not None:
                current = form_spec.current_values(self._readable(), self.read)
                for key, value in spec.fills(current).items():
                    if key in self.inputs and key != spec.key:
                        self._fill(key, value)
            self._update_shown()

        return changed

    def _fill(self, key: str, value: Any) -> None:
        """Set a field another one suggests, without running its own
        fills."""
        widget = self.inputs[key]
        widget.blockSignals(True)
        try:
            self._put(widget, value)
        finally:
            widget.blockSignals(False)

    def _as_they_stand(self) -> dict[str, Any]:
        """The fields' values, leaving out the toggles: they change what
        is shown, not what is saved."""
        return form_spec.current_values(self._kept(), self.read)

    def _as_typed(self) -> dict[str, Any]:
        """What the kept fields' widgets hold, unparsed: a cleared number
        box differs from the 0 it opened with."""
        return {
            spec.key: self.read(spec) for spec in self._kept() if spec.kind != "info"
        }

    def _kept(self) -> list[DialogField]:
        return [spec for spec in self._readable() if spec.key in self.rows]

    def unsaved(self) -> bool:
        return self.cancels and self._as_typed() != self.opened_with

    def _readable(self) -> list[DialogField]:
        return [spec for spec in self.fields if spec.key in self.inputs]

    def _update_shown(self) -> None:
        if not self.rows:
            return
        current = form_spec.current_values(self._readable(), self.read)
        for spec in self.fields:
            if spec.key not in self.rows:
                continue  # a toggle, above the rows
            label, widget = self.rows[spec.key]
            visible = form_spec.shown(spec, current, self.added)
            if label.parentWidget() is not None:
                label.setVisible(visible)  # a roster has none
            widget.setVisible(visible)
            if visible and spec.live_hint is not None:
                hint = self.hints[spec.key]
                words = spec.live_hint(current)
                hint.setText(plain(words))
                hint.setVisible(bool(words))
            if visible and spec.live_info is not None:
                words = spec.live_info(current)
                self.info[spec.key].setText(
                    to_html(words, self.p) if spec.rich else plain(words)
                )
            if spec.live_label is not None:
                self._relabel(label, plain(spec.live_label(current)))
            if spec.live_options is not None and isinstance(
                combo := self.inputs.get(spec.key), QComboBox
            ):
                for words, value in spec.live_options(current):
                    combo.setItemText(combo.findData(value), plain(words))
        if self.has_sections:
            more = form_spec.addable(self.fields, current, self.added)
            self.add_section.setVisible(bool(more))
        self._mark_letters()
        self._retitle(current)
        if self.save_held:
            self._hold_save()
        if self.live is not None:
            words = self.live(current)
            self.live_line.setText(to_html(words, self.p))
            self.live_line.setVisible(bool(words))
        if self.picture is not None:
            drawn = self.picture(current)
            if drawn is not None:
                self.picture_label.setPixmap(
                    shields.pixmap(drawn, 96, self.p["accent"])
                )
            self.picture_label.setVisible(drawn is not None)
        if hasattr(self, "area"):
            # Fields shown as others are chosen (Lab Work's) need more room.
            self._size_window(grow=True)

    def cancel_first(self) -> None:
        """Make Cancel the default button, so Enter changes nothing
        (commands.Form's cancel_by_default)."""
        self.save.setDefault(False)
        self.save.setAutoDefault(False)
        self.cancel.setDefault(True)

    def hold_save(self) -> None:
        """Keep the save button off while `validate` refuses the values
        (commands.Form's hold_save)."""
        self.save_held = True
        self._update_shown()

    def _hold_save(self) -> None:
        """Save on only while `validate` allows the values as saving reads
        them; a value that doesn't read leaves it on, for Save to explain."""
        try:
            values = form_spec.result(self._readable(), self.read)
        except FieldError:
            allowed = True
        else:
            allowed = self.validate is None or self.validate(values) is None
        for button in (self.save, self.alternative):
            if button is not None:
                button.setEnabled(allowed)

    def follow_title(self, live_title: Callable[[dict[str, Any]], str] | None) -> None:
        """Retitle the form by what the values give (commands.Form's
        live_title) as they change; it opens on the title it was given."""
        self.live_title = live_title

    def _retitle(self, current: dict[str, Any]) -> None:
        if self.live_title is None:
            return
        title = plain(self.live_title(current))
        self.heading.setText(title)
        self.setWindowTitle(title)

    def show_preview(self) -> None:
        """Open the form's Preview of the values as they stand, as a
        window over it; nothing is saved."""
        assert self.preview is not None
        self.ask(preview_window(self.preview(self._as_they_stand()), self.p, self))

    def offer_alternative(self, label: str) -> None:
        """A second saving button called `label`, left of the form's own
        (commands.Form's `alternative`); Enter never presses it."""
        self.alternative = QPushButton(label)
        self.alternative.setObjectName("alternative")
        self.alternative.setAutoDefault(False)
        self.alternative.clicked.connect(
            lambda _checked=False: self.try_save(alternative=True)
        )
        self.buttons_row.insertWidget(
            self.buttons_row.indexOf(self.save), self.alternative
        )

    def try_save(self, *, alternative: bool = False) -> None:
        """Save if every field parses and `validate` allows it, else say
        what is wrong and stay; by the form's `alternative` button, the
        values say so (commands.ALTERNATIVE)."""
        try:
            values = form_spec.result(self._readable(), self.read)
        except FieldError as error:
            self.refuse(str(error))
            return
        problem = self.validate(values) if self.validate is not None else None
        if problem and self._said_live(values, problem):
            # The line above the buttons already gives the reason (Lab
            # Work's does): refuse without saying it twice.
            sounds.play("tock")
            self.error.hide()
            return
        if problem:
            self.refuse(problem)
            return
        if self.alternative is not None:
            values[ALTERNATIVE] = alternative
        self.values = values
        self.accept()

    def _said_live(self, values: dict[str, Any], problem: str) -> bool:
        """Whether the live line shows `problem` already."""
        return self.live is not None and plain(problem) in plain(self.live(values))


class _Grid(QWidget):
    """A "grid" field: a box for each caption, four to a row."""

    COLUMNS = 4

    def __init__(
        self,
        spec: DialogField,
        p: Palette,
        changed: Callable[..., None],
    ) -> None:
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(XS)
        values = spec.value
        assert isinstance(values, dict)
        self.boxes: dict[str, QLineEdit] = {}
        for at, (caption, key) in enumerate(spec.options):
            row, column = divmod(at, self.COLUMNS)
            box = QLineEdit(_shown_text(values[key]))
            box.setAccessibleName(f"{plain(spec.label)}, {caption}")
            box.textEdited.connect(changed)
            words = text(caption, p["label"], serif(HINT))
            words.setBuddy(box)
            grid.addWidget(words, row * 2, column)
            grid.addWidget(box, row * 2 + 1, column)
            self.boxes[key] = box
        self.setFocusProxy(next(iter(self.boxes.values())))


class _Held(QLabel):
    """A value the desktop shows but can't change (a picker field)."""

    def __init__(self, value: Any, shown: str, p: Palette) -> None:
        super().__init__(shown or "—")
        self.value = value
        self.setStyleSheet(
            own_sheet(f"color:{p['foreground']}; background:transparent")
        )
        self.setToolTip("This can't be changed here.")


def _words(words: str, colour: str, font: QFont) -> QLabel:
    """A label of `words` as they are, never read as rich text."""
    label = text(words, colour, font)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class _Roster(QWidget):
    """A "roster" field: each section's heading, and under it a row per
    person (mark, name, type, what is said of them), with Show at the
    right of those that have it; Show holds their id as the value and
    runs `shown` (which saves the form)."""

    def __init__(self, spec: DialogField, p: Palette, shown: Callable[[], None]):
        super().__init__()
        self.value: str | None = None
        self._shown = shown
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        given = spec.value if isinstance(spec.value, tuple) else ()
        sections = [s for s in given if isinstance(s, form_spec.RosterSection)]
        for at, section in enumerate(sections):
            if at:
                column.addSpacing(S)
            column.addWidget(
                _words(section.heading, p["label"], heading_font(LABEL, p, caps=True))
            )
            column.addWidget(self._rows(section.rows, p))

    def _rows(self, rows: tuple[form_spec.RosterRow, ...], p: Palette) -> QWidget:
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(S, 0, 0, 0)
        grid.setHorizontalSpacing(M)
        grid.setVerticalSpacing(XS)
        for at, row in enumerate(rows):
            ink = "text-error" if row.mark == PROBLEM_GLYPH else "text-warning"
            grid.addWidget(_words(row.mark, p[ink], serif(VALUE, symbols=True)), at, 0)
            grid.addWidget(_words(row.name, p["foreground"], serif(VALUE)), at, 1)
            said = QLabel(to_html(row.words, p))
            said.setTextFormat(Qt.TextFormat.RichText)
            said.setWordWrap(True)
            said.setFont(serif(VALUE))
            said.setStyleSheet(
                own_sheet(f"color:{p['foreground']}; background:transparent")
            )
            if row.type:
                kind = _words(row.type, p["label"], serif(VALUE, italic=True))
                grid.addWidget(kind, at, 2)
                grid.addWidget(said, at, 3)
            else:
                grid.addWidget(said, at, 2, 1, 2)
            if row.show:
                grid.addWidget(self._show(row, p), at, 4)
        grid.setColumnStretch(3, 1)
        return holder

    def _show(self, row: form_spec.RosterRow, p: Palette) -> QPushButton:
        link = QPushButton("Show")
        link.setObjectName("roster-show")
        link.setAccessibleName(f"Show {row.name}")
        link.setAutoDefault(False)
        link.setCursor(Qt.CursorShape.PointingHandCursor)
        link.setFont(serif(VALUE))
        link.setStyleSheet(
            f"QPushButton#roster-show {{ color:{p['foreground']}; border:none;"
            " background:transparent; padding:0; text-decoration:underline; }"
        )
        link.clicked.connect(lambda _checked=False, key=row.show: self._open(key))
        return link

    def _open(self, key: str) -> None:
        self.value = key
        self._shown()


class _Toggle(QWidget):
    """A "toggle" field: a FILTER pill (`pill`) above the form's fields,
    lit while it is on."""

    def __init__(self, spec: DialogField, p: Palette, changed: Callable[[], None]):
        super().__init__()
        self.p, self.changed = p, changed
        self.value = bool(spec.value)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.button = pill(
            FILTER,
            plain(spec.label),
            p["label"],
            p,
            on_click=self._flip,
            chosen=self.value,
        )
        row.addWidget(self.button)

    def put(self, value: Any) -> None:
        self.value = bool(value)
        light_chip(self.button, self.value, self.p["label"], self.p)

    def _flip(self) -> None:
        self.put(not self.value)
        self.changed()


class _PickerField(QWidget):
    """A picker field: a button showing the value, which runs the field's
    chooser, and Clear when the field may be blank."""

    def __init__(self, spec: DialogField, form: FieldsDialog) -> None:
        super().__init__()
        self.spec, self.form = spec, form
        self.value: Any = form_spec.picker_value(spec, spec.value)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.button = PickerButton()
        self.button.clicked.connect(lambda _checked=False: self.pick())
        row.addWidget(self.button, 1)
        self.clear = QPushButton("Clear")
        self.clear.clicked.connect(lambda _checked=False: self._set(None))
        self.clear.setVisible(spec.allow_blank)
        row.addWidget(self.clear)
        self._show()

    def _show(self) -> None:
        if self.value is None:
            words = plain(self.spec.placeholder) or "(choose…)"
        elif self.spec.display is not None:
            words = plain(self.spec.display(self.value))
        else:
            words = _shown_text(self.value)
        self.button.setText(words)
        self.button.setToolTip(words)
        self.clear.setEnabled(self.value is not None)

    def pick(self) -> None:
        values = form_spec.current_values(self.form._readable(), self.form.read)
        step = form_spec.first_choice(self.spec, self.value, values)
        answered, result = self.form.run(step)
        if answered and isinstance(result, Picked):
            self._set(result.value)

    def put(self, value: Any) -> None:
        self.value = form_spec.picker_value(self.spec, value)
        self._show()

    def _set(self, value: Any) -> None:
        self.put(value)
        self.form._changed(self.spec)()


#: How wide a list asked to show many rows is drawn.
LONG_LIST_WIDTH = 900


class _StretchedList(QListWidget):
    """A list as tall as all its rows, each wrapped to its width: it never
    scrolls by itself, so only the form round it does. `grown` is told when
    it is shown. A resize only refits the list: a window grown from here can
    be shrunk by its screen, which resizes the list again, without end."""

    def __init__(self, grown: Callable[[], None]) -> None:
        super().__init__()
        self.grown = grown
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        off = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        self.setHorizontalScrollBarPolicy(off)
        self.setVerticalScrollBarPolicy(off)

    def fit(self) -> None:
        self.doItemsLayout()
        rows = sum(max(22, self.sizeHintForRow(r)) for r in range(self.count()))
        height = rows + 2 * self.frameWidth() + 4
        if height != self.height() or height != self.minimumHeight():
            self.setFixedHeight(height)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.fit()
        self.grown()


class _ListField(QWidget):
    """A picker field holding a small list: its entries, with Add, Edit
    and Delete for the one chosen (each entry's steps as windows)."""

    def __init__(
        self, spec: DialogField, editor: ListEditor, form: FieldsDialog
    ) -> None:
        super().__init__()
        self.spec, self.editor, self.form = spec, editor, form
        self.value: list[Any] = list(spec.value) if isinstance(spec.value, list) else []
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(XS)
        self.list = _StretchedList(self._grown)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        if spec.rows > 6:
            self.list.setMinimumWidth(LONG_LIST_WIDTH)
        self.list.itemDoubleClicked.connect(lambda _item: self.edit())
        self.list.currentRowChanged.connect(lambda _row: self._enable())
        self.rows = TitledRows(self.list, form.p)
        self.list.setItemDelegate(self.rows)
        table_style(self.list, form.p)
        column.addWidget(self.list)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self.buttons: dict[str, QPushButton] = {}
        for words, act in (
            ("Add", self.add),
            ("Edit", self.edit),
            ("Delete", self.delete),
        ):
            button = QPushButton(words)
            button.clicked.connect(lambda _checked=False, act=act: act())
            row.addWidget(button)
            self.buttons[words] = button
        row.addStretch(1)
        column.addLayout(row)
        self._show()

    def _show(self, chosen: int | None = None) -> None:
        self.list.clear()
        shown = [plain(self.editor.row(item)) for item in self.value]
        self.rows.measure(shown)
        self.list.addItems(shown)
        for row, words in enumerate(shown):
            self.list.item(row).setToolTip(words)
        if not self.value:
            self.list.addItem("(none)")
            self.list.item(0).setFlags(Qt.ItemFlag.NoItemFlags)
        elif chosen is not None:
            self.list.setCurrentRow(min(chosen, len(self.value) - 1))
        self.list.fit()
        self._grown()
        self._enable()

    def _grown(self) -> None:
        _settle(self)
        self.form.refit()

    def _chosen(self) -> int | None:
        row = self.list.currentRow()
        if 0 <= row < len(self.value):
            return row
        return 0 if len(self.value) == 1 else None

    def _enable(self) -> None:
        some = self._chosen() is not None
        self.buttons["Edit"].setEnabled(some)
        self.buttons["Delete"].setEnabled(some)

    def choose(self, row: int) -> None:
        self.list.setCurrentRow(row)

    def _entry(self, item: Any) -> Any:
        if self.editor.entry_given_values is None:
            return self.editor.entry(item)
        return form_spec.list_entry(self.editor, item, self.form._as_they_stand())

    def add(self) -> None:
        answered, result = self.form.run(self._entry(None))
        if answered and isinstance(result, Picked):
            self._set([*self.value, result.value], len(self.value))

    def edit(self) -> None:
        row = self._chosen()
        if row is None:
            return
        answered, result = self.form.run(self._entry(self.value[row]))
        if answered and isinstance(result, Picked):
            items = list(self.value)
            items[row] = result.value
            self._set(items, row)

    def delete(self) -> None:
        row = self._chosen()
        if row is None:
            return
        items = list(self.value)
        del items[row]
        self._set(items, row)

    def put(self, value: Any) -> None:
        self.value = list(value or [])
        self._show()

    def _set(self, items: list[Any], chosen: int | None) -> None:
        self.value = items
        self._show(chosen)
        self.form._changed(self.spec)()


#: The button under a picker's preview that reads an entry in full.
READ_IN_FULL = "Read in full"

#: The keys the search box hands to the list.
_LIST_KEYS = (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown)


class ChooseDialog(FormWindow):
    """A searchable list of `choices`, with the highlighted one's details
    beside it, and Read in full under them for an entry that can be read
    (Choice.read); `chosen` holds the value picked, after exec() returns
    Accepted (a double-click picks too). `memory` is the main window's
    memory of pickers' filters, handed down by whoever opens the picker;
    without it nothing is remembered."""

    def __init__(
        self,
        title: str,
        choices: list[Choice],
        p: Palette,
        parent: QWidget | None = None,
        *,
        empty: str = "",
        others: Callable[[], list[Choice]] | None = None,
        step: Choose | None = None,
        memory: PickerMemory | None = None,
        ask: Ask | None = None,
    ) -> None:
        super().__init__(title, p, "Choose", parent)
        if ask is not None:
            self.ask = ask
        self.batch = step.batch if step is not None else None
        self._ticks: list[tuple[int, Any]] = []
        #: The entries Show everything adds, worked out once.
        self.not_offered = others() if others is not None else []
        self.filters = bar(step, choices, self.not_offered) if step is not None else ()
        if step is not None:
            # In the step's order: under its headings, or A-Z (in_headings).
            order = in_headings(step, choices, filters=self.filters)
            choices = [choices[i] for i in order]
        self.offered = choices
        self.choices = choices
        #: The positions in `choices` of Show everything's entries.
        self._extra: set[int] = set()
        self.chosen: Any = None
        #: The Choose drawn, for its filters and recent entries.
        self.step = step
        self.recent = step.recent() if step is not None and step.recent else []
        #: The step's empty sentence, for a list with nothing to offer.
        self.empty_words = plain(empty)
        #: Search, the count, the step's filters and Clear filters.
        self.bar = self._make_bar(step, choices)
        self.search = self.bar.search
        self.column.addWidget(self.bar)
        #: Lists the entries not offered too, each marked with why; only
        #: for a list that has any.
        self.everything = QCheckBox("Show everything")
        self.everything.setToolTip(
            "Also list what isn't offered here (from books not in play, or "
            "what the rules say can't be taken), marked with why. F3 ticks or "
            "clears it."
        )
        self.everything.toggled.connect(self._list_everything)
        #: Whether the list has Show everything (which nothing matching
        #: names): only when it would add something.
        self.has_others = bool(self.not_offered)
        self.everything.setVisible(self.has_others)
        self.bar.add_to_row(self.everything)
        self.list = self._make_list()
        details = self._make_details(p)
        split = QSplitter()
        split.addWidget(self.list)
        split.addWidget(details)
        split.setSizes([360, 320])
        # A catalog picker always shows its entry's details; another only
        # when some choice has any.
        catalog = step is not None and step.kind is PickerKind.CATALOG
        if not catalog and not any(choice.detail for choice in choices):
            details.hide()
        self.column.addWidget(split, 1)
        self.empty = text(plain(empty), p["dim"], serif(VALUE, italic=True))
        self.column.addWidget(self.empty)
        self.list.currentRowChanged.connect(self._show)
        self._picker_controls()
        self.save.clicked.connect(self.try_save)
        self.finish()
        self._list_first(step, choices, memory)
        self.resize(PICKER_WIDTH, PICKER_HEIGHT)
        # Typing starts at once: the search box, not the title bar's button.
        self.search.setFocus()
        self.search.installEventFilter(self)

    def _picker_controls(self) -> None:
        if self.batch is None:
            self.list.itemDoubleClicked.connect(lambda _item: self.try_save())
            return
        self._batch_summary = QLabel()
        self._batch_summary.setFont(serif(VALUE))
        self._batch_summary.setTextFormat(Qt.TextFormat.RichText)
        self._batch_summary.setWordWrap(True)
        self._batch_summary.setAlignment(Qt.AlignmentFlag.AlignTop)
        foot = QScrollArea()
        foot.setWidgetResizable(True)
        foot.setWidget(self._batch_summary)
        foot.setFixedHeight(111)
        self.column.addWidget(foot)
        self.list.itemChanged.connect(self._tick)
        self._show_batch()

    def _show_batch(self) -> None:
        assert self.batch is not None
        preview = self.batch.preview(self._picked_values())
        words = (
            f"[$text-error]{preview.why}[/]" if isinstance(preview, Refuse) else preview
        )
        self._batch_summary.setText(to_html(words, self.p))
        self.save.setText(f"Add {len(self._ticks)}")
        self.save.setEnabled(bool(self._ticks) and not isinstance(preview, Refuse))
        self._show_repeat(self._highlighted())

    def _picked_values(self) -> list[Any]:
        return [value for _, value in self._ticks]

    def _ticked(self, choice: Choice) -> bool:
        return any(key == id(choice) for key, _ in self._ticks)

    def _tick(self, item: QListWidgetItem) -> None:
        choice = self._choice_at(item)
        if self.batch is None or choice is None:
            return
        checked = item.checkState() == Qt.CheckState.Checked
        if checked == self._ticked(choice):
            return
        if checked:
            if not self._prepare_tick(choice):
                with QSignalBlocker(self.list):
                    item.setCheckState(Qt.CheckState.Unchecked)
        else:
            self.error.hide()
            self._ticks = [
                (key, value) for key, value in self._ticks if key != id(choice)
            ]
        self._show_batch()

    def _prepare_tick(self, choice: Choice) -> bool:
        assert self.batch is not None
        self.error.hide()
        outcome = drive(
            self.batch.prepare(choice.value, self._picked_values()),
            lambda step: ask_question(step, self.p, self, self.ask, memory=self.memory),
        )
        if isinstance(outcome, Finished) and isinstance(outcome.end, Picked):
            self._ticks.append((id(choice), outcome.end.value))
            return True
        if isinstance(outcome, Refuse):
            self.refuse(outcome.why)
        return False

    def _repeat_tick(self) -> None:
        if (choice := self._highlighted()) is not None and self._prepare_tick(choice):
            self._show_batch()

    def _show_repeat(self, choice: Choice | None) -> None:
        if self.batch is not None:
            self.repeat.setVisible(
                choice is not None
                and self._ticked(choice)
                and self.batch.repeatable(choice.value)
            )

    def _list_first(
        self, step: Choose | None, choices: list[Choice], memory: PickerMemory | None
    ) -> None:
        """List the entries on opening, under the filters this picker had
        last (the window's `memory`) with what the step starts on over
        them (Choose.starts_on), or none."""
        #: The window's memory of each picker's filters, which this one
        #: opens with and keeps its own in under its id
        #: (filter_state.PickerMemory); none for a picker that declares no id.
        self.memory = memory if step is not None and step.picker else None
        #: The filters as last remembered: the memory is written only when
        #: they change from these, so opening a picker that offers less of
        #: its catalog (a value let go) forgets nothing.
        self._had: dict[str, Any] = {}
        starts_on = step.starts_on if step is not None else {}
        if step is not None and (self.memory is not None or starts_on):
            kept = self.memory.get(step.picker) if self.memory is not None else None
            if starts_on:
                kept = {**(kept if isinstance(kept, dict) else {}), **starts_on}
            had = restored(self.filters, kept, choices, self.not_offered)
            # A value only Show everything offers waits for it
            # (filter_state.Waiting).
            self._had = self.bar.waits.open(had, choices)
            # Choosing them lists the entries (refilter).
            self.bar.choose(self._had)
        else:
            self.refilter("")

    def _make_bar(self, step: Choose | None, choices: list[Choice]) -> FilterBar:
        """The filter bar, its search box prompting with what is listed,
        with a button that empties it."""
        filters = FilterBar(
            self.filters, choices, self.p, lambda: self.refilter(self.search.text())
        )
        filters.search.setPlaceholderText(
            search_prompt(step.things, step.search_hint) if step else search_prompt()
        )
        filters.search.setClearButtonEnabled(True)
        # Pressed comes before the filters clear: a value waiting for Show
        # everything is let go of too.
        filters.clear.pressed.connect(self._let_go_of_waiting)
        return filters

    def _let_go_of_waiting(self) -> None:
        """Forget the values waiting for Show everything, here and in the
        window's memory (Clear filters)."""
        names = self.bar.waits.let_go()
        if names and self.memory is not None and self.step is not None:
            picker = self.step.picker
            self.memory[picker] = remembered(
                self.memory.get(picker), dict.fromkeys(names), names
            )

    def _make_details(self, p: Palette) -> QWidget:
        """The highlighted entry's details beside the list (`details`),
        scrolling, with Read in full under them."""
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.RichText)
        self.details.setWordWrap(True)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.details)
        #: Under the preview, for a list with an entry to read (a long
        #: catalog entry): on while such an entry is highlighted.
        self.read_button = edit_button(READ_IN_FULL, p, self.read_in_full, "lab_text")
        self.read_button.setEnabled(False)
        details = QWidget()
        beside = QVBoxLayout(details)
        # A gutter between the list's scroll bar and the preview's text.
        beside.setContentsMargins(M, 0, 0, 0)
        beside.addWidget(scroll, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(self.read_button)
        if self.batch is not None:
            self.repeat = edit_button("Tick another copy", p, self._repeat_tick, "add")
            self.repeat.hide()
            buttons.addWidget(self.repeat)
        buttons.addStretch(1)
        beside.addLayout(buttons)
        return details

    def _make_list(self) -> QListWidget:
        """The list of choices: one line a row, a row too long for it
        ending in "…" (its tooltip has the whole), each a gutter (M) short
        of the scroll bar, and never a sideways scroll bar."""
        listed = QListWidget()
        # Only the right: the rest of a row's padding is the theme's.
        listed.setStyleSheet(f"QListWidget::item {{ padding-right: {M}px; }}")
        listed.setFont(serif(VALUE))
        listed.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        listed.setTextElideMode(Qt.TextElideMode.ElideRight)
        listed.setWordWrap(False)
        listed.viewport().installEventFilter(self)
        return listed

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Up, Down, PgUp and PgDn typed in the search box move the list,
        so the keyboard chooses without leaving the box (with Shift or
        Ctrl held they stay the box's own)."""
        if (
            watched is self.search
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and event.key() in _LIST_KEYS
            and event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            == Qt.KeyboardModifier.NoModifier
        ):
            QApplication.sendEvent(self.list, event)
            return True
        if watched is self.list.viewport() and event.type() == QEvent.Type.Resize:
            self._tip_long_rows()
        return super().eventFilter(watched, event)

    def _tip_long_rows(self) -> None:
        """Give each row too long for the list its whole text as a tooltip
        (the list ends it in "…"); a row that fits has none."""
        # Each side loses the row's padding (the theme's XS on the left,
        # the gutter M on the right) and the style's text margin, and a
        # chosen row its left border (within another XS); a row with a tick
        # box loses the box and its margin too.
        style = self.list.style()
        margin = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin) + 1
        room = (
            self.list.viewport().width()
            - 2 * (self.list.spacing() + margin)
            - 2 * XS
            - M
        )
        if self.batch is not None:
            room -= style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth) + margin
        for row in range(self.list.count()):
            item = self.list.item(row)
            font = item.data(Qt.ItemDataRole.FontRole) or self.list.font()
            wide = QFontMetrics(font).horizontalAdvance(item.text())
            item.setToolTip(item.text() if wide > room else "")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """F3 ticks or clears Show everything, as in every picker."""
        if event.key() == Qt.Key.Key_F3 and self.everything.isVisibleTo(self):
            self.everything.toggle()
            return
        super().keyPressEvent(event)

    def _list_everything(self, on: bool) -> None:
        self.choices = [*self.offered, *(self.not_offered if on else [])]
        self._extra = set()
        if self.step is not None:
            every = self.choices
            order = in_headings(
                self.step, every, len(self.offered), filters=self.filters
            )
            self.choices = [every[i] for i in order]
            self._extra = {at for at, i in enumerate(order) if i >= len(self.offered)}
        self.bar.show_everything(on, self.choices)

    def refilter(self, words: str) -> None:
        """List the choices whose label or search words have every word
        typed and that every filter lets through, under their headings,
        those whose name has the words first (name_first); with nothing
        typed or chosen, the recent ones first."""
        wanted = words.lower().split()
        chosen = self.bar.wanted()
        kept = self.bar.waits.kept(chosen, self.bar.shown())
        if self.memory is not None and self.step is not None and chosen != self._had:
            self._had = chosen
            picker = self.step.picker
            self.memory[picker] = remembered(self.memory.get(picker), chosen, kept)
        narrowed = bool(wanted) or self.bar.narrowed()
        self.read_button.setVisible(any(choice.read for choice in self.choices))
        self.list.clear()
        listed: list[tuple[str, Choice, int]] = []
        if not narrowed:
            listed += [(RECENT, choice, -1 - i) for i, choice in enumerate(self.recent)]
        for index, choice in enumerate(self.choices):
            haystack = f"{plain(choice.label)} {choice.search}"
            typed = choice.action or has_words(haystack, words)
            if typed and passes(choice, chosen, self.filters):
                under = (
                    heading(self.step, choice, index not in self._extra)
                    if self.step is not None
                    else ""
                )
                listed.append((under, choice, index))
        if wanted:
            # What is typed is in no recent entry's list (narrowed).
            order = name_first(
                [choice for _, choice, _ in listed],
                wanted,
                [under for under, _, _ in listed],
            )
            listed = [listed[i] for i in order]
        heading_now = ""
        for under, choice, index in listed:
            if heading_now == RECENT and under != RECENT:
                self._add_rule()
            if under and under != heading_now:
                head = QListWidgetItem(under)
                head.setFlags(Qt.ItemFlag.NoItemFlags)
                head.setFont(serif(VALUE, bold=True, caps=True))
                head.setForeground(QColor(self.p["heading"]))
                self.list.addItem(head)
            heading_now = under
            item = QListWidgetItem(plain(choice.label))
            item.setData(Qt.ItemDataRole.UserRole, index)
            if self.batch is not None and index not in self._extra:
                item.setCheckState(
                    Qt.CheckState.Checked
                    if self._ticked(choice)
                    else Qt.CheckState.Unchecked
                )
            if choice.action:
                font = QFont(self.list.font())
                font.setItalic(True)
                item.setFont(font)
            self.list.addItem(item)
        self._tip_long_rows()
        self.bar.show_count(
            counted([choice for _, choice, index in listed if index >= 0]),
            counted(self.choices),
        )
        # With nothing at all to offer, typing can't help: its own sentence.
        entries = bool(self.choices or self.not_offered or self.recent)
        said = nothing_listed(
            listed=len(listed),
            records=counted([choice for _, choice, _ in listed]),
            narrowed=narrowed and entries,
            can_show_more=self.has_others and not self.everything.isChecked(),
            filtered=self.bar.narrowed(),
            own=self.empty_words,
            problem=filter_problem(self.filters, chosen),
        )
        self.empty.setText(said)
        self.empty.setVisible(bool(said))
        if listed:
            self.list.setCurrentRow(self._first_entry())

    def _add_rule(self) -> None:
        """A thin line across the list, which nothing can choose: after
        the recent entries, so what follows (an action, a list with no
        headings) doesn't read as recent too."""
        item = QListWidgetItem()
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setSizeHint(QSize(0, 2 * XS + 1))
        self.list.addItem(item)
        holder = QWidget()
        around = QVBoxLayout(holder)
        # No margin above or below: the style sheet's row padding already
        # takes most of the row, and the line is centred in what is left.
        around.setContentsMargins(XS, 0, XS, 0)
        around.addWidget(rule(self.p), 0, Qt.AlignmentFlag.AlignVCenter)
        self.list.setItemWidget(item, holder)

    def _first_entry(self) -> int:
        """The row of the first record listed (not a heading), or of the
        first action when no record is."""
        rows = [
            row
            for row in range(self.list.count())
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) is not None
        ]
        records = [
            row
            for row in rows
            if not (choice := self._choice_at(self.list.item(row))) or not choice.action
        ]
        return (records or rows)[0]

    def _choice_at(self, item: QListWidgetItem) -> Choice | None:
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None:
            return None
        return self.recent[-1 - index] if index < 0 else self.choices[index]

    def shown(self) -> list[str]:
        """The labels listed now (headings left out)."""
        return [
            self.list.item(i).text()
            for i in range(self.list.count())
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) is not None
        ]

    def _highlighted(self) -> Choice | None:
        item = self.list.currentItem()
        return self._choice_at(item) if item is not None else None

    def _show(self, row: int) -> None:
        item = self.list.item(row)
        choice = self._choice_at(item) if item is not None else None
        self.details.setText(to_html(choice.detail, self.p) if choice else "")
        self.read_button.setEnabled(choice is not None and choice.read is not None)
        self._show_repeat(choice)

    def read_in_full(self) -> None:
        """The highlighted entry's page, in the window a shown Handout
        opens in, over the picker; closing it leaves the list as it was."""
        choice = self._highlighted()
        if choice is not None and choice.read is not None:
            copy_window(choice.read(), self.p, self).exec()

    def choose(self, label: str) -> None:
        """Highlight the (first) listed entry called `label`."""
        rows = [
            row
            for row in range(self.list.count())
            if self.list.item(row).data(Qt.ItemDataRole.UserRole) is not None
        ]
        self.list.setCurrentRow(rows[self.shown().index(label)])

    def try_save(self) -> None:
        if self.batch is not None:
            if self.save.isEnabled():
                self.chosen = self._picked_values()
                self.accept()
            return
        choice = self._highlighted()
        if choice is None:
            self.refuse("Choose one first.")
            return
        self.chosen = choice.value
        self.accept()


def _menu_words(text: str) -> str:
    """`text` as a menu entry shows it: an & doubled, or Qt takes it for a
    shortcut."""
    return plain(text).replace("&", "&&")


class MenuDrop(QDialog):
    """A menu (a Choose of kind commands.PickerKind.MENU): its few entries
    drop from `anchor`, the button that asks it (at the pointer when it
    isn't on show), headed by the Choose's title, each entry's detail its
    tooltip. exec() returns Accepted once an entry is picked, `chosen`
    then holding its value; clicking away cancels. The dialog itself is
    never shown: it stands in for the menu wherever a step's window is
    asked (MainWindow.ask), as the other steps' windows do."""

    def __init__(
        self,
        title: str,
        choices: list[Choice],
        anchor: QAbstractButton | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(plain(title))
        self.choices = choices
        self.chosen: Any = None
        #: The button the menu drops from.
        self.anchor = anchor
        self.menu = QMenu(self)
        self.menu.setToolTipsVisible(True)
        # A section's words are drawn or not as the style likes, and the
        # app's draws a bare rule: the question heads it as an entry that
        # can't be picked.
        heading = self.menu.addAction(_menu_words(title))
        heading.setEnabled(False)
        self.menu.addSeparator()
        for choice in choices:
            action = self.menu.addAction(_menu_words(choice.label))
            action.setToolTip(plain(choice.detail))
            action.triggered.connect(
                lambda _checked=False, value=choice.value: self._pick(value)
            )

    def entries(self) -> list[str]:
        """The entries' labels, as listed."""
        return [plain(choice.label) for choice in self.choices]

    def choose(self, label: str) -> None:
        """Pick the entry called `label`, as clicking it does."""
        self._pick(self.choices[self.entries().index(label)].value)

    def _pick(self, value: Any) -> None:
        self.chosen = value
        self.setResult(QDialog.DialogCode.Accepted)

    def exec(self) -> int:
        self.setResult(QDialog.DialogCode.Rejected)
        anchor = self.anchor
        if anchor is not None and shiboken6.isValid(anchor) and anchor.isVisible():
            self.menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        else:
            self.menu.exec(QCursor.pos())
        # Never shown, so never closed: let go of it and its menu, as
        # Window.exec does.
        self.deleteLater()
        return self.result()


def anchor_button(parent: QWidget | None, anchor: str) -> QAbstractButton | None:
    """The button in `parent`'s window marked with a menu's `anchor`
    (widgets.set_anchor), never one that only has the same words: of
    several (Open Handouts and Manage's Handouts), the one with the focus,
    which a click or a key on it gives, else the one under the pointer,
    else the first on show, else the first; None when there is none."""
    window = parent.window() if parent is not None else QApplication.activeWindow()
    if window is None or not anchor:
        return None
    found = [
        button
        for button in window.findChildren(QAbstractButton)
        if button.property(ANCHOR) == anchor
    ]
    focused = window.focusWidget()
    ranked = sorted(
        found,
        key=lambda b: (b is not focused, not b.underMouse(), not b.isVisibleTo(window)),
    )
    return ranked[0] if ranked else None


class CardsDialog(FormWindow):
    """A form's check fields as `cards` (commands.FormCard) beside an
    inspector: each card's switch sets its field, and clicking a card shows
    it in the inspector, with a switch of its own. `values` holds what it
    saved, after exec() returns Accepted, as FieldsDialog's does."""

    def __init__(
        self,
        title: str,
        fields: list[DialogField],
        cards: list[FormCard],
        lead: str,
        p: Palette,
        parent: QWidget | None = None,
        *,
        save_label: str = "Save",
        cancel_label: str = "Cancel",
        ask: Ask | None = None,
    ) -> None:
        super().__init__(title, p, save_label, parent)
        self.cancel.setText(cancel_label)
        if ask is not None:
            self.ask = ask
        self.values: dict[str, Any] = {f.key: bool(f.value) for f in fields}
        self.opened_with = dict(self.values)
        #: The card in the inspector, by its title.
        self.chosen = ""
        self.switches: dict[str, ToggleSwitch] = {}
        self.cards = {card.title: self._card(card) for card in cards}
        self.column.addWidget(
            text(lead, p["label"], serif(LABEL, italic=True), wrap=True)
        )
        self.inspector = Inspector(p)
        self.inspector.setFixedWidth(400)
        # A character with many interests scrolls them, beside the inspector.
        listed = QWidget()
        grid = QVBoxLayout(listed)
        grid.setContentsMargins(0, 0, S, 0)
        grid.addWidget(card_grid(list(self.cards.values()), 2))
        grid.addStretch(1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(listed)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Tab goes to the cards, not the box round them.
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        body = QHBoxLayout()
        body.setSpacing(M)
        body.addWidget(area, 1)
        body.addWidget(self.inspector)
        self.column.addLayout(body, 1)
        self.save.clicked.connect(self.accept)
        self.finish()
        self.resize(WIDEST_WINDOW + 100, TALLEST_WINDOW)
        self.choose(cards[0])

    def unsaved(self) -> bool:
        return self.values != self.opened_with

    def _on(self, card: FormCard) -> bool:
        """Whether `card` shows as on: a card that isn't usable never does,
        though its field keeps its value."""
        return card.usable and self.values.get(card.key, True)

    def _switch(self, card: FormCard) -> QWidget:
        """`card`'s switch, or the words that stand for one on a card that
        can't change."""
        if card.fixed:
            return text(card.fixed, self.p["label"], serif(HINT, italic=True))
        switch = ToggleSwitch(self._on(card), self.p, lambda: self._toggle(card))
        switch.setEnabled(card.usable)
        return switch

    def _card(self, card: FormCard) -> ClickableCard:
        p = self.p
        drawn = ClickableCard(
            p, pad=8, edge=p["text-success"] if self._on(card) else p["dim"]
        )
        drawn.column.setSpacing(XS)
        top = QHBoxLayout()
        top.addWidget(text(card.title, p["foreground"], serif(VALUE, bold=True)), 1)
        switch = self._switch(card)
        if isinstance(switch, ToggleSwitch):
            self.switches[card.title] = switch
        top.addWidget(switch)
        drawn.column.addLayout(top)
        drawn.column.addWidget(
            text(card.summary, p["foreground"], serif(HINT), wrap=True)
        )
        drawn.column.addWidget(
            text(card.count, p["label"], serif(HINT, italic=True), wrap=True)
        )
        drawn.column.addStretch(1)
        # Tab stops at a card, a click doesn't: after a click Enter still
        # presses Save, not the card again.
        drawn.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        drawn.clicked = lambda: self._clicked(card, drawn)
        if not self._on(card):
            self._shade(drawn, False)
        return drawn

    def _clicked(self, card: FormCard, drawn: ClickableCard) -> None:
        """Choose `card`; a click on it also takes the focus off any other
        card Tab reached, so Enter presses Save rather than choosing that
        one again. Enter or Space on a card is pressed on the card that
        holds the focus, so it stays there."""
        held = QApplication.focusWidget()
        if held is not None and held is not drawn and held in self.cards.values():
            held.clearFocus()
        self.choose(card)

    def _shade(self, drawn: ClickableCard, on: bool) -> None:
        """A card off is faded in place of the lift's shadow: a card has
        one effect."""
        if on:
            lift(drawn, self.p)
            return
        faded = QGraphicsOpacityEffect(drawn)
        faded.setOpacity(0.5)
        drawn.setGraphicsEffect(faded)

    def _toggle(self, card: FormCard) -> None:
        """Flip `card`'s field, and both of its switches to match."""
        self.values[card.key] = not self.values[card.key]
        on = self._on(card)
        drawn = self.cards[card.title]
        drawn.set_edge(self.p["text-success" if on else "dim"])
        self._shade(drawn, on)
        self.switches[card.title].setChecked(on)
        action = self.inspector.action
        if self.chosen == card.title and isinstance(action, ToggleSwitch):
            action.setChecked(on)

    def choose(self, card: FormCard) -> None:
        """Show `card` in the inspector and outline it."""
        self.chosen = card.title
        for title, drawn in self.cards.items():
            drawn.set_chosen(title == card.title)
        self.inspector.show_item(
            card.title, card.count, card.detail, None, self._switch(card)
        )


#: The lines of a question or notice beyond which it scrolls, so a long
#: one (what a pack adds) leaves its buttons on the screen.
LONG_WORDS_LINES = 30
#: How tall a scrolling question or notice is drawn.
LONG_WORDS_HEIGHT = 520


def _scrolled_if_long(label: QLabel, words: str) -> QWidget:
    """`label`, inside a scrolling area if `words` run long."""
    if words.count("\n") <= LONG_WORDS_LINES:
        return label
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(label)
    area.setMinimumHeight(LONG_WORDS_HEIGHT)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return area


#: How wide a yes-or-no question's window is.
CONFIRM_WIDTH = NARROW


class ConfirmDialog(FormWindow):
    """A yes-or-no question; Accepted means yes. With `other_labels`, more
    answers, each on its own button between Cancel and Yes (the main
    answer on the right, as on every window): taking one accepts too,
    and `chosen_other` says which (its place among them). Enter takes
    Cancel, or the answer at `default_index` among `answer_buttons()`
    when there is one (commands.Confirm.default_index). Being a window,
    not a menu, a click elsewhere doesn't answer it."""

    controls = (CLOSE,)

    def __init__(
        self,
        question: str,
        p: Palette,
        parent: QWidget | None = None,
        *,
        yes_label: str = "Delete",
        title: str = "",
        other_labels: Sequence[str] = (),
        default_index: int | None = None,
    ) -> None:
        super().__init__(title or "Are you sure?", p, yes_label, parent)
        words = QLabel(to_html(question, p))
        words.setTextFormat(Qt.TextFormat.RichText)
        words.setWordWrap(True)
        words.setFont(serif(VALUE))
        self.question = plain(question)
        self.column.addWidget(_scrolled_if_long(words, question), 1)
        self.save.clicked.connect(self.accept)
        # No by default.
        self.save.setDefault(False)
        self.cancel.setDefault(True)
        self.finish()
        #: Which of the other answers was taken (None: Yes, or none).
        self.chosen_other: int | None = None
        #: The other answers' buttons, in order before Yes (none: a plain
        #: yes-or-no question).
        self.others: list[QPushButton] = []
        for index, label in enumerate(other_labels):
            button = QPushButton(label)
            button.setObjectName("other-answer")
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda _checked=False, index=index: self._take_other(index)
            )
            # Between Cancel and Yes: the main answer stays on the right.
            self.buttons_row.insertWidget(self.buttons_row.indexOf(self.save), button)
            self.others.append(button)
        # The question's safe answer, when it names one, takes Enter in
        # Cancel's place (commands.Confirm.default_index); Escape stays
        # Cancel.
        if default_index is not None:
            safe = self.answer_buttons()[default_index]
            self.cancel.setDefault(False)
            self.cancel.setAutoDefault(False)
            safe.setAutoDefault(True)
            safe.setDefault(True)
            safe.setFocus()
        # Wide enough for every answer, and tall enough for every line of
        # the question at that width: a wrapped question doesn't make its
        # window grow by itself.
        outer = self.layout()
        margins = outer.contentsMargins() if outer is not None else None
        sides = margins.left() + margins.right() if margins is not None else 0
        wide = max(CONFIRM_WIDTH, self.buttons_row.sizeHint().width() + sides)
        tall = outer.totalHeightForWidth(wide) if outer is not None else 0
        self.resize(wide, max(200, tall))

    def answer_buttons(self) -> list[QPushButton]:
        """Yes's button, then the other answers'."""
        return [self.save, *self.others]

    def answers(self) -> list[str]:
        """Every answer's words, in order."""
        return [button.text() for button in self.answer_buttons()]

    def _take_other(self, index: int) -> None:
        self.chosen_other = index
        self.accept()


#: The longest notice title kept on one line.
NOTICE_TITLE_WIDTH = 32


def notice_title(title: str) -> str:
    """A notice's title as it is set: one longer than NOTICE_TITLE_WIDTH
    breaks after its action ("Next Siege Event:" over "The Siege of Burg
    Falkenstein")."""
    action, colon, rest = title.partition(": ")
    if not colon or len(title) <= NOTICE_TITLE_WIDTH:
        return title
    return f"{action}:\n{rest}"


def _fit_heading(heading: QLabel, room: int) -> None:
    """Keep `heading` from widening its window past `room`. Its width is
    the column's, not its own hint (a wrapped label's hint is a guess at a
    pleasing line, which another system's fonts can set wider than the
    room); and a word (or an unwrapped line) wider than the room steps the
    heading's size down until the label's own least width fits, so nothing
    is cut off. Measured by the label, not the font, since it rounds up.
    A wrapped heading is then kept as tall as its lines at the room's
    width: its one-line hint would cut the second line off."""
    heading.setSizePolicy(
        QSizePolicy.Policy.Ignored, heading.sizePolicy().verticalPolicy()
    )
    font = heading.font()
    while heading.minimumSizeHint().width() > room and font.pointSizeF() > 1:
        font.setPointSizeF(font.pointSizeF() - 0.5)
        heading.setFont(font)
    if heading.wordWrap():
        heading.setMinimumHeight(heading.heightForWidth(room))


class NoticeDialog(FormWindow):
    """A message on paper with an OK button: what a step refused, or the
    notes after it."""

    controls = (CLOSE,)

    def __init__(
        self, title: str, words: str, p: Palette, parent: QWidget | None = None
    ) -> None:
        super().__init__(title, p, "OK", parent)
        # A long title ("Spend Agency Experience: Sir Konrad von Elster")
        # breaks after its action, so the name stays whole on the line
        # below, and wraps rather than being cut off at the paper's edge.
        heading = notice_title(plain(title))
        self.heading.setText(heading)
        # Wrapping a short title leaves a gap under it, so only a line
        # still wider than the paper after the break wraps.
        margins = self.column.contentsMargins()
        room = NARROW - margins.left() - margins.right()
        measure = self.heading.fontMetrics()
        self.heading.setWordWrap(
            any(measure.horizontalAdvance(line) > room for line in heading.split("\n"))
        )
        _fit_heading(self.heading, room)
        body = QLabel(to_html(words, p))
        body.setTextFormat(Qt.TextFormat.RichText)
        body.setWordWrap(True)
        body.setFont(serif(VALUE))
        self.words = plain(words)
        self.column.addWidget(_scrolled_if_long(body, words), 1)
        self.save.clicked.connect(self.accept)
        self.cancel.hide()
        self.finish()
        self.setMinimumWidth(NARROW)


# -- running steps --


Step = Question


def step_dialog(
    step: Step,
    p: Palette,
    parent: QWidget | None,
    *,
    ask: Ask | None = None,
    memory: PickerMemory | None = None,
) -> QDialog | None:
    """The dialog that asks `step` (None: a list with nothing in it); a
    picker remembers its filters in `memory` (the main window's), and a
    form hands it on to the pickers its fields open."""
    if isinstance(step, ChooseFile):
        return file_dialog(step, parent)
    if isinstance(step, Read):
        return read_dialog(step, p, parent, ask)
    if isinstance(step, Form) and step.cards is not None:
        return CardsDialog(
            step.title,
            step.dialog_fields(),
            step.cards(),
            step.cards_lead,
            p,
            parent,
            save_label=step.save_label,
            cancel_label=step.cancel_label,
            ask=ask,
        )
    if isinstance(step, Form):
        dialog = FieldsDialog(
            step.title,
            # Led by its Advanced toggle, kept by its own id or help topic,
            # if it has Advanced rows.
            form_spec.with_advanced(
                step.dialog_fields(), step.advanced_id or step.help_id or step.title
            ),
            p,
            parent,
            validate=step.validate,
            live=step.live,
            save_label=step.save_label,
            ask=ask,
            picture=step.picture,
            inspector=step.inspector,
            cancel_label=step.cancel_label,
            preview=step.preview,
        )
        if step.alternative:
            dialog.offer_alternative(step.alternative)
        if step.cancel_by_default:
            dialog.cancel_first()
        dialog.memory = memory
        dialog.follow_title(step.live_title)
        if step.hold_save:
            dialog.hold_save()
        return dialog
    if isinstance(step, Choose):
        choices = step.choices()
        if not choices and step.others is None:
            return None
        if step.kind is PickerKind.MENU:
            return MenuDrop(
                step.title, choices, anchor_button(parent, step.anchor), parent
            )
        return ChooseDialog(
            step.title,
            choices,
            p,
            parent,
            empty=step.empty,
            others=step.others,
            step=step,
            memory=memory,
            ask=ask,
        )
    return ConfirmDialog(
        step.question,
        p,
        parent,
        yes_label=step.yes_label,
        title=step.title,
        other_labels=step.labels[1:],
        default_index=step.default_index,
    )


def read_dialog(
    step: Read, p: Palette, parent: QWidget | None, ask: Ask | None = None
) -> QDialog:
    """The window that shows `step`: a Reading on its Stationery, or its
    words under its title, with Save as PDF beside Close when it prints."""
    if isinstance(step.page, Reading):
        window: HandoutWindow | FieldsDialog = copy_window(
            step.page, p, parent, follows=True
        )
    else:
        window = FieldsDialog(
            step.title,
            [DialogField("_shown", "", "info", step.page)],
            p,
            parent,
            save_label="Close",
            ask=ask,
        )
    if step.printed is not None:
        offer_pdf(window, window.buttons_row, step.printed, p, ask)
    return window


def reply(step: Step, dialog: QDialog) -> Any:
    """What an (accepted) dialog holds, as commands.steps wants the answer:
    the form's values, a page's (none, or the record a link followed),
    the chosen value, the file's path, or True (an Other for one of a
    question's other answers)."""
    if isinstance(step, Read):
        if isinstance(dialog, HandoutWindow) and dialog.followed is not None:
            return {FOLLOW: dialog.followed}
        return {}
    if isinstance(step, Form):
        assert isinstance(dialog, FieldsDialog | CardsDialog)
        return dialog.values
    if isinstance(step, Choose):
        assert isinstance(dialog, ChooseDialog | MenuDrop)
        return dialog.chosen
    if isinstance(step, ChooseFile):
        assert isinstance(dialog, QFileDialog)
        return Path(dialog.selectedFiles()[0])
    if isinstance(dialog, ConfirmDialog) and dialog.chosen_other is not None:
        return Other(dialog.chosen_other)
    return True


def answer(step: Step, dialog: QDialog) -> object:
    """Run `step`'s apply with what its (accepted) dialog holds: the next
    step, or what the steps end with."""
    given = reply(step, dialog)
    if isinstance(step, Confirm):
        if isinstance(given, Other):
            return step.others[given.index].apply()
        return step.apply()
    return step.apply(given)


def ask_question(
    question: Question,
    p: Palette,
    parent: QWidget | None,
    ask: Ask,
    *,
    memory: PickerMemory | None = None,
) -> object:
    """Show one step as a window: the answer commands.steps wants, or
    CANCELLED when the user backs out. A picker remembers its filters in
    `memory` (step_dialog)."""
    dialog = step_dialog(question, p, parent, ask=ask, memory=memory)
    assert dialog is not None  # commands.steps ends an empty Choose itself
    if ask(dialog) != QDialog.DialogCode.Accepted:
        return CANCELLED
    return reply(question, dialog)


def file_dialog(step: ChooseFile, parent: QWidget | None) -> QFileDialog:
    """The system's Open window for a ChooseFile (its Save window for one
    that saves): files of its kind, in the folder it starts on."""
    kind = step.suffix.removeprefix(".").upper()
    patterns = " ".join(f"*{suffix}" for suffix in step.suffixes)
    dialog = QFileDialog(
        parent, plain(step.title), str(step.start), f"{kind} files ({patterns})"
    )
    if step.save:
        dialog.setFileMode(QFileDialog.FileMode.AnyFile)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(step.suffix.removeprefix("."))
        if step.start.suffix:
            dialog.selectFile(step.start.name)
    else:
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
    return dialog


class _Withdrawn(Exception):
    """The Show being saved was withdrawn while its paper or file was
    asked: nothing is written."""


#: A window whose Save as PDF is asking (offer_pdf), and one closed
#: meanwhile, to be deleted once its questions are done.
_ASKING = "pdf-asking"
_DELETE_WHEN_DONE = "delete-when-done"


def delete_once_closed(window: QDialog) -> None:
    """Have Qt delete `window` once it closes, so its parent keeps none.
    One closed while its Save as PDF asks (offer_pdf; a Show withdrawn
    meanwhile) waits until the questions are done: they run their own
    event loop under it, and deleted in it they would go with it."""

    def closed() -> None:
        if window.property(_ASKING):
            window.setProperty(_DELETE_WHEN_DONE, True)
        else:
            window.deleteLater()

    window.finished.connect(lambda _result: closed())


def offer_pdf(
    dialog: QDialog,
    row: QHBoxLayout,
    printed: Callable[[], Any],
    p: Palette,
    ask: Ask | None = None,
    *,
    still: Callable[[], bool] = lambda: True,
) -> QPushButton:
    """A Save as PDF button at the front of `row`, under a Handout's copy:
    it saves the pages `printed` builds (print_handouts.document) after
    asking the paper and where (printing.handout_pdf_form), then says
    where they went; nothing, once `still` says the copy isn't held (its
    Show withdrawn meanwhile)."""
    asks: Ask = ask or (lambda shown: shown.exec())
    button = QPushButton("Save as PDF...")
    button.setObjectName("save-pdf")
    button.setToolTip("Save it as a PDF, to print or keep.")

    def draw(doc: Any, options: Any, path: Path) -> int:
        if not still():
            raise _Withdrawn
        return print_handout(doc, path, options)

    def save() -> None:
        doc = printed()
        steps = printing.handout_pdf_form(
            doc.title, lambda options, path: draw(doc, options, path)
        )
        dialog.setProperty(_ASKING, True)
        try:
            try:
                done, end = run_steps(steps, p, dialog, asks)
            except _Withdrawn:
                done, end = True, [GONE_NOTE]
            if done and isinstance(end, list) and end:
                words = escape("\n".join(str(line) for line in end))
                asks(NoticeDialog("Save as PDF", words, p, dialog))
        finally:
            dialog.setProperty(_ASKING, False)
            if dialog.property(_DELETE_WHEN_DONE):
                dialog.deleteLater()

    button.clicked.connect(lambda _checked=False: save())
    row.insertWidget(0, button)
    return button


def run_steps(
    step: object,
    p: Palette,
    parent: QWidget | None,
    ask: Ask,
    *,
    memory: PickerMemory | None = None,
) -> tuple[bool, object]:
    """Run `step` and the steps it leads to, each as a window; whether
    every one was answered, and what the last led to (a Picked value, a
    Refuse...). Its pickers remember their filters in `memory`."""
    outcome = drive(
        step, lambda question: ask_question(question, p, parent, ask, memory=memory)
    )
    if isinstance(outcome, Cancelled):
        return False, None
    if isinstance(outcome, Empty):
        NoticeDialog(outcome.title, outcome.why, p, parent).exec()
        return False, None
    return True, outcome.end if isinstance(outcome, Finished) else outcome
