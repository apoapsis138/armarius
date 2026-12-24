"""The widgets a form's fields are drawn with: a grid, a roster, a toggle, a
picker's button and a list with its Add, Edit and Delete.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ...form_spec import DialogField
from ..style.pieces import FILTER

if TYPE_CHECKING:
    from .fields_dialog import FieldsDialog
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ... import form_spec
from ...commands import Picked
from ...form_spec import ListEditor
from ...markup import PROBLEM_GLYPH
from ..choices import PickerButton
from ..markup_html import plain, to_html
from ..style.pieces import heading as heading_font
from ..style.pieces import light_chip, own_sheet, pill, serif, text
from ..style.tokens import HINT, LABEL, VALUE, XS, M, S
from ..themes import Palette
from ..widgets.rows import TitledRows
from ..widgets.tables import table_style


def shown_text(value: object) -> str:
    return "" if value is None else str(value)


def settle(widget: QWidget) -> None:
    """Lay out the boxes from `widget` up to its window, innermost first, so
    a size `widget` just changed counts at once. Left to Qt, the change
    climbs one box per trip through the event loop, after a form has
    measured its fields (_size_window)."""
    box: QWidget | None = widget
    while box is not None and not box.isWindow():
        if (layout := box.layout()) is not None:
            layout.activate()
        box = box.parentWidget()


class Grid(QWidget):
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
            box = QLineEdit(shown_text(values[key]))
            box.setAccessibleName(f"{plain(spec.label)}, {caption}")
            box.textEdited.connect(changed)
            words = text(caption, p["label"], serif(HINT))
            words.setBuddy(box)
            grid.addWidget(words, row * 2, column)
            grid.addWidget(box, row * 2 + 1, column)
            self.boxes[key] = box
        self.setFocusProxy(next(iter(self.boxes.values())))


class Held(QLabel):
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


class Roster(QWidget):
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


class Toggle(QWidget):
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


class PickerField(QWidget):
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
            words = shown_text(self.value)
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


class ListField(QWidget):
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
        settle(self)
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
