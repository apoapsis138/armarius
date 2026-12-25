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
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import (
    QEvent,
    QRegularExpression,
    QSignalBlocker,
    Qt,
    QTimer,
)
from PySide6.QtGui import QFont, QKeyEvent, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QWidget,
)

from ..commands import Applied, Command, NeedsConfirmation, Refused
from ..port import Answer, AnswerKind, Asked, FormRequest, Question
from .choices import PickerButton
from .listed_field import Asks, ListedField
from .markup_html import marked, to_html
from .style.pieces import data_font, serif, text
from .style.tokens import (
    DATA,
    HINT,
    LABEL,
    NARROW,
    PICKER_HEIGHT,
    PICKER_WIDTH,
    VALUE,
    WIDE,
    L,
    M,
    S,
)
from .style.window_frame import Window
from .themes import Palette

_NONE_PICKED = "(choose one)"
#: How high what a long list's answers would do is, in pixels.
_SUMMARY = 111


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


@dataclass(frozen=True, slots=True)
class _Row:
    label: QLabel
    field: _Field
    note: QLabel

    def widgets(self) -> tuple[QWidget, ...]:
        return self.label, self.field.widget, self.note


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
        # An empty box shows its 0, unless it was just cleared to type in.
        emptied = not line.text() and not line.hasFocus()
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
            items.insert(0, (now.example or _NONE_PICKED, ""))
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


