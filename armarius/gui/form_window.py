"""The pop-up box for a change (ADR 0051): any `FormRequest` drawn as a row
of label and field per question, with what the answers would do under them
and the refusal, if there is one, over the buttons. It knows the kinds of
question and nothing about what any of them asks.

Patterns: Interpreter (the box reads the form's questions and draws them,
again after every answer) and Strategy (a plain dict gives each kind of
question its field).
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import (
    QEvent,
    QRegularExpression,
    QSignalBlocker,
    Qt,
    QTimer,
)
from PySide6.QtGui import QKeyEvent, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QCompleter,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from ..port import Answer, AnswerKind, Asked, FormRequest, Question
from .style.pieces import data_font, serif, text
from .style.tokens import DATA, LABEL, NARROW, VALUE, WIDE, L, M, S
from .style.window_frame import Window
from .themes import Palette

_NONE_PICKED = "(choose one)"


def _mnemonic_labels(labels: list[str]) -> list[str]:
    """Each label with its shortcut letter marked (&): the first letter of it
    no label before has taken, or none when every letter is taken."""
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


class _Picker(QComboBox):
    """A drop-down that narrows as it is typed in: at rest the inked blank
    (choices.py), and from the first letter typed a line with the choices
    holding those letters listed under it."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("formPick")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key, typed = event.key(), event.text()
        if self.isEditable():
            # Enter and Esc end the search, not the box around it.
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
                self._rest(keep=key != Qt.Key.Key_Escape)
                return
        elif typed.strip() and typed.isprintable():
            held = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
            if not event.modifiers() & held:
                self._search(typed)
                return
        super().keyPressEvent(event)

    def _search(self, typed: str) -> None:
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        # Qt's own, which goes when the line does.
        line, completer = self.lineEdit(), self.completer()
        assert line is not None and completer is not None
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        popup = completer.popup()
        assert popup is not None  # a pop-up completer has one
        popup.setObjectName("formChoices")
        line.clear()
        line.insert(typed)
        completer.activated.connect(self._take)
        # Once the line has finished with its own key or focus event.
        line.editingFinished.connect(lambda: QTimer.singleShot(0, self, self._rest))
        completer.setCompletionPrefix(typed)
        completer.complete()

    def _take(self, label: str) -> None:
        self.setEditText(label)
        QTimer.singleShot(0, self, self._rest)

    def _rest(self, *, keep: bool = True) -> None:
        """Back to a plain drop-down, holding the choice typed: the one of
        that name, else the only one holding those letters, else what it
        held before."""
        line = self.lineEdit()
        if line is None:
            return
        typed = line.text().strip().casefold()
        holding = [
            at
            for at in range(self.count())
            if self.itemData(at) and typed in self.itemText(at).casefold()
        ]
        named = [at for at in holding if self.itemText(at).casefold() == typed]
        before, focused = self.currentIndex(), line.hasFocus()
        found = named or (holding if len(holding) == 1 else [])
        completer = self.completer()
        if completer is not None and (popup := completer.popup()) is not None:
            popup.hide()
        self.setEditable(False)
        if focused:
            self.setFocus()
        self.setCurrentIndex(found[0] if keep and typed and found else before)


@dataclass(frozen=True, slots=True)
class _Field:
    widget: QWidget
    show: Callable[[Question], None]


#: Told of an answer the person gave.
_Said = Callable[[Answer], None]


def _text_field(question: Question, said: _Said) -> _Field:
    line = QLineEdit()
    line.textEdited.connect(said)

    def show(now: Question) -> None:
        line.setPlaceholderText(now.example)
        if line.text() != now.now:
            line.setText(str(now.now))

    return _Field(line, show)


def _number_field(question: Question, said: _Said) -> _Field:
    line = QLineEdit()
    digits = QRegularExpression(r"-?\d{0,6}")
    line.setValidator(QRegularExpressionValidator(digits, line))

    def number() -> int:
        """What the line says; nothing, or a sign alone, is zero."""
        words = line.text()
        return int(words) if words.strip("-") else 0

    def edited(_words: str) -> None:
        said(number())

    line.textEdited.connect(edited)

    def show(now: Question) -> None:
        emptied = not line.text() and not line.hasFocus()  # not to type in again
        if number() != now.now or emptied:
            line.setText(str(now.now))

    return _Field(line, show)


def _yes_no_field(question: Question, said: _Said) -> _Field:
    tick = QCheckBox()
    tick.toggled.connect(said)

    def show(now: Question) -> None:
        with QSignalBlocker(tick):
            tick.setChecked(bool(now.now))

    return _Field(tick, show)


def _pick_field(question: Question, said: _Said) -> _Field:
    combo = _Picker()
    drawn: list[tuple[str, str]] = []

    def chosen(_index: int) -> None:
        said(str(combo.currentData() or ""))

    combo.currentIndexChanged.connect(chosen)

    def show(now: Question) -> None:
        items = [(choice.label, choice.value) for choice in now.choices]
        if now.now == "":
            items.insert(0, (_NONE_PICKED, ""))
        with QSignalBlocker(combo):
            if items != drawn:
                combo.clear()
                for label, value in items:
                    combo.addItem(label, value)
                drawn[:] = items
            combo.setCurrentIndex(combo.findData(now.now))

    return _Field(combo, show)


