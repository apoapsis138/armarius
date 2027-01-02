"""The pop-up box for a change (ADR 0051): any `FormRequest` drawn as a row
of label and field per question, with what the answers would do under them
and the refusal, if there is one, over the buttons. It knows the kinds of
question and nothing about what any of them asks.

Patterns: Interpreter (the box reads the form's questions and draws them,
again after every answer) and Strategy (a plain dict gives each kind of
question its field).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGridLayout,
    QPushButton,
    QWidget,
)

from ..commands import Applied, Command, NeedsConfirmation, Refused
from ..port import (
    Act,
    Answer,
    Asked,
    FormBaseline,
    FormRequest,
    Question,
    Ticked,
    reconcile,
)
from . import cautions, eval_seam, form_answers, form_fields, form_lines, form_table
from .choices import PickerButton
from .form_blocks import field_for
from .form_fields import Field, FormRow
from .listed_field import Asks, ListedField
from .markup_html import marked
from .style.frame import CLOSE
from .style.pieces import data_font, serif, text
from .style.tokens import (
    DATA,
    HINT,
    PICKER_HEIGHT,
    PICKER_WIDTH,
    VALUE,
    L,
    S,
)
from .style.window_frame import Window
from .themes import Palette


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
        evaluator: eval_seam.FormEvaluator | None = None,
        run_aside: Callable[[Act], object] | None = None,
        initial: Asked | None = None,
    ) -> None:
        """`again` asks the form from the saga as it now is, for after a
        refusal; `send` has what the answers became done, and answers what
        came of it or why nothing did. `ask` shows a box this one opens."""
        # A form that asks nothing is a yes or no: its window has one size, and
        # its words are in the book face.
        ev = evaluator
        asked = ev.initial if ev is not None else (initial or request.asked())
        confirming = not (questions := asked.questions)
        if confirming:
            self.controls = (CLOSE,)
        super().__init__(request.title, p, parent, as_written=True)
        self.again, self.send, self.ask = again, send, ask
        self._run_aside_act, self._aside_act = run_aside, None
        self.aside_done = False
        self._baseline: FormBaseline[Built] = FormBaseline(request=request)
        self._evaluator, self._asked = ev, asked
        self._settles = asked.to_settle is not None
        self._eval_failed = self._closed = self._waits = False
        self._draft: dict[str, Answer] = {}
        self._eval = ev.coalescer(self, self._on_eval) if ev else None
        #: What was agreed to; nothing until it is made.
        self.answers: dict[str, Answer] = {}
        #: What came of agreeing to it; None until it is done.
        self.outcome: Done | None = None
        #: Each question on show, by its key.
        self._rows: dict[str, FormRow] = {}
        self._shown_keys: list[str] = []
        self._stops: list[QWidget] = []
        self.add_heading(request.title)
        self.intro = text("", self.p["label"], serif(HINT, italic=True), wrap=True)
        self.column.addWidget(self.intro)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(L)
        self.grid.setVerticalSpacing(S)
        self.grid.setColumnStretch(1, 1)
        #: It is one long list, at one size whatever it is of, and what the one
        #: picked asks in turn comes after it. A list that `opens` in a box of
        #: its own is only a blank here, unless this is that box.
        self._listing = (
            not confirming
            and form_fields.is_listed(questions[0])
            and (len(questions) == 1 or not questions[0].opens)
        )
        self._listing_key: str | None = questions[0].key if self._listing else None
        face = serif(VALUE, symbols=True) if confirming else data_font(DATA)
        made = form_answers.make_words(
            *(self.column, self.grid, face, self.p),
            listing=self._listing,
            confirming=confirming,
            settle=self._settle,
            answer=self._answered,
            change=partial(self._ask_one, "Change"),
        )
        self.says, self.warns, self.error, self._foot, self._scrolls = made
        self._add_buttons(confirming=confirming)
        self._draw_asked(asked)
        if self._listing:
            self.resize(PICKER_WIDTH, PICKER_HEIGHT)
            next(iter(self._rows.values())).field.widget.setFocus()
            return
        width = form_lines.width_of(asked)
        self.resize(width, form_answers.height_of(self, self._scrolls, width))

    def _add_buttons(self, *, confirming: bool) -> None:
        self._buttons, self.aside, self.cancel, self.confirm = form_fields.button_bar(
            self.request.confirm,
            self.request.cancel,
            confirming=confirming,
            on_aside=self._run_aside,
            on_cancel=self.reject,
            on_confirm=self._agree,
        )
        self.tick = cautions.tick_over(self.column, self.request.caution)
        self.column.addLayout(self._buttons)

    def _run_aside(self) -> None:
        if self._aside_act is None or self._run_aside_act is None:
            return
        if self._asked.aside_returns:
            self._settle(self._aside_act)
        elif self._run_aside_act(self._aside_act) is not None:
            self.aside_done = True
            self.reject()

    def _settle(self, act: Act) -> None:
        if self._run_aside_act is not None:
            self._run_aside_act(act)
            self.look_again(now=True)

    def look_again(self, *, now: bool = False) -> None:
        """Ask it all afresh, unless neither `now` nor because it opened on what is
        to be settled first. All of that may be settled, and some not again."""
        if self._closed or not (now or self._settles):
            return
        self.error.hide()
        self._ask_afresh(newer) if (newer := self.again()) else self.reject()

    def _ask_afresh(self, newer: FormRequest[Built]) -> None:
        given, self._baseline = self.given, FormBaseline(request=newer)
        for key, answer in given.items():
            self._baseline = self._baseline.answer(key, answer)
        if self._eval:
            self._eval.request(dict(self._draft))
        else:
            self._draw()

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
            self._refused(eval_seam.unchecked(self._evaluator))
            return
        self._draw_asked(asked)

    def _sync_confirm(self) -> None:
        if self._closed:
            return
        if eval_seam.is_over(self._evaluator):
            self._on_eval(None)
            return
        over = self._baseline.over or self._eval_failed
        self.confirm.setEnabled(not (over or self._waits or self._busy()))

    def _draw_asked(self, asked: Asked) -> None:
        """Draw what the form asks of someone who has answered so far. A
        question still asked keeps its field, and so the focus in it."""
        self._asked, self._eval_failed, given = asked, False, self.given
        if self._listing:
            found = [q for q in asked.questions if q.key == self._listing_key]
            shown, later = (tuple(found[:1]), len(asked.questions) > 1 and bool(found))
        else:
            shown, later = form_answers.fields_of(asked), False
        keys = [question.key for question in shown]
        relayout = keys != self._shown_keys or any(k not in self._rows for k in keys)
        if relayout:
            form_fields.clear_stale_rows(self.grid, self._rows, keys)
            self._shown_keys = []
        self.intro.setText(asked.intro)
        self.intro.setVisible(bool(asked.intro))
        labels = form_table.row_labels(shown, listing=self._listing)
        for question, words in zip(shown, labels, strict=True):
            row = self._rows.get(question.key) or self._row(question)
            row.label.setText(words)
            row.field.show(question)
            if given != self.given and not (self._eval and self._eval.is_pending):
                return  # It answered as it was shown, and that has been drawn.
            if self._listing:  # nothing more can be asked of a dead list
                row.field.widget.setDisabled(self._baseline.over)
        if relayout:
            form_table.place_rows(
                self.grid, shown, self._rows, self.p, listing=self._listing
            )
        for question in shown:
            self._rows[question.key].say(question)
        self._aside_act = asked.aside if self._run_aside_act is not None else None
        show_aside = self._aside_act is not None and not self._listing
        self.aside.setText(self._aside_act.label if self._aside_act else "")
        self.aside.setVisible(show_aside)
        self.cancel.setVisible(bool(self.request.cancel))
        problem = "" if later else asked.problem
        lines = (problem, asked.about, "" if problem else asked.says)
        words = marked("\n".join(filter(None, lines)))
        self.warns.setText(asked.advice)
        self.warns.setVisible(bool(asked.advice))
        self.says.setText(form_fields.form_said_html(words, asked.passages, self.p))
        comes_to_any = self._foot.comes_to(asked)
        over = [*([self.tick] if self.tick else []), *([self.aside] * show_aside)]
        tail = [*self._foot.stops(), *over, self.cancel, self.confirm]
        stops = form_fields.wire_tab_order(self._rows, keys, tail, self._stops)
        self._shown_keys, self._stops = keys, stops
        self._foot.setVisible(comes_to_any or any(q.also for q in shown))
        self.confirm.setText(asked.confirm or self.request.confirm)
        self._waits = asked.to_settle is not None or (
            self._listing and (bool(problem) or any(q.unmade for q in shown))
        )
        self._sync_confirm()
        if self.isVisible() and not self.isMaximized() and not self._listing:
            self.page.updateGeometry()
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            width = self.width()
            self.resize(width, form_answers.height_of(self, self._scrolls, width))

    def _row(self, question: Question) -> FormRow:
        key = question.key

        def said(answer: Answer) -> None:
            self._answered(key, answer)

        if not form_fields.is_listed(question):
            field = field_for(question, said, self.p, self._ask_part)
        elif self._listing:
            asks = Asks(
                said=said,
                refused=self._refused,
                tick=partial(self._tick, key),
                agree=self._agree,
            )
            assert question.listing is not None
            listed = ListedField(question, question.listing, asks, self.p)
            if isinstance(self._foot, form_answers.Foot):
                self._foot.put_over(listed.also)
            field = Field(listed, listed.show_question)
        else:
            field = self._opening(question)
        row = self._rows[key] = form_fields.make_row(question, field, self.p)
        return row

    def _opening(self, question: Question) -> Field:
        """A blank with what was picked or ticked in a long list, which opens
        it."""
        button = PickerButton()
        cached: tuple[object, dict[str, str]] = (None, {})

        def show(now: Question) -> None:
            nonlocal cached
            if now.kind == "several":
                button.setText(now.ticked or now.example)
                return
            entries = now.listing.entries if now.listing else ()
            if cached[0] is not entries:
                cached = (entries, {e.key: e.alone or e.cells[0] for e in entries})
            button.setText(cached[1].get(str(now.now), now.example))

        button.clicked.connect(lambda: self._ask_one("Choose", question.key))
        return Field(button, show)

    def _ask_one(self, confirm: str, key: str) -> None:
        """Ask that question in a box of its own, as it stands by now."""
        found = (each for each in self._asked.questions if each.key == key)
        if (now := next(found, None)) is None:
            return
        # A draft may be of what an answer after it has taken off the list.
        if now.fits(drafted := self._draft.get(key, now.now)):
            now = replace(now, now=drafted)
        picked = self._ask_part(eval_seam.part_of(now, confirm))
        if picked is not None:
            self._answered(key, picked)

    def _tick(
        self,
        key: str,
        value: str,
        ticks: tuple[Ticked, ...],
        still: Callable[[], bool],
        done: Callable[[Ticked | None], None],
    ) -> None:
        self.confirm.setEnabled(False)
        args = (self.request, self._evaluator, self.given, (key, value, ticks))
        ui = (
            self._asked_first,
            self._refused,
            lambda: self._closed,
            self._sync_confirm,
        )
        eval_seam.dispatch_tick(*args, ui, still, done)

    def _ask_part[Picked](self, part: eval_seam.Part[Picked]) -> Picked | None:
        asking = part.of(self.request, self._evaluator, self.given, self._asked)
        return self._asked_first(*asking)

    def _asked_first[Picked](
        self,
        request: FormRequest[Picked],
        evaluator: eval_seam.FormEvaluator | None = None,
    ) -> Picked | None:
        """What a box over this one answers with; None if it was cancelled, or
        if this one is over."""
        if eval_seam.is_over(self._evaluator):
            return self._on_eval(None)
        box = FormWindow[Picked, Picked](
            request,
            lambda: request if evaluator is None or evaluator.is_open() else None,
            lambda x: x,
            *(self.p, self, self.ask),
            evaluator=evaluator,
            run_aside=self._run_aside_act,
        )
        self.ask(box)
        if box.aside_done:
            self.aside_done = True
            self.reject()
            return None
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
        names = (e.alone or e.cells[0] for e in entries if e.key == first.now)
        part = eval_seam.Part[dict[str, Answer]](
            title=next(names, self.request.title),
            now=replace(asked, questions=tuple(rest)),
            narrow=tail,
            build=dict,
            confirm=self.request.confirm,
        )
        if (answers := self._ask_part(part)) is None:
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
        self._ask_afresh(newer)

    def _agree(self) -> None:
        if eval_seam.is_over(self._evaluator):
            self._on_eval(None)
            return
        # Settling a drop-down or pending search may change rows or the pick.
        for row in tuple(self._rows.values()):
            if not form_fields.settle(row.field.widget):
                return
        if self._eval and self._eval.is_pending:
            self._eval.flush()
        if self._busy():
            return
        if (rest := self._ask_the_rest() if self._listing else {}) is None:
            return
        if self._evaluator is not None:
            self._agree_remote(rest)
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
        result = eval_seam.send_built(self.request.command, answers, self.send)
        if not isinstance(result, (NeedsConfirmation, Refused)):
            self._accept(answers, result)
            return
        outcome = reconcile(self._baseline, result, self.again())
        self._baseline = outcome.baseline
        self._refused(outcome.words)
        self._draw()
