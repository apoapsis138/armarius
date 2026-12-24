"""A form drawn from a list of form_spec.DialogFields."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ... import form_spec
from ...commands import ALTERNATIVE, Picked, Refuse
from ...filter_state import PickerMemory
from ...form_spec import DialogField, FieldError
from ...handout_layout import Preview
from .. import shields, sounds
from ..form_tiles import Tiles
from ..handout_page import preview_window
from ..markup_html import plain, to_html
from ..style.frame import keep_on_screen
from ..style.ornaments import InspectorFrame
from ..style.pieces import own_sheet, serif, text
from ..style.tokens import HINT, LABEL, MEDIUM, VALUE, WIDE, XS, L, S
from ..themes import Palette
from ..widgets.combos import narrow_choice
from .fields import (
    Grid,
    Held,
    ListField,
    PickerField,
    Roster,
    Toggle,
    settle,
    shown_text,
)
from .window import Ask, FormWindow

#: How many letters a form's drop-down shows before it cuts a choice short.
FORM_CHOICE_LETTERS = 16


#: Field kinds the dialog reads as typed text, parsed by form_spec.
_LINE_KINDS = {"text", "secret", "int", "optint", "optfloat"}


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
    if isinstance(field, PickerField):
        return field.button
    if isinstance(field, Grid):
        return field.focusProxy()
    if isinstance(field, ListField):
        return field.list
    if isinstance(field, Tiles):
        return field  # its focus goes on to the chosen tile
    if field.focusPolicy() == Qt.FocusPolicy.NoFocus:
        return None
    return field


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
        settle(self.rows[key][1])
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
            line = QLineEdit(shown_text(spec.value))
            line.setPlaceholderText(plain(spec.placeholder))
            if spec.kind == "secret":
                line.setEchoMode(QLineEdit.EchoMode.Password)
            line.textEdited.connect(changed)
            return line
        if spec.kind == "area":
            box = QPlainTextEdit(shown_text(spec.value))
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
            return Grid(spec, self.p, changed)
        if spec.kind == "tiles":
            return Tiles(spec, self.p, changed)
        if spec.kind == "toggle":

            def flipped() -> None:
                changed()
                # Rows it hid give back their room; rows it showed take it.
                self._size_window()

            return Toggle(spec, self.p, flipped)
        if spec.kind == "check":
            tick = QCheckBox()
            tick.setChecked(bool(spec.value))
            tick.toggled.connect(changed)
            return tick
        if spec.kind == "picker":
            if spec.items is not None:
                return ListField(spec, spec.items, self)
            if spec.choose is not None:
                return PickerField(spec, self)
            shown = spec.display(spec.value) if spec.display else spec.value
            return Held(spec.value, plain(shown_text(shown)), self.p)
        if spec.kind == "roster":
            return Roster(spec, self.p, self.try_save)
        if spec.kind == "info":
            words = shown_text(spec.value)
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
        if isinstance(widget, Grid):
            return {key: box.text().strip() for key, box in widget.boxes.items()}
        if isinstance(widget, QLineEdit):
            return widget.text().strip()
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText().rstrip()
        if isinstance(widget, QComboBox):
            return widget.currentData()
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if isinstance(widget, Held | PickerField | ListField | Tiles | Toggle | Roster):
            return widget.value
        return None

    def set_value(self, key: str, value: Any) -> None:
        """Put `value` in a field's widget, as the user typing it would."""
        self._put(self.inputs[key], value)
        self._changed(next(s for s in self.fields if s.key == key))()

    def _put(self, widget: QWidget, value: Any) -> None:
        if isinstance(widget, Grid):
            for key, box in widget.boxes.items():
                box.setText(shown_text(value[key]))
        elif isinstance(widget, QLineEdit):
            widget.setText(shown_text(value))
        elif isinstance(widget, QPlainTextEdit):
            widget.setPlainText(shown_text(value))
        elif isinstance(widget, QComboBox):
            widget.setCurrentIndex(max(0, widget.findData(value)))
        elif isinstance(widget, QCheckBox):
            widget.setChecked(bool(value))
        elif isinstance(widget, PickerField | ListField | Tiles | Toggle):
            widget.put(value)

    def pick(self, key: str) -> None:
        """Run a picker field's chooser, as clicking it does."""
        widget = self.inputs[key]
        assert isinstance(widget, PickerField)
        widget.pick()

    def run(self, step: object) -> tuple[bool, object]:
        """Run a field's steps as windows over the form (run_steps); a
        refusal is shown as the form's error."""
        from .steps import run_steps  # cycle: a step may draw this form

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
