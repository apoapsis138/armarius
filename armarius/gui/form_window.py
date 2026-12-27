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
from dataclasses import dataclass, replace

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QWidget,
)

from ..commands import (
    Applied,
    Command,
    NeedsConfirmation,
    Refused,
    store_error_refusal,
)
from ..markup import escape
from ..port import (
    Answer,
    Asked,
    FormBaseline,
    FormRequest,
    Passage,
    Question,
    reconcile,
)
from ..store import StoreError
from .choices import NarrowingPick, PickerButton
from .form_fields import FIELDS, Field, Rows, Said
from .listed_field import Asks, ListedField
from .markup_html import marked, to_html
from .style.frame import CLOSE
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
    XS,
    L,
    M,
    S,
)
from .style.window_frame import Window
from .themes import Palette

#: How high what a long list's answers would do is, in pixels.
_SUMMARY = 111
#: How high a box may be before its questions scroll, in pixels.
_TALLEST = 820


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


def _part(passage: Passage, p: Palette) -> str:
    """A passage as HTML under its title. If the title starts with the mark of
    advice, all of it is in that colour, each line in line with the title's
    words."""
    title = passage.title.removeprefix("☞ ")
    opening = f"[b]{escape(title)}[/]{escape(passage.lead)}"
    words = "\n".join((opening, *map(marked, passage.lines)))
    if title == passage.title:
        return _block(words, p)
    cells = (f"[$text-warning]{each}[/]" for each in ("[b]☞[/]\xa0", words))
    row = "".join(f"<td>{to_html(each, p)}</td>" for each in cells)
    return f'<table cellspacing="0" cellpadding="0"><tr>{row}</tr></table>'


def _block(words: str, p: Palette) -> str:
    """Markup as a paragraph of HTML, with no margin so that it sits as a line
    does."""
    return f'<p style="margin:0">{to_html(words, p)}</p>'


def _said(words: str, passages: tuple[Passage, ...], p: Palette) -> str:
    """What a form says as HTML: its own markup, then each passage, a blank line
    between them."""
    if not passages:
        return to_html(words, p)
    blocks = [_block(words, p)] if words else []
    blocks += [_part(each, p) for each in passages]
    return _block("\xa0", p).join(blocks)


