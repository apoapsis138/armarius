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
from dataclasses import replace
from functools import partial

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QWidget,
)

from ..commands import Applied, Command, NeedsConfirmation, Refused
from ..markup import escape
from ..port import (
    Answer,
    Asked,
    FormBaseline,
    FormRequest,
    Question,
    Ticked,
    reconcile,
)
from . import eval_seam, form_fields
from .choices import NarrowingPick, PickerButton
from .eval_seam import FormEvaluator
from .form_fields import FIELDS, Field, FormRow, Rows, Said
from .listed_field import Asks, ListedField
from .markup_html import marked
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
        *,
        evaluator: FormEvaluator | None = None,
    ) -> None:
        """`again` asks the form from the saga as it now is, for after a
        refusal; `send` has what the answers became done, and answers what
        came of it or why nothing did. `ask` shows a box this one opens."""
        # A form that asks nothing is a yes or no: its window has one size, and
        # its words are in the book face.
        ev = evaluator
        initial = ev.initial if ev is not None else request.asked()
        confirming = not (questions := initial.questions)
        if confirming:
            self.controls = (CLOSE,)
        super().__init__(request.title, p, parent, as_written=True)
        self.again, self.send, self.ask = again, send, ask
        self._baseline: FormBaseline[Built] = FormBaseline(request=request)
        self._evaluator, self._asked = ev, initial
        self._eval_failed = self._closed = False
        self._draft: dict[str, Answer] = {}
        self._eval = ev.coalescer(self, self._on_eval) if ev else None
        #: What was agreed to; nothing until it is made.
        self.answers: dict[str, Answer] = {}
        #: What came of agreeing to it; None until it is done.
        self.outcome: Done | None = None
        #: Each question on show, by its key.
        self._rows: dict[str, FormRow] = {}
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
        return dict(self._draft) if self._evaluator else self._baseline.given

    def reject(self) -> None:
        self._closed = True
        if self._eval:
            self._eval.cancel()
        super().reject()

    def _busy(self) -> bool:
        return bool(self._eval and self._eval.is_pending) or any(
            isinstance(w := r.field.widget, ListedField) and w.is_tick_pending
            for r in self._rows.values()
        )

    def _answered(self, key: str, answer: Answer) -> None:
        if self._eval is None or self._baseline.over:
            self._baseline = self._baseline.answer(key, answer)
            if not self._baseline.over:  # else it is why the button is greyed out
                self.error.hide()
            self._draw()
            return
        self._draft[key] = answer
        self.error.hide()
        self._eval.request(dict(self._draft))
        if self._eval.is_pending:
            self.confirm.setEnabled(False)

    def _draw(self) -> None:
        self._draw_asked(self._asked if self._evaluator else self._baseline.asked())

    def _on_eval(self, asked: Asked | None) -> None:
        if asked is None:
            self._eval_failed = True
            self.confirm.setEnabled(False)
            self._refused("Could not check these answers.")
            return
        self._draw_asked(asked)

    def _draw_asked(self, asked: Asked) -> None:
        """Draw what the form asks of someone who has answered so far. A
        question still asked keeps its field, and so the focus in it."""
        self._asked, self._eval_failed, given = asked, False, self.given
        if self._listing:
            found = [q for q in asked.questions if q.key == self._listing_key]
            shown, later = (tuple(found[:1]), len(asked.questions) > 1 and bool(found))
        else:
            shown, later = asked.questions, False
        keys = [question.key for question in shown]
        for key in [key for key in self._rows if key not in keys]:
            for widget in self._rows.pop(key).widgets():
                self.grid.removeWidget(widget)
                widget.hide()
                widget.deleteLater()
        labels = form_fields.mnemonic_labels(
            ["" if self._listing else q.label for q in shown]
        )
        for at, (question, words) in enumerate(zip(shown, labels, strict=True)):
            row = self._rows.get(question.key) or self._row(question)
            row.label.setText(words)
            row.field.show(question)
            if given != self.given and not (self._eval and self._eval.is_pending):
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
        for first, then in itertools.pairwise([*order, self.cancel, self.confirm]):
            QWidget.setTabOrder(first, then)
        problem = "" if later else asked.problem
        words = marked(problem or asked.says)
        if asked.advice:
            words += f"\n[$text-warning]{escape(asked.advice)}[/]"
        said = form_fields.form_said_html(words, asked.passages, self.p)
        self.says.setText(said)
        self._foot.setVisible(bool(said))
        self.confirm.setText(asked.confirm or self.request.confirm)
        waits = self._listing and (bool(problem) or any(q.unmade for q in shown))
        self.confirm.setEnabled(not (self._baseline.over or waits or self._busy()))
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

    def _row(self, question: Question) -> FormRow:
        key = question.key

        def said(answer: Answer) -> None:
            self._answered(key, answer)

        if question.listing is None:
            field = FIELDS[question.kind](question, said)
        elif self._listing:
            asks = Asks(
                said=said,
                refused=self._refused,
                tick=partial(self._tick, key),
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
        row = self._rows[key] = FormRow(label, field, note, beside, cell)
        return row

    def _opening(self, question: Question, said: Said) -> Field:
        """A blank with what was picked or ticked in a long list, which opens
        it."""
        button, key = PickerButton(), question.key

        def only(asked: Asked) -> Asked:
            return Asked(questions=tuple(q for q in asked.questions if q.key == key))

        def choose() -> None:
            cur = next((q for q in self._asked.questions if q.key == key), question)
            cur = replace(cur, now=self._draft[key]) if key in self._draft else cur
            ev, given = self._evaluator, self.given
            request = FormRequest[Answer](
                title=question.opens,
                asks=lambda g: only(self.request.asked({**given, **g})),
                build=lambda answers: answers[key],
                tick=eval_seam.sub_tick(self.request, ev, given),
                confirm="Choose",
            )
            sub = ev.scoped(given, Asked(questions=(cur,)), only) if ev else None
            if picked := self._asked_first(request, sub):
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

    def _tick(
        self,
        key: str,
        value: str,
        ticks: tuple[Ticked, ...],
        done: Callable[[Ticked | None], None],
    ) -> None:
        self.confirm.setEnabled(False)
        args = (self.request, self._evaluator, self.given, (key, value, ticks))
        ui = (self._asked_first, self._refused, lambda: self._closed, self._draw)
        eval_seam.dispatch_tick(*args, ui, done)

    def _asked_first[Picked](
        self, request: FormRequest[Picked], evaluator: FormEvaluator | None = None
    ) -> Picked | None:
        """What a box over this one answers with; None if it was cancelled."""
        p, ask = self.p, self.ask
        box = FormWindow[Picked, Picked](
            request, lambda: request, lambda x: x, p, self, ask, evaluator=evaluator
        )
        self.ask(box)
        return box.outcome

    def _refused(self, words: str) -> None:
        self.error.setText(words)
        self.error.show()

    def _ask_the_rest(self) -> dict[str, Answer] | None:
        """Ask, in a box of its own, what the one picked in a long list asks in
        turn; None if cancelled."""
        ev, given = self._evaluator, self.given
        asked = self._asked if ev else self.request.asked(given)
        first, *rest = asked.questions
        if not rest:
            return {}

        def tail(a: Asked) -> Asked:
            return replace(a, questions=a.questions[1:])

        entries = first.listing.entries if first.listing else ()
        names = (entry.cells[0] for entry in entries if entry.key == first.now)
        request = FormRequest[dict[str, Answer]](
            title=next(names, self.request.title),
            asks=lambda g: tail(self.request.asked({**given, **g})),
            build=dict,
            tick=eval_seam.sub_tick(self.request, ev, given),
            confirm=self.request.confirm,
        )
        rest_asked = replace(asked, questions=tuple(rest))
        sub = ev.scoped(given, rest_asked, tail) if ev else None
        if (answers := self._asked_first(request, sub)) is None:
            return None
        if ev is None:
            self._baseline = self._baseline.answer_many(answers)
        else:
            self._draft.update(answers)
        return answers

    def _accept(self, answers: dict[str, Answer], outcome: Done) -> None:
        self._closed = True
        if self._eval:
            self._eval.cancel()
        self.outcome, self.answers = outcome, answers
        self.accept()

    def _agree_remote(self, rest: dict[str, Answer]) -> None:
        if self._eval_failed or (not rest and self._asked.problem):
            return
        qs = self._asked.questions
        answers = {qs[0].key: qs[0].now, **rest} if rest else {q.key: q.now for q in qs}
        result = eval_seam.send_built(self.request.build, answers, self.send)
        if not isinstance(result, (NeedsConfirmation, Refused)):
            self._accept(answers, result)
            return
        self._refused(result.words)
        if (newer := self.again()) is None:
            self._baseline = replace(self._baseline, over=True)
            self.confirm.setEnabled(False)
            return
        self._baseline = FormBaseline(request=newer)
        if self._eval:
            self._eval.request(dict(self._draft))

    def _agree(self) -> None:
        # Settling a drop-down may change which rows there are.
        for row in tuple(self._rows.values()):
            field = row.field.widget
            if isinstance(field, NarrowingPick) and not field.settle():
                return
        if self._eval and self._eval.is_pending:
            self._eval.flush()
        if self._busy():
            return
        if (rest := self._ask_the_rest() if self._listing else {}) is None:
            return
        if self._evaluator is not None:
            return self._agree_remote(rest)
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
        result = eval_seam.send_built(self.request.command, answers, self.send)
        if not isinstance(result, (NeedsConfirmation, Refused)):
            self._accept(answers, result)
            return
        outcome = reconcile(self._baseline, result, self.again())
        self._baseline = outcome.baseline
        self._refused(outcome.words)
        self._draw()