_FIELDS: dict[AnswerKind, Callable[[Question, _Said], _Field]] = {
    "text": _text_field,
    "number": _number_field,
    "yes_no": _yes_no_field,
    "pick": _pick_field,
}


class FormWindow(Window):
    """One `FormRequest` as a window. It accepts once the change is made."""

    def __init__[T](
        self,
        request: FormRequest[T],
        again: Callable[[], FormRequest[T] | None],
        send: Callable[[T], str],
        p: Palette,
        parent: QWidget | None,
    ) -> None:
        """`again` asks the form from the saga as it now is, for after a
        refusal; `send` has what the answers make done, and says why it
        wasn't, or nothing if it was."""
        super().__init__(request.title, p, parent)

        def take(request: FormRequest[T]) -> None:
            self._ask = request.asked
            self._send = lambda answers: send(request.command(answers))

        def renew() -> bool:
            if (newer := again()) is not None:
                take(newer)
            return newer is not None

        self._ask: Callable[[Mapping[str, Answer]], Asked]
        self._send: Callable[[Mapping[str, Answer]], str]
        take(request)
        #: Asks the form again; False once there is none to ask.
        self._renew = renew
        #: What the person has answered themselves, by the question's key.
        self.given: dict[str, Answer] = {}
        #: The label and field of each question on show, by its key.
        self._rows: dict[str, tuple[QLabel, _Field]] = {}
        self.add_heading(request.title)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(L)
        self.grid.setVerticalSpacing(S)
        self.grid.setColumnStretch(1, 1)
        self.column.addLayout(self.grid)
        # A form that asks nothing is a yes or no, its words in the book face.
        confirming = not request.asked().questions
        if not confirming:
            self.column.addSpacing(M)
        face = serif(VALUE, symbols=True) if confirming else data_font(DATA)
        self.says = text("", p["foreground"], face, wrap=True)
        self.error = text("", p["text-error"], serif(VALUE, italic=True), wrap=True)
        for line in (self.says, self.error):
            line.setTextFormat(Qt.TextFormat.PlainText)
            self.column.addWidget(line)
        self.error.hide()
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(self.reject)
        self.confirm = QPushButton(request.confirm)
        # A yes or no may undo work, so a stray Enter answers no.
        (self.cancel if confirming else self.confirm).setDefault(True)
        self.confirm.clicked.connect(self._agree)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.cancel)
        buttons.addWidget(self.confirm)
        self.column.addLayout(buttons)
        self._draw()
        width = NARROW if confirming else WIDE
        # As tall as its words are once they wrap at that width.
        self.resize(width, max(self.sizeHint().height(), self.heightForWidth(width)))

    def _answered(self, key: str, answer: Answer) -> None:
        self.given[key] = answer
        if self.confirm.isEnabled():  # else it is why the button is greyed out
            self.error.hide()
        self._draw()

    def _draw(self) -> None:
        """Draw what the form asks of someone who has answered so far. A
        question still asked keeps its field, and so the focus in it."""
        asked = self._ask(self.given)
        keys = [question.key for question in asked.questions]
        for key in [key for key in self._rows if key not in keys]:
            label, field = self._rows.pop(key)
            for widget in (label, field.widget):
                self.grid.removeWidget(widget)
                widget.hide()
                widget.deleteLater()
        labels = _mnemonic_labels([question.label for question in asked.questions])
        for at, (question, words) in enumerate(
            zip(asked.questions, labels, strict=True)
        ):
            label, field = self._rows.get(question.key) or self._row(question)
            label.setText(words)
            field.show(question)
            for column, widget in enumerate((label, field.widget)):
                self.grid.removeWidget(widget)
                self.grid.addWidget(widget, at, column)
                # A layout shows a new widget only at the next event.
                widget.show()
        order = [self._rows[key][1].widget for key in keys]
        order += [self.cancel, self.confirm]
        for first, then in itertools.pairwise(order):
            QWidget.setTabOrder(first, then)
        self.says.setText(asked.problem or asked.says)
        if self.isVisible() and not self.isMaximized():
            self.page.updateGeometry()
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            self.resize(self.width(), self.sizeHint().height())

    def _row(self, question: Question) -> tuple[QLabel, _Field]:
        key = question.key
        field = _FIELDS[question.kind](
            question, lambda answer: self._answered(key, answer)
        )
        label = text("", self.p["label"], serif(LABEL))
        label.setBuddy(field.widget)
        self._rows[key] = label, field
        return label, field

    def _agree(self) -> None:
        asked = self._ask(self.given)
        if asked.problem:  # the line over the buttons already says it
            return
        answers = {question.key: question.now for question in asked.questions}
        refused = self._send(answers)
        if not refused:
            self.accept()
            return
        self.confirm.setEnabled(self._renew())
        self.error.setText(refused)
        self.error.show()
        self._draw()