@dataclass(frozen=True, slots=True)
class _Row:
    label: QLabel
    field: Field
    note: QLabel
    #: What the answer to a short text comes to.
    beside: QLabel | None
    #: The field with what is beside it, or the field alone.
    cell: QWidget

    def widgets(self) -> tuple[QWidget, ...]:
        return self.label, self.cell, self.note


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
        # A form that asks nothing is a yes or no: its window has one size, and
        # its words are in the book face.
        questions = request.asked().questions
        confirming = not questions
        if confirming:
            self.controls = (CLOSE,)
        super().__init__(request.title, p, parent, as_written=True)
        self.again, self.send, self.ask = again, send, ask
        self._baseline: FormBaseline[Built] = FormBaseline(request=request)
        #: What was agreed to; nothing until it is made.
        self.answers: dict[str, Answer] = {}
        #: What came of agreeing to it; None until it is done.
        self.outcome: Done | None = None
        #: Each question on show, by its key.
        self._rows: dict[str, _Row] = {}
        self.add_heading(request.title)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(L)
        self.grid.setVerticalSpacing(S)
        self.grid.setColumnStretch(1, 1)
        #: It is one long list, at one size whatever it is of, and what the one
        #: picked asks in turn comes after it. A list that `opens` in a box of
        #: its own is only a blank here, unless this is that box.
        self._listing = (
            not confirming
            and questions[0].listing is not None
            and (len(questions) == 1 or not questions[0].opens)
        )
        self._listing_key: str | None = questions[0].key if self._listing else None
        #: What scrolls the questions; None for one long list, which scrolls itself.
        self._scrolls = None if self._listing else Rows(self.grid)
        if self._scrolls is None:
            self.column.addLayout(self.grid)
        else:
            self.column.addWidget(self._scrolls, 1)
            self._scrolls.setVisible(not confirming)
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
        self._buttons = QHBoxLayout()
        self._buttons.addStretch(1)
        self._buttons.addWidget(self.cancel)
        self._buttons.addWidget(self.confirm)
        self.column.addLayout(self._buttons)

    def offer(self, label: str, outcome: Done) -> None:
        """Let the box be answered with `outcome` too, by a button before the
        one that agrees to it."""

        def take() -> None:
            self.outcome = outcome
            self.accept()

        button = QPushButton(label)
        button.setAutoDefault(False)
        button.clicked.connect(take)
        self._buttons.insertWidget(self._buttons.indexOf(self.confirm), button)

    @property
    def request(self) -> FormRequest[Built]:
        return self._baseline.request

    @property
    def given(self) -> dict[str, Answer]:
        return self._baseline.given

    def _answered(self, key: str, answer: Answer) -> None:
        self._baseline = self._baseline.answer(key, answer)
        if not self._baseline.over:  # else it is why the button is greyed out
            self.error.hide()
        self._draw()

    def _draw(self) -> None:
        """Draw what the form asks of someone who has answered so far. A
        question still asked keeps its field, and so the focus in it."""
        asked, given = self._baseline.asked(), self._baseline.given
        if self._listing:
            first = next(
                (q for q in asked.questions if q.key == self._listing_key), None
            )
            shown = (first,) if first is not None else ()
            later = (
                tuple(q for q in asked.questions if q.key != self._listing_key)
                if first is not None
                else ()
            )
        else:
            shown, later = asked.questions, ()
        keys = [question.key for question in shown]
        for key in [key for key in self._rows if key not in keys]:
            for widget in self._rows.pop(key).widgets():
                self.grid.removeWidget(widget)
                widget.hide()
                widget.deleteLater()
        labels = _mnemonic_labels(
            ["" if self._listing else question.label for question in shown]
        )
        for at, (question, words) in enumerate(zip(shown, labels, strict=True)):
            row = self._rows.get(question.key) or self._row(question)
            row.label.setText(words)
            row.field.show(question)
            if given != self._baseline.given:
                return  # It answered as it was shown, and that has been drawn.
            if self._listing:  # nothing more can be asked of a dead list
                row.field.widget.setDisabled(self._baseline.over)
            row.note.setText(question.note)
            if row.beside:
                row.beside.setText(question.beside)
            for widget in row.widgets():
                self.grid.removeWidget(widget)
            beside = 0 if self._listing else 1  # a long list has no label
            if beside:
                self.grid.addWidget(row.label, 2 * at, 0)
            self.grid.addWidget(row.cell, 2 * at, beside, 1, 2 - beside)
            self.grid.addWidget(row.note, 2 * at + 1, 1)
            # A layout shows a new widget only at the next event.
            row.label.setVisible(bool(beside))
            row.cell.show()
            row.note.setVisible(bool(question.note))
        order = [self._rows[key].field.widget for key in keys]
        order += [self.cancel, self.confirm]
        for first, then in itertools.pairwise(order):
            QWidget.setTabOrder(first, then)
        problem = "" if later else asked.problem
        words = marked(problem or asked.says)
        if asked.advice:
            words += f"\n[$text-warning]{escape(asked.advice)}[/]"
        said = _said(words, asked.passages, self.p)
        self.says.setText(said)
        self._foot.setVisible(bool(said))
        self.confirm.setText(asked.confirm or self.request.confirm)
        unmade = any(question.unmade for question in shown)
        waits = self._listing and (bool(problem) or unmade)
        self.confirm.setEnabled(not (self._baseline.over or waits))
        if self.isVisible() and not self.isMaximized() and not self._listing:
            self.page.updateGeometry()
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            self.resize(self.width(), self._height(self.width()))

    def _height(self, width: int) -> int:
        """How high it is at `width`, its questions scrolling past `_TALLEST`.
        Qt says so only while a line on it wraps."""

        def now() -> int:
            wraps = self.hasHeightForWidth()
            return self.heightForWidth(width) if wraps else self.sizeHint().height()

        if self._scrolls is None or self._scrolls.isHidden():
            return now()
        sides = self.column.contentsMargins()
        inside = width - sides.left() - sides.right()
        self._scrolls.fit(inside)
        most = min(_TALLEST, self.screen().availableGeometry().height())
        if (over := now() - most) > 0:
            self._scrolls.fit(inside, over)
        return now()

    def _row(self, question: Question) -> _Row:
        key = question.key

        def said(answer: Answer) -> None:
            self._answered(key, answer)

        if question.listing is None:
            field = FIELDS[question.kind](question, said)
        elif self._listing:
            asks = Asks(
                said=said,
                refused=self._refused,
                tick=self._asked_first,
                agree=self._agree,
            )
            listed = ListedField(question, question.listing, asks, self.p)
            field = Field(listed, listed.show_question)
        else:
            field = self._opening(question, said)
        label = text("", self.p["label"], serif(LABEL))
        label.setBuddy(field.widget)
        # An underlined letter isn't kerned, so a label draws a little wider
        # than Qt measures it.
        label.setContentsMargins(0, 0, XS, 0)
        if question.kind == "long_text":  # beside its first line
            label.setAlignment(Qt.AlignmentFlag.AlignTop)
            label.setContentsMargins(0, S, XS, 0)
        note = text("", self.p["label"], serif(HINT, italic=True), wrap=True)
        note.setTextFormat(Qt.TextFormat.PlainText)
        beside, cell = None, field.widget
        if question.kind == "short_text":
            cell = QWidget()
            beside = text("", self.p["label"], serif(HINT, italic=True))
            across = QHBoxLayout(cell)
            across.setContentsMargins(0, 0, 0, 0)
            across.setSpacing(M)
            across.addWidget(field.widget)
            across.addWidget(beside, 1)
        row = self._rows[key] = _Row(label, field, note, beside, cell)
        return row

    def _opening(self, question: Question, said: Said) -> Field:
        """A blank with what was picked or ticked in a long list, which opens
        it."""
        button, key = PickerButton(), question.key

        def asks(given: Mapping[str, Answer]) -> Asked:
            asked = self.request.asked({**self.given, **given})
            return Asked(questions=tuple(q for q in asked.questions if q.key == key))

        def choose() -> None:
            request = FormRequest[Answer](
                title=question.opens,
                asks=asks,
                build=lambda answers: answers[key],
                confirm="Choose",
            )
            if picked := self._asked_first(request):
                said(picked)

        def show(now: Question) -> None:
            if now.kind == "several":
                button.setText(now.ticked or now.example)
                return
            entries = now.listing.entries if now.listing else ()
            named = {entry.key: entry.cells[0] for entry in entries}
            button.setText(named.get(str(now.now), now.example))

        button.clicked.connect(choose)
        return Field(button, show)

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

    def _ask_the_rest(self) -> bool:
        """Ask, in a box of its own, what the one picked in a long list asks in
        turn; whether each question then has an answer."""
        first, *rest = self.request.asked(self.given).questions
        if not rest:
            return True

        def asks(given: Mapping[str, Answer]) -> Asked:
            asked = self.request.asked({**self.given, **given})
            return replace(asked, questions=asked.questions[1:])

        entries = first.listing.entries if first.listing else ()
        names = (entry.cells[0] for entry in entries if entry.key == first.now)
        request = FormRequest[dict[str, Answer]](
            title=next(names, self.request.title),
            asks=asks,
            build=dict,
            confirm=self.request.confirm,
        )
        answers = self._asked_first(request)
        if answers:
            self._baseline = self._baseline.answer_many(answers)
        return answers is not None

    def _agree(self) -> None:
        # Settling a drop-down may change which rows there are.
        for row in tuple(self._rows.values()):
            field = row.field.widget
            if isinstance(field, NarrowingPick) and not field.settle():
                return
        if self._listing and not self._ask_the_rest():
            return
        asked = self._baseline.asked()
        if asked.problem:
            return
        answers = {question.key: question.now for question in asked.questions}
        if self.request.asked(answers).problem:
            # Reveal untouched defaults so what is wrong with how the form
            # started is shown without marking them as touched.
            self._baseline = self._baseline.reveal(answers)
            self._draw()
            return
        try:
            made = self.request.command(answers)
        except StoreError as error:
            result = store_error_refusal(error)
        else:
            result = self.send(made)
        if not isinstance(result, (NeedsConfirmation, Refused)):
            self.outcome, self.answers = result, answers
            self.accept()
            return
        outcome = reconcile(self._baseline, result, self.again())
        self._baseline = outcome.baseline
        self._refused(outcome.words)
        self._draw()