class FormWindow[Built = Command, Done = Applied](Window):
    """One `FormRequest` as a window. It accepts once the change is made."""

    def __init__(
        self,
        request: FormRequest[Built],
        again: Callable[[], FormRequest[Built] | None],
        send: Callable[[Built], Done | NeedsConfirmation | Refused],
        p: Palette,
        parent: QWidget | None,
        ask: Callable[[QDialog], object],
    ) -> None:
        """`again` asks the form from the saga as it now is, for after a
        refusal; `send` has what the answers became done, and answers what
        came of it or why nothing did. `ask` shows a box this one opens."""
        super().__init__(request.title, p, parent)
        self.request, self.again, self.send, self.ask = request, again, send, ask
        #: Refused, and there is no form left to agree to.
        self._over = False
        #: What the person has answered themselves, by the question's key.
        self.given: dict[str, Answer] = {}
        #: What came of agreeing to it; None until it is done.
        self.outcome: Done | None = None
        #: Each question on show, by its key.
        self._rows: dict[str, _Row] = {}
        self.add_heading(request.title)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(L)
        self.grid.setVerticalSpacing(S)
        self.grid.setColumnStretch(1, 1)
        self.column.addLayout(self.grid)
        # A form that asks nothing is a yes or no, its words in the book face.
        questions = request.asked().questions
        confirming = not questions
        #: All it asks is one long list, so it is that list, at one size
        #: whatever it is of. Any other long list opens in a box of its own.
        self._listing = len(questions) == 1 and questions[0].listing is not None
        if not confirming:
            self.column.addSpacing(M)
        self._add_words(serif(VALUE, symbols=True) if confirming else data_font(DATA))
        self._add_buttons(confirming=confirming)
        self._draw()
        if self._listing:
            self.resize(PICKER_WIDTH, PICKER_HEIGHT)
            next(iter(self._rows.values())).field.widget.setFocus()
            return
        width = NARROW if confirming else WIDE
        self.resize(width, self._height(width))

    def _add_words(self, face: QFont) -> None:
        """The lines for what the answers would do and why they were refused."""
        if self._listing:
            face = serif(VALUE, symbols=True)
        self.says = text("", self.p["foreground"], face, wrap=True)
        self.says.setTextFormat(Qt.TextFormat.RichText)
        red, slanted = self.p["text-error"], serif(VALUE, italic=True)
        self.error = text("", red, slanted, wrap=True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        if self._listing:
            self.column.setStretchFactor(self.grid, 1)
            self.says.setAlignment(Qt.AlignmentFlag.AlignTop)
            foot = QScrollArea()
            foot.setWidgetResizable(True)
            foot.setWidget(self.says)
            foot.setFixedHeight(_SUMMARY)
            self._foot: QWidget = foot
        else:
            self._foot = self.says
        self.column.addWidget(self._foot)
        self.column.addWidget(self.error)
        self.error.hide()

    def _add_buttons(self, *, confirming: bool) -> None:
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(self.reject)
        self.confirm = QPushButton(self.request.confirm)
        # A yes or no may undo work, so a stray Enter answers no.
        (self.cancel if confirming else self.confirm).setDefault(True)
        self.confirm.clicked.connect(self._agree)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.cancel)
        buttons.addWidget(self.confirm)
        self.column.addLayout(buttons)

    def _answered(self, key: str, answer: Answer) -> None:
        self.given[key] = answer
        if not self._over:  # else it is why the button is greyed out
            self.error.hide()
        self._draw()

    def _draw(self) -> None:
        """Draw what the form asks of someone who has answered so far. A
        question still asked keeps its field, and so the focus in it."""
        asked, given = self.request.asked(self.given), dict(self.given)
        keys = [question.key for question in asked.questions]
        for key in [key for key in self._rows if key not in keys]:
            for widget in self._rows.pop(key).widgets():
                self.grid.removeWidget(widget)
                widget.hide()
                widget.deleteLater()
        labels = _mnemonic_labels(
            ["" if self._listing else question.label for question in asked.questions]
        )
        for at, (question, words) in enumerate(
            zip(asked.questions, labels, strict=True)
        ):
            row = self._rows.get(question.key) or self._row(question)
            row.label.setText(words)
            row.field.show(question)
            if self._listing:  # nothing more can be asked of a dead list
                row.field.widget.setDisabled(self._over)
            row.note.setText(question.note)
            for widget in row.widgets():
                self.grid.removeWidget(widget)
            beside = 0 if self._listing else 1  # a long list has no label
            if beside:
                self.grid.addWidget(row.label, 2 * at, 0)
            self.grid.addWidget(row.field.widget, 2 * at, beside, 1, 2 - beside)
            self.grid.addWidget(row.note, 2 * at + 1, 1)
            # A layout shows a new widget only at the next event.
            row.label.setVisible(bool(beside))
            row.field.widget.show()
            row.note.setVisible(bool(question.note))
        if given != self.given:
            return  # A list said what it highlights, and that is drawn.
        order = [self._rows[key].field.widget for key in keys]
        order += [self.cancel, self.confirm]
        for first, then in itertools.pairwise(order):
            QWidget.setTabOrder(first, then)
        words = asked.problem or asked.says
        self.says.setText(to_html(marked(words), self.p))
        self._foot.setVisible(bool(words))
        self.confirm.setText(asked.confirm or self.request.confirm)
        unmade = any(question.unmade for question in asked.questions)
        waits = self._listing and (bool(asked.problem) or unmade)
        self.confirm.setEnabled(not (self._over or waits))
        if self.isVisible() and not self.isMaximized() and not self._listing:
            self.page.updateGeometry()
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            self.resize(self.width(), self._height(self.width()))

    def _height(self, width: int) -> int:
        """How high it is at `width`: Qt says so only while a line on it
        wraps."""
        wraps = self.hasHeightForWidth()
        return self.heightForWidth(width) if wraps else self.sizeHint().height()

    def _row(self, question: Question) -> _Row:
        key = question.key

        def said(answer: Answer) -> None:
            self._answered(key, answer)

        if question.listing is None:
            field = _FIELDS[question.kind](question, said)
        elif self._listing:
            asks = Asks(
                said=said,
                refused=self._refused,
                tick=self._asked_first,
                agree=self._agree,
            )
            listed = ListedField(question, question.listing, asks, self.p)
            field = _Field(listed, listed.show_question)
        else:
            field = self._opening(question, said)
        label = text("", self.p["label"], serif(LABEL))
        label.setBuddy(field.widget)
        note = text("", self.p["label"], serif(HINT, italic=True), wrap=True)
        note.setTextFormat(Qt.TextFormat.PlainText)
        row = self._rows[key] = _Row(label, field, note)
        return row

    def _opening(self, question: Question, said: _Said) -> _Field:
        """A blank with what was picked in a long list, which opens it."""
        button, shown = PickerButton(), question

        def choose() -> None:
            now = shown
            request = FormRequest[str](
                title=now.opens,
                asks=lambda _: Asked(questions=(now,)),
                build=lambda answers: str(answers[now.key]),
                confirm="Choose",
            )
            if picked := self._asked_first(request):
                said(picked)

        def show(now: Question) -> None:
            nonlocal shown
            shown = now
            entries = now.listing.entries if now.listing else ()
            named = {entry.key: entry.cells[0] for entry in entries}
            button.setText(named.get(str(now.now), now.example))

        button.clicked.connect(choose)
        return _Field(button, show)

    def _asked_first[Picked](self, request: FormRequest[Picked]) -> Picked | None:
        """What a box over this one answers with; None if it was cancelled."""
        box = FormWindow[Picked, Picked](
            request, lambda: request, lambda picked: picked, self.p, self, self.ask
        )
        self.ask(box)
        return box.outcome

    def _refused(self, words: str) -> None:
        self.error.setText(words)
        self.error.show()

    def _agree(self) -> None:
        asked = self.request.asked(self.given)
        if asked.problem:  # the line over the buttons already says it
            return
        answers = {question.key: question.now for question in asked.questions}
        if self.request.asked(answers).problem:
            # A question left alone counts as answered from here on, so what
            # is wrong with how it started is said.
            self.given |= answers
            self._draw()
            return
        result = self.send(self.request.command(answers))
        if not isinstance(result, (NeedsConfirmation, Refused)):
            self.outcome = result
            self.accept()
            return
        newer = self.again()
        if newer is None:
            self._over = True
        else:
            self.request = newer
            # An answer that no longer does isn't kept to come back later.
            self.given |= {
                question.key: question.now
                for question in newer.asked(self.given).questions
                if question.key in self.given
            }
        self._draw()
        self._refused(result.words)
